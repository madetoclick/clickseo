from __future__ import annotations

import contextlib
import io
import socket
import ssl
import unittest
from unittest import mock

from clickseo.__main__ import main
from clickseo.fetch import (
    MAX_REDIRECTS,
    MAX_RESPONSE_BYTES,
    FetchError,
    FetchResult,
    _PinnedHTTPSConnection,
    fetch_html,
    is_public_ip,
    validate_url,
)

PUBLIC_IPV4 = "93.184.216.34"
PUBLIC_IPV6 = "2606:2800:220:1:248:1893:25c8:1946"


class _FakeHeaders:
    def __init__(self, pairs: list[tuple[str, str]]) -> None:
        self._pairs = pairs

    def get_all(self, name: str) -> list[str]:
        target = name.lower()
        return [value for key, value in self._pairs if key.lower() == target]


class _FakeResponse:
    def __init__(
        self,
        status: int = 200,
        reason: str = "OK",
        headers: dict[str, str] | None = None,
        chunks: list[bytes] | None = None,
        read_error: Exception | None = None,
        raw_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        self.status = status
        self.reason = reason
        pairs = list(raw_headers) if raw_headers is not None else list((headers or {}).items())
        self._headers = {k.lower(): v for k, v in pairs}
        self.headers = _FakeHeaders(pairs)
        self._chunks = list(chunks or [])
        self._read_error = read_error

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self._headers.get(name.lower(), default)

    def read(self, _size: int = -1) -> bytes:
        if self._read_error is not None:
            raise self._read_error
        if not self._chunks:
            return b""
        return self._chunks.pop(0)


class _FakeSocket:
    def __init__(self, peer_ip: str = PUBLIC_IPV4) -> None:
        self.peer_ip = peer_ip
        self.connected_to: tuple[object, ...] | None = None
        self.timeouts: list[float] = []
        self.closed = False

    def settimeout(self, timeout: float) -> None:
        self.timeouts.append(timeout)

    def connect(self, sockaddr: tuple[object, ...]) -> None:
        self.connected_to = sockaddr

    def getpeername(self) -> tuple[object, ...]:
        return (self.peer_ip, 443)

    def close(self) -> None:
        self.closed = True


class _FakeConn:
    def __init__(
        self,
        response: _FakeResponse,
        sock: _FakeSocket | None = None,
        request_error: Exception | None = None,
    ) -> None:
        self.response = response
        self.sock = sock
        self.request_error = request_error
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        self.closed = False

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        self.requests.append((method, target, dict(headers)))
        if self.request_error is not None:
            raise self.request_error

    def getresponse(self) -> _FakeResponse:
        return self.response

    def close(self) -> None:
        self.closed = True


def _addrinfo(ip: str, port: int = 443) -> tuple[int, int, int, str, tuple[object, ...]]:
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr: tuple[object, ...] = (ip, port, 0, 0) if family == socket.AF_INET6 else (ip, port)
    return (family, socket.SOCK_STREAM, 6, "", sockaddr)


class TestUrlAndIpValidation(unittest.TestCase):
    def test_is_public_ip_allows_public_and_blocks_non_public(self) -> None:
        self.assertTrue(is_public_ip(PUBLIC_IPV4))
        self.assertTrue(is_public_ip(PUBLIC_IPV6))

        blocked = [
            "127.0.0.1",
            "127.0.0.2",
            "10.0.0.1",
            "172.16.0.1",
            "192.168.1.1",
            "100.64.0.1",
            "169.254.169.254",
            "0.0.0.0",
            "224.0.0.1",
            "240.0.0.1",
            "::1",
            "::",
            "fe80::1",
            "fe80::1%en0",
            "fc00::1",
            "fd12:3456::1",
            "ff02::1",
            "::ffff:127.0.0.1",
            "::ffff:169.254.169.254",
            "not-an-ip",
        ]
        for addr in blocked:
            with self.subTest(addr=addr):
                self.assertFalse(is_public_ip(addr))

    def test_validate_url_accepts_http_and_https_and_strips_fragment(self) -> None:
        parsed = validate_url("HTTPS://Example.COM/page?a=1#section")
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.hostname, "example.com")
        self.assertEqual(parsed.port, 443)
        self.assertEqual(parsed.target, "/page?a=1")
        self.assertNotIn("#", parsed.url)

        http_parsed = validate_url("http://example.com")
        self.assertEqual(http_parsed.port, 80)
        self.assertEqual(http_parsed.target, "/")

    def test_validate_url_rejects_bad_schemes_credentials_and_localhost(self) -> None:
        invalid_urls = [
            "",
            "example.com",
            "file:///etc/passwd",
            "ftp://example.com/",
            "javascript:alert(1)",
            "https://user:pass@example.com/",
            "https://@example.com/",
            "http://localhost/",
            "http://sub.localhost/",
            "https:///missing-host",
            "https://example.com:99999/",
            "https://example.com/a\r\nb",
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                with self.assertRaises(FetchError):
                    validate_url(url)


class TestFetchHtmlOffline(unittest.TestCase):
    def test_fetches_single_public_page_with_pinned_socket_and_get_only(self) -> None:
        html = "<!doctype html><html><head><title>Example</title></head><body><h1>Hi</h1></body></html>"
        fake_sock = _FakeSocket(PUBLIC_IPV4)
        fake_conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                chunks=[html.encode("utf-8")],
            ),
            sock=fake_sock,
        )

        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]) as mock_dns,
            mock.patch("clickseo.fetch.socket.socket", return_value=fake_sock),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=fake_conn) as mock_https,
        ):
            result = fetch_html("https://example.com/hello")

        mock_dns.assert_called_once_with("example.com", 443, type=socket.SOCK_STREAM)
        self.assertEqual(fake_sock.connected_to, (PUBLIC_IPV4, 443))
        self.assertEqual(mock_https.call_args.kwargs["host"], "example.com")
        self.assertIs(mock_https.call_args.kwargs["sock"], fake_sock)
        self.assertEqual(result.final_url, "https://example.com/hello")
        self.assertEqual(result.html, html)
        self.assertEqual(result.redirects, 0)
        self.assertTrue(fake_conn.closed)

        method, target, headers = fake_conn.requests[0]
        self.assertEqual(method, "GET")
        self.assertEqual(target, "/hello")
        self.assertEqual(headers["Accept-Encoding"], "identity")

    def test_https_pinned_connection_wraps_socket_with_original_hostname(self) -> None:
        fake_sock = _FakeSocket(PUBLIC_IPV4)
        fake_ctx = mock.Mock(spec=ssl.SSLContext)
        wrapped = object()
        fake_ctx.wrap_socket.return_value = wrapped

        conn = _PinnedHTTPSConnection("example.com", 443, fake_sock, 5.0, fake_ctx)
        conn.connect()

        fake_ctx.wrap_socket.assert_called_once_with(fake_sock, server_hostname="example.com")
        self.assertIs(conn.sock, wrapped)

    def test_blocks_mixed_dns_answer_containing_private_ip(self) -> None:
        with (
            mock.patch(
                "clickseo.fetch.socket.getaddrinfo",
                return_value=[_addrinfo(PUBLIC_IPV4), _addrinfo("127.0.0.1")],
            ),
            mock.patch("clickseo.fetch.socket.socket") as mock_sock,
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")

        self.assertIn("non-public", str(ctx.exception).lower())
        mock_sock.assert_not_called()

    def test_blocks_if_connected_peer_ip_is_non_public(self) -> None:
        fake_sock = _FakeSocket(peer_ip="169.254.169.254")
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=fake_sock),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")

        self.assertIn("non-public", str(ctx.exception).lower())
        self.assertTrue(fake_sock.closed)

    def test_follows_validated_relative_redirect_and_reports_final_url(self) -> None:
        first_conn = _FakeConn(
            _FakeResponse(status=301, reason="Moved Permanently", headers={"Location": "/final"})
        )
        second_conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                chunks=[b"<head><title>Final</title></head><body><h1>Done</h1></body>"],
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", side_effect=[_FakeSocket(), _FakeSocket()]),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", side_effect=[first_conn, second_conn]),
        ):
            result = fetch_html("https://example.com/start")

        self.assertEqual(result.final_url, "https://example.com/final")
        self.assertEqual(result.redirects, 1)
        self.assertTrue(first_conn.closed)
        self.assertTrue(second_conn.closed)

    def test_blocks_https_to_http_redirect_without_opening_second_connection(self) -> None:
        first_conn = _FakeConn(
            _FakeResponse(status=302, headers={"Location": "http://example.com/insecure"})
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]) as mock_dns,
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()) as mock_sock,
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=first_conn) as mock_https,
            mock.patch("clickseo.fetch._PinnedHTTPConnection") as mock_http,
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/start")

        self.assertIn("https-to-http", str(ctx.exception).lower())
        self.assertEqual(mock_dns.call_count, 1)
        self.assertEqual(mock_sock.call_count, 1)
        self.assertEqual(mock_https.call_count, 1)
        mock_http.assert_not_called()
        self.assertTrue(first_conn.closed)

    def test_allows_http_to_https_redirect(self) -> None:
        first_conn = _FakeConn(
            _FakeResponse(status=301, reason="Moved Permanently", headers={"Location": "https://example.com/secure"})
        )
        second_conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                chunks=[b"<head><title>Secure</title></head><body><h1>OK</h1></body>"],
            )
        )
        with (
            mock.patch(
                "clickseo.fetch.socket.getaddrinfo",
                side_effect=[[_addrinfo(PUBLIC_IPV4, 80)], [_addrinfo(PUBLIC_IPV4, 443)]],
            ) as mock_dns,
            mock.patch("clickseo.fetch.socket.socket", side_effect=[_FakeSocket(), _FakeSocket()]) as mock_sock,
            mock.patch("clickseo.fetch._PinnedHTTPConnection", return_value=first_conn) as mock_http,
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=second_conn) as mock_https,
        ):
            result = fetch_html("http://example.com/start")

        self.assertEqual(result.final_url, "https://example.com/secure")
        self.assertEqual(result.redirects, 1)
        self.assertEqual(mock_dns.call_count, 2)
        self.assertEqual(mock_sock.call_count, 2)
        mock_http.assert_called_once()
        mock_https.assert_called_once()
        self.assertTrue(first_conn.closed)
        self.assertTrue(second_conn.closed)

    def test_allows_https_to_https_redirect(self) -> None:
        first_conn = _FakeConn(
            _FakeResponse(status=302, headers={"Location": "https://other.example/final"})
        )
        second_conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                chunks=[b"<head><title>Other</title></head><body><h1>OK</h1></body>"],
            )
        )
        with (
            mock.patch(
                "clickseo.fetch.socket.getaddrinfo",
                side_effect=[[_addrinfo(PUBLIC_IPV4, 443)], [_addrinfo(PUBLIC_IPV4, 443)]],
            ) as mock_dns,
            mock.patch("clickseo.fetch.socket.socket", side_effect=[_FakeSocket(), _FakeSocket()]) as mock_sock,
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", side_effect=[first_conn, second_conn]) as mock_https,
        ):
            result = fetch_html("https://example.com/start")

        self.assertEqual(result.final_url, "https://other.example/final")
        self.assertEqual(result.redirects, 1)
        self.assertEqual(mock_dns.call_count, 2)
        self.assertEqual(mock_sock.call_count, 2)
        self.assertEqual(mock_https.call_count, 2)
        self.assertTrue(first_conn.closed)
        self.assertTrue(second_conn.closed)

    def test_blocks_redirect_to_loopback_or_link_local(self) -> None:
        for location in ("https://127.0.0.1/admin", "https://169.254.169.254/latest/meta-data/", "file:///etc/passwd"):
            with self.subTest(location=location):
                first_conn = _FakeConn(
                    _FakeResponse(status=302, headers={"Location": location})
                )
                with (
                    mock.patch(
                        "clickseo.fetch.socket.getaddrinfo",
                        side_effect=[
                            [_addrinfo(PUBLIC_IPV4)],
                            [_addrinfo("127.0.0.1")] if "127.0.0.1" in location else [_addrinfo("169.254.169.254")],
                        ],
                    ),
                    mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
                    mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=first_conn),
                ):
                    with self.assertRaises(FetchError) as ctx:
                        fetch_html("https://example.com/")
                expected = "scheme" if location.startswith("file:") else "non-public"
                self.assertIn(expected, str(ctx.exception).lower())

    def test_enforces_redirect_limit(self) -> None:
        conns = [
            _FakeConn(_FakeResponse(status=302, headers={"Location": f"/hop-{i}"}))
            for i in range(MAX_REDIRECTS + 1)
        ]
        sockets = [_FakeSocket() for _ in range(MAX_REDIRECTS + 1)]
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", side_effect=sockets),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", side_effect=conns),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")

        self.assertIn("too many redirects", str(ctx.exception).lower())

    def test_rejects_unsupported_content_encoding_charset_and_http_error(self) -> None:
        cases = [
            (_FakeResponse(status=404, reason="Not Found"), "404"),
            (_FakeResponse(status=200, headers={"Content-Type": "application/json"}), "unsupported content type"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/html", "Content-Encoding": "gzip"}), "encoding"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/html; charset=iso-8859-1"}), "charset"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/html"}, chunks=[b"\xff\xfe"]), "utf-8"),
        ]
        for response, expected_text in cases:
            with self.subTest(expected_text=expected_text):
                conn = _FakeConn(response)
                with (
                    mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
                    mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
                    mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
                ):
                    with self.assertRaises(FetchError) as ctx:
                        fetch_html("https://example.com/")
                self.assertIn(expected_text, str(ctx.exception).lower())

    def test_rejects_oversized_response_by_header_and_stream(self) -> None:
        declared = _FakeConn(
            _FakeResponse(
                status=200,
                headers={
                    "Content-Type": "text/html",
                    "Content-Length": str(MAX_RESPONSE_BYTES + 1),
                },
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=declared),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")
        self.assertIn("2 mib", str(ctx.exception).lower())

        streamed = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html"},
                chunks=[b"a" * MAX_RESPONSE_BYTES, b"b"],
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=streamed),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")
        self.assertIn("2 mib", str(ctx.exception).lower())

    def test_reports_timeout_and_tls_errors_clearly(self) -> None:
        timeout_conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/html"},
                read_error=TimeoutError("timed out"),
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=timeout_conn),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")
        self.assertIn("timed out", str(ctx.exception).lower())

        tls_conn = _FakeConn(_FakeResponse(), request_error=ssl.SSLError("cert invalid"))
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=tls_conn),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/")
        self.assertIn("tls", str(ctx.exception).lower())


    def test_captures_repeated_x_robots_tag_headers(self) -> None:
        html = "<!doctype html><html><head><title>Example</title></head><body><h1>Hi</h1></body></html>"
        fake_conn = _FakeConn(
            _FakeResponse(
                status=200,
                raw_headers=[
                    ("Content-Type", "text/html; charset=utf-8"),
                    ("X-Robots-Tag", "max-image-preview:large"),
                    ("X-Robots-Tag", "googlebot: noindex"),
                    ("X-Robots-Tag", "   "),
                ],
                chunks=[html.encode("utf-8")],
            ),
            sock=_FakeSocket(PUBLIC_IPV4),
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=fake_conn),
        ):
            result = fetch_html("https://example.com/page")

        self.assertEqual(
            result.x_robots_tags,
            ("max-image-preview:large", "googlebot: noindex"),
        )


