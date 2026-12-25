from __future__ import annotations

import html as html_lib
import json
import re
from html.parser import HTMLParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from clickseo.__main__ import CHECKS
from clickseo.audit import audit_html
from clickseo.fetch import FetchError, fetch_html

HOST = "127.0.0.1"
PORT = 8765
MAX_INPUT_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_URL_REQUEST_BYTES = 8 * 1024  # 8 KiB
STATIC_DIR = Path(__file__).resolve().parent / "static"

STATIC_ROUTES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

ALLOWED_FETCH_SITES = {"same-origin", "none"}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


class _HeadStartFinder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.head_start: tuple[int, int] | None = None
        self.head_tag_text: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head" and self.head_start is None:
            self.head_start = self.getpos()
            self.head_tag_text = self.get_starttag_text()


def sanitize_filename(raw_name: str | None) -> str:
    if not raw_name:
        return "uploaded.html"
    decoded = _CONTROL_CHARS_RE.sub("", unquote(raw_name)).strip()
    basename = decoded.replace("\\", "/").split("/")[-1].strip()
    return basename or "uploaded.html"


def build_report(filename: str, html: str) -> dict[str, object]:
    issues = set(audit_html(html))
    checks: list[dict[str, str | None]] = []
    passed = 0
    missing = 0
    for code, label, fix in CHECKS:
        if code in issues:
            checks.append(
                {
                    "code": code,
                    "label": label,
                    "status": "MISSING",
                    "fix": fix,
                }
            )
            missing += 1
        else:
            checks.append(
                {
                    "code": code,
                    "label": label,
                    "status": "PASS",
                    "fix": None,
                }
            )
            passed += 1
    return {
        "filename": filename,
        "passed": passed,
        "missing": missing,
        "total": len(CHECKS),
        "checks": checks,
    }


def build_meta_description_tag(description: str) -> str:
    escaped = html_lib.escape(description.strip(), quote=True)
    return f'<meta name="description" content="{escaped}">'


def inject_meta_description(html: str, description: str) -> tuple[str, str]:
    meta_tag = build_meta_description_tag(description)
    finder = _HeadStartFinder()
    finder.feed(html)
    finder.close()

    if finder.head_start is None or finder.head_tag_text is None:
        return f"<head>\n  {meta_tag}\n</head>\n{html}", meta_tag

    lineno, col = finder.head_start
    lines = html.splitlines(keepends=True)
    start_offset = sum(len(line) for line in lines[: lineno - 1]) + col
    end_offset = start_offset + len(finder.head_tag_text)

    if finder.head_tag_text.rstrip().endswith("/>"):
        replacement = f"<head>\n  {meta_tag}\n</head>"
        return f"{html[:start_offset]}{replacement}{html[end_offset:]}", meta_tag

    return f"{html[:end_offset]}\n  {meta_tag}{html[end_offset:]}", meta_tag


class _PayloadError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _read_request_body(
    handler: BaseHTTPRequestHandler,
    *,
    max_bytes: int = MAX_INPUT_BYTES,
    limit_message: str = "File exceeds the 2 MiB size limit.",
) -> bytes:
    raw_length = handler.headers.get("Content-Length")
    if raw_length is None:
        raise _PayloadError(
            HTTPStatus.LENGTH_REQUIRED,
            "Missing Content-Length header.",
        )
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise _PayloadError(
            HTTPStatus.BAD_REQUEST,
            "Invalid Content-Length header.",
        ) from exc

    if length < 0:
        raise _PayloadError(
            HTTPStatus.BAD_REQUEST,
            "Invalid Content-Length header.",
        )
    if length > max_bytes:
        # Drain a bounded amount so clients sending slightly oversized bodies
        # can read the 413 JSON response instead of hitting BrokenPipeError.
        remaining = min(length, max_bytes + 1024 * 1024)
        while remaining > 0:
            chunk = handler.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
        raise _PayloadError(
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            limit_message,
        )

    body = handler.rfile.read(length)
    if len(body) > max_bytes:
        raise _PayloadError(
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            limit_message,
        )
    return body


