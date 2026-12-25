from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
from dataclasses import dataclass
from email.message import Message
from urllib.parse import urljoin, urlsplit

MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_REDIRECTS = 5
DEFAULT_TIMEOUT = 10.0
READ_CHUNK_SIZE = 65536
USER_AGENT = "ClickSEO/0.1 (single-page audit)"

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_CONTENT_TYPES = {"text/html", "application/xhtml+xml"}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class FetchError(Exception):
    """Raised when a URL cannot be safely fetched or audited as UTF-8 HTML."""


@dataclass(frozen=True)
class ValidatedURL:
    url: str
    scheme: str
    hostname: str
    port: int
    target: str


@dataclass(frozen=True)
class FetchResult:
    final_url: str
    html: str
    redirects: int


def is_public_ip(address: str) -> bool:
    """Return True only when address is a globally routable public IP."""
    if "%" in address:
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


def validate_url(raw_url: str) -> ValidatedURL:
    if not raw_url or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw_url):
        raise FetchError("Invalid URL.")

    parts = urlsplit(raw_url)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise FetchError(f"Unsupported URL scheme: {scheme or 'missing'} (only HTTP and HTTPS are allowed).")

    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise FetchError("URLs containing credentials are not allowed.")

    hostname = parts.hostname
    if not hostname:
        raise FetchError("URL is missing a hostname.")

    normalized_host = hostname.lower().rstrip(".")
    if normalized_host == "localhost" or normalized_host.endswith(".localhost"):
        raise FetchError("Non-public destination is not allowed: localhost.")

    try:
        parsed_port = parts.port
    except ValueError as exc:
        raise FetchError("URL contains an invalid port.") from exc

    if parsed_port is None:
        port = 443 if scheme == "https" else 80
    elif 1 <= parsed_port <= 65535:
        port = parsed_port
    else:
        raise FetchError("URL contains an invalid port.")

    path = parts.path or "/"
    target = f"{path}?{parts.query}" if parts.query else path

    # Strip any fragment from the canonical URL stored/reported.
    clean_url = f"{scheme}://{parts.netloc}{target}"
    return ValidatedURL(
        url=clean_url,
        scheme=scheme,
        hostname=hostname,
        port=port,
        target=target,
    )


def _resolve_public_addresses(
    hostname: str,
    port: int,
) -> list[tuple[int, int, int, str, tuple[object, ...]]]:
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"Could not resolve hostname: {hostname} ({exc}).") from exc
    except OSError as exc:
        raise FetchError(f"Could not resolve hostname: {hostname} ({exc}).") from exc

    if not infos:
        raise FetchError(f"Hostname did not resolve to any address: {hostname}.")

    # Reject the host if any resolved address is non-public (prevents mixed DNS answers).
    seen: set[tuple[int, tuple[object, ...]]] = set()
    validated: list[tuple[int, int, int, str, tuple[object, ...]]] = []
    for info in infos:
        family, socktype, proto, canonname, sockaddr = info
        ip_str = str(sockaddr[0])
        if not is_public_ip(ip_str):
            raise FetchError(f"Non-public destination is not allowed: {ip_str}.")
        key = (family, sockaddr)
        if key not in seen:
            seen.add(key)
            validated.append((family, socktype, proto, canonname, sockaddr))

    return validated


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, sock: socket.socket, timeout: float) -> None:
        super().__init__(host=host, port=port, timeout=timeout)
        self._pinned_sock = sock

    def connect(self) -> None:
        self.sock = self._pinned_sock

    def close(self) -> None:
        if self.sock is None and self._pinned_sock is not None:
            self._pinned_sock.close()
        super().close()


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(
        self,
        host: str,
        port: int,
        sock: socket.socket,
        timeout: float,
        ssl_context: ssl.SSLContext,
    ) -> None:
        super().__init__(host=host, port=port, timeout=timeout, context=ssl_context)
        self._pinned_sock = sock

    def connect(self) -> None:
        # Wrap the already-connected pinned socket while verifying the original hostname.
        self.sock = self._context.wrap_socket(self._pinned_sock, server_hostname=self.host)

    def close(self) -> None:
        if self.sock is None and self._pinned_sock is not None:
            self._pinned_sock.close()
        super().close()