class TestCliUrlMode(unittest.TestCase):
    def _run_main(self, args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_url_reuses_audit_html_output_format(self) -> None:
        fake_result = FetchResult(
            final_url="https://example.com/",
            html="<!doctype html><html><head><title>Example</title></head><body><h1>Hello</h1></body></html>",
            redirects=0,
            x_robots_tags=(),
        )
        with mock.patch("clickseo.__main__.fetch_html", return_value=fake_result) as mock_fetch:
            code, stdout, stderr = self._run_main(["--url", "https://example.com/"])

        mock_fetch.assert_called_once_with("https://example.com/")
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("ClickSEO Audit: https://example.com/", stdout)
        self.assertIn("[PASS] Title", stdout)
        self.assertIn("[MISSING] Meta description", stdout)
        self.assertIn("[PASS] H1", stdout)
        self.assertIn("[REVIEW] Canonical URL", stdout)
        self.assertIn("[PASS] Indexability signals", stdout)
        self.assertIn("No noindex detected", stdout)
        self.assertIn("Summary: 3 passed, 1 missing, 1 to review", stdout)

    def test_cli_url_reports_redirect_canonical_and_header_only_noindex(self) -> None:
        fake_result = FetchResult(
            final_url="https://example.com/docs/guide",
            html=(
                '<!doctype html><html><head><title>Guide</title>'
                '<meta name="description" content="Docs">'
                '<link rel="canonical" href="guide">'
                "</head><body><h1>Guide</h1></body></html>"
            ),
            redirects=1,
            x_robots_tags=("noindex, nofollow",),
        )
        with mock.patch("clickseo.__main__.fetch_html", return_value=fake_result):
            code, stdout, stderr = self._run_main(["--url", "https://example.com/old"])

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("[PASS] Canonical URL", stdout)
        self.assertIn("Points to this page: https://example.com/docs/guide", stdout)
        self.assertIn("[REVIEW] Indexability signals", stdout)
        self.assertIn("X-Robots-Tag", stdout)
        self.assertIn("Summary: 4 passed, 0 missing, 1 to review", stdout)

    def test_cli_url_prints_clear_error_on_fetch_failure(self) -> None:
        with mock.patch("clickseo.__main__.fetch_html", side_effect=FetchError("Non-public destination is not allowed.")):
            code, stdout, stderr = self._run_main(["--url", "http://127.0.0.1/"])

        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("non-public", stderr.lower())

    def test_cli_rejects_both_path_and_url_or_neither(self) -> None:
        for args in ([], ["examples/demo.html", "--url", "https://example.com/"]):
            with self.subTest(args=args):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as ctx:
                    main(args)
                self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