def _decode_utf8(body: bytes, error_message: str) -> str:
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise _PayloadError(HTTPStatus.BAD_REQUEST, error_message) from exc


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "ClickSEODashboard"

    def _expected_host(self) -> str:
        port = self.server.server_address[1]
        return f"{HOST}:{port}"

    def _expected_origin(self) -> str:
        return f"http://{self._expected_host()}"

    def _validate_host(self) -> None:
        host = (self.headers.get("Host") or "").strip().lower()
        expected = self._expected_host().lower()
        if host != expected:
            raise _PayloadError(HTTPStatus.FORBIDDEN, "Invalid Host header.")

    def _validate_same_origin(self) -> None:
        origin = self.headers.get("Origin")
        if origin is not None and origin.strip().lower() != self._expected_origin().lower():
            raise _PayloadError(HTTPStatus.FORBIDDEN, "Cross-origin requests are not allowed.")

        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site is not None and fetch_site.strip().lower() not in ALLOWED_FETCH_SITES:
            raise _PayloadError(HTTPStatus.FORBIDDEN, "Cross-origin requests are not allowed.")

    def _content_type(self) -> str:
        return (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()

    def _send_bytes(
        self,
        status: HTTPStatus,
        content_type: str,
        payload: bytes,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: HTTPStatus, data: dict[str, object]) -> None:
        payload = json.dumps(data).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", payload)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})

    def do_GET(self) -> None:
        try:
            self._validate_host()
        except _PayloadError as exc:
            self.close_connection = True
            self._send_error_json(exc.status, exc.message)
            return

        route = STATIC_ROUTES.get(self.path)
        if route is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Not found.")
            return

        asset_name, content_type = route
        asset_path = STATIC_DIR / asset_name
        try:
            payload = asset_path.read_bytes()
        except OSError:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "Dashboard asset could not be loaded.",
            )
            return

        self._send_bytes(HTTPStatus.OK, content_type, payload)

    def do_POST(self) -> None:
        try:
            self._validate_host()
            self._validate_same_origin()
            if self.path == "/api/audit":
                self._handle_audit()
            elif self.path == "/api/audit-url":
                self._handle_audit_url()
            elif self.path == "/api/preview-fix":
                self._handle_preview_fix()
            else:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Not found.")
        except _PayloadError as exc:
            self.close_connection = True
            self._send_error_json(exc.status, exc.message)

    def _handle_audit(self) -> None:
        if self._content_type() == "application/json":
            raise _PayloadError(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                "Send raw UTF-8 HTML file bytes to /api/audit (server-side file paths are not accepted).",
            )

        body = _read_request_body(self)
        if not body:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Please choose a non-empty HTML file.")

        html = _decode_utf8(body, "File is not valid UTF-8.")
        filename = sanitize_filename(self.headers.get("X-Filename"))
        self._send_json(HTTPStatus.OK, build_report(filename, html))

    def _handle_audit_url(self) -> None:
        if self._content_type() != "application/json":
            raise _PayloadError(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                "Content-Type must be application/json.",
            )

        body = _read_request_body(
            self,
            max_bytes=MAX_URL_REQUEST_BYTES,
            limit_message="Request body exceeds the 8 KiB size limit.",
        )
        text = _decode_utf8(body, "Request body is not valid UTF-8.")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Request body must be valid JSON.") from exc

        if not isinstance(data, dict) or set(data.keys()) != {"url"}:
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                "Request body must be a JSON object containing only 'url'.",
            )

        raw_url = data.get("url")
        if not isinstance(raw_url, str) or not raw_url.strip():
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Please enter an HTTP(S) URL.")

        try:
            result = fetch_html(raw_url.strip())
        except FetchError as exc:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, str(exc)) from exc

        report = build_report(result.final_url, result.html)
        checks = report["checks"]
        missing_description = isinstance(checks, list) and any(
            isinstance(item, dict)
            and item.get("code") == "missing_description"
            and item.get("status") == "MISSING"
            for item in checks
        )
        report["source"] = "url"
        report["final_url"] = result.final_url
        report["redirects"] = result.redirects
        # Return fetched HTML only in memory when needed for meta description fix preview.
        if missing_description:
            report["html"] = result.html
        self._send_json(HTTPStatus.OK, report)

    def _handle_preview_fix(self) -> None:
        if self._content_type() != "application/json":
            raise _PayloadError(
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                "Content-Type must be application/json.",
            )

        body = _read_request_body(self)
        text = _decode_utf8(body, "Request body is not valid UTF-8.")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Request body must be valid JSON.") from exc

        if not isinstance(data, dict):
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Request body must be a JSON object.")
        if "path" in data:
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                "Server-side file paths are not accepted.",
            )

        raw_html = data.get("html")
        description = data.get("description")
        if not isinstance(raw_html, str) or not isinstance(description, str):
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                "Both 'html' and 'description' must be strings.",
            )

        try:
            html_bytes = raw_html.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                "HTML content is not valid UTF-8.",
            ) from exc

        if len(html_bytes) > MAX_INPUT_BYTES:
            raise _PayloadError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                "File exceeds the 2 MiB size limit.",
            )

        raw_filename = data.get("filename")
        filename = sanitize_filename(raw_filename if isinstance(raw_filename, str) else None)
        preview_html, meta_tag = inject_meta_description(raw_html, description)
        report = build_report(filename, preview_html)
        self._send_json(
            HTTPStatus.OK,
            {
                "meta_tag": meta_tag,
                "report": report,
            },
        )

    def log_message(self, format: str, *args: object) -> None:
        # Keep stdout/stderr clean during normal use and tests.
        return


def create_server(host: str = HOST, port: int = PORT) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    server.daemon_threads = True
    return server


def main() -> int:
    server = create_server(HOST, PORT)
    print(f"ClickSEO dashboard running at http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ClickSEO dashboard.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