def _remaining_timeout(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise FetchError("Request timed out.")
    return remaining


def _open_pinned_connection(
    target: ValidatedURL,
    addresses: list[tuple[int, int, int, str, tuple[object, ...]]],
    deadline: float,
    ssl_context: ssl.SSLContext,
) -> http.client.HTTPConnection:
    last_error: OSError | None = None
    for family, socktype, proto, _canonname, sockaddr in addresses:
        remaining = _remaining_timeout(deadline)
        sock = socket.socket(family, socktype, proto)
        try:
            sock.settimeout(remaining)
            sock.connect(sockaddr)
            peer_ip = str(sock.getpeername()[0])
            if not is_public_ip(peer_ip):
                raise FetchError(f"Non-public destination is not allowed: {peer_ip}.")
        except FetchError:
            sock.close()
            raise
        except TimeoutError as exc:
            sock.close()
            raise FetchError("Request timed out.") from exc
        except OSError as exc:
            sock.close()
            last_error = exc
            continue

        remaining = _remaining_timeout(deadline)
        sock.settimeout(remaining)
        if target.scheme == "https":
            conn: http.client.HTTPConnection = _PinnedHTTPSConnection(
                host=target.hostname,
                port=target.port,
                sock=sock,
                timeout=remaining,
                ssl_context=ssl_context,
            )
        else:
            conn = _PinnedHTTPConnection(
                host=target.hostname,
                port=target.port,
                sock=sock,
                timeout=remaining,
            )
        return conn

    raise FetchError(f"Could not connect to {target.hostname}: {last_error}.")


def _parse_content_type(header_value: str | None) -> tuple[str, str | None]:
    if not header_value:
        return "", None
    msg = Message()
    msg["Content-Type"] = header_value
    return msg.get_content_type().lower(), msg.get_content_charset()


def _read_limited_body(
    response: http.client.HTTPResponse,
    conn: http.client.HTTPConnection,
    max_bytes: int,
    deadline: float,
) -> bytes:
    raw_length = response.getheader("Content-Length")
    if raw_length is not None:
        try:
            declared_length = int(raw_length)
        except ValueError:
            declared_length = None
        if declared_length is not None and declared_length > max_bytes:
            raise FetchError("Response exceeds the 2 MiB size limit.")

    chunks: list[bytes] = []
    total = 0
    while True:
        remaining = _remaining_timeout(deadline)
        if conn.sock is not None:
            conn.sock.settimeout(remaining)
        chunk = response.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FetchError("Response exceeds the 2 MiB size limit.")
        chunks.append(chunk)

    return b"".join(chunks)


def fetch_html(
    url: str,
    *,
    max_bytes: int = MAX_RESPONSE_BYTES,
    max_redirects: int = MAX_REDIRECTS,
    timeout: float = DEFAULT_TIMEOUT,
) -> FetchResult:
    """Fetch a single public UTF-8 HTML page safely using stdlib http.client."""
    deadline = time.monotonic() + timeout
    ssl_context = ssl.create_default_context()
    current_url = url
    redirects = 0

    while True:
        target = validate_url(current_url)
        addresses = _resolve_public_addresses(target.hostname, target.port)
        conn = _open_pinned_connection(target, addresses, deadline, ssl_context)
        try:
            headers = {
                "User-Agent": USER_AGENT,
                "Accept": "text/html, application/xhtml+xml;q=0.9",
                "Accept-Encoding": "identity",
                "Connection": "close",
            }
            conn.request("GET", target.target, headers=headers)
            remaining = _remaining_timeout(deadline)
            if conn.sock is not None:
                conn.sock.settimeout(remaining)
            response = conn.getresponse()

            if response.status in REDIRECT_STATUSES:
                location = response.getheader("Location")
                if not location:
                    raise FetchError("Redirect response is missing a Location header.")
                redirects += 1
                if redirects > max_redirects:
                    raise FetchError(f"Too many redirects (limit: {max_redirects}).")
                next_url = urljoin(target.url, location.strip())
                next_target = validate_url(next_url)
                if target.scheme == "https" and next_target.scheme == "http":
                    raise FetchError("HTTPS-to-HTTP redirect downgrade is not allowed.")
                current_url = next_target.url
                continue

            if not (200 <= response.status < 300):
                reason = f" {response.reason}" if response.reason else ""
                raise FetchError(f"Request failed with HTTP {response.status}{reason}.")

            encoding = (response.getheader("Content-Encoding") or "").strip().lower()
            if encoding and encoding != "identity":
                raise FetchError(f"Unsupported content encoding: {encoding}.")

            media_type, charset = _parse_content_type(response.getheader("Content-Type"))
            if media_type not in ALLOWED_CONTENT_TYPES:
                shown = media_type or "missing"
                raise FetchError(f"Unsupported content type: {shown} (expected text/html).")

            if charset is not None and charset.lower() not in {"utf-8", "utf8"}:
                raise FetchError(f"Unsupported charset: {charset} (only UTF-8 is supported).")

            body = _read_limited_body(response, conn, max_bytes, deadline)
            try:
                html = body.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise FetchError("Response body is not valid UTF-8.") from exc

            return FetchResult(final_url=target.url, html=html, redirects=redirects)
        except FetchError:
            raise
        except TimeoutError as exc:
            raise FetchError("Request timed out.") from exc
        except ssl.SSLError as exc:
            raise FetchError(f"TLS verification failed: {exc}.") from exc
        except http.client.HTTPException as exc:
            raise FetchError(f"Invalid HTTP response: {exc}.") from exc
        except OSError as exc:
            raise FetchError(f"Request failed: {exc}.") from exc
        finally:
            conn.close()
