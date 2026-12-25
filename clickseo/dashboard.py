from __future__ import annotations

import html as html_lib
import json
import re
import threading
from html.parser import HTMLParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from clickseo.__main__ import CHECKS, SKIP_REASON_LABELS
from clickseo.audit import CheckResult, audit_page
from clickseo.crawl import (
    DEFAULT_MAX_PAGES,
    MAX_PAGES_LIMIT,
    MIN_PAGES,
    SiteAuditResult,
    crawl_site,
)
from clickseo.fetch import FetchError, fetch_html

HOST = "127.0.0.1"
PORT = 8765
MAX_INPUT_BYTES = 2 * 1024 * 1024  # 2 MiB
MAX_URL_REQUEST_BYTES = 8 * 1024  # 8 KiB
MAX_X_ROBOTS_TAGS = 50
MAX_X_ROBOTS_TOTAL_BYTES = 8 * 1024
MAX_PREVIEW_PAGE_URL_LENGTH = 4096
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
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class _HeadDescriptionInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_head = False
        self.head_count = 0
        self.head_start: tuple[int, int] | None = None
        self.head_tag_text: str | None = None
        self.head_is_self_closing = False
        self.description_tags: list[tuple[tuple[int, int], str, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self.head_count += 1
            self._in_head = True
            if self.head_start is None:
                self.head_start = self.getpos()
                self.head_tag_text = self.get_starttag_text()
                self.head_is_self_closing = False
        elif tag == "meta" and self._in_head:
            attr_map: dict[str, str | None] = {}
            for key, value in attrs:
                attr_map.setdefault(key.lower(), value)
            name = attr_map.get("name")
            if name is not None and name.lower() == "description":
                content = attr_map.get("content")
                has_content = content is not None and bool(content.strip())
                raw_text = self.get_starttag_text() or ""
                self.description_tags.append((self.getpos(), raw_text, has_content))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self.head_count += 1
            if self.head_start is None:
                self.head_start = self.getpos()
                self.head_tag_text = self.get_starttag_text()
                self.head_is_self_closing = True
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self._in_head = False


def sanitize_filename(raw_name: str | None) -> str:
    if not raw_name:
        return "uploaded.html"
    decoded = _CONTROL_CHARS_RE.sub("", unquote(raw_name)).strip()
    basename = decoded.replace("\\", "/").split("/")[-1].strip()
    return basename or "uploaded.html"


def build_fixed_filename(raw_name: str | None) -> str:
    base = sanitize_filename(raw_name)
    lower = base.lower()
    if lower.endswith(".html"):
        stem = base[:-5]
    elif lower.endswith(".htm"):
        stem = base[:-4]
    else:
        stem = base
    safe_stem = _UNSAFE_FILENAME_RE.sub("-", stem).strip(".-_")
    if not safe_stem:
        safe_stem = "page"
    return f"{safe_stem}-fixed.html"


def _serialize_check(check: CheckResult) -> dict[str, str | None]:
    return {
        "code": check.code,
        "label": check.label,
        "status": check.status,
        "category": check.category,
        "detail": check.detail,
        "fix": check.fix,
    }


def build_report(
    filename: str,
    html: str,
    *,
    page_url: str | None = None,
    x_robots_tags: tuple[str, ...] | None = None,
) -> dict[str, object]:
    check_results = audit_page(html, page_url=page_url, x_robots_tags=x_robots_tags)
    checks: list[dict[str, str | None]] = []
    passed = 0
    missing = 0
    review = 0
    for check in check_results:
        checks.append(_serialize_check(check))
        if check.status == "MISSING":
            missing += 1
        elif check.status == "REVIEW":
            review += 1
        else:
            passed += 1
    return {
        "filename": filename,
        "passed": passed,
        "missing": missing,
        "review": review,
        "total": len(checks),
        "checks": checks,
    }


def serialize_site_audit(result: SiteAuditResult) -> dict[str, object]:
    """Serialize a SiteAuditResult to JSON without returning raw HTML."""
    skipped_counts: dict[str, int] = {}
    for item in result.skipped:
        skipped_counts[item.reason] = skipped_counts.get(item.reason, 0) + 1
    skipped_reasons = [
        {
            "reason": reason,
            "label": SKIP_REASON_LABELS.get(reason, reason),
            "count": count,
        }
        for reason, count in skipped_counts.items()
    ]

    pages_data: list[dict[str, object]] = []
    for page in result.pages:
        if page.status == "failed":
            pages_data.append(
                {
                    "url": page.url,
                    "status": "failed",
                    "error": page.error or "Request failed.",
                    "checks": [],
                }
            )
            continue

        if page.checks:
            checks = [_serialize_check(item) for item in page.checks]
        else:
            issues = set(page.issues)
            checks = [
                {
                    "code": code,
                    "label": label,
                    "status": "MISSING" if code in issues else "PASS",
                    "category": "core",
                    "detail": None,
                    "fix": fix if code in issues else None,
                }
                for code, label, fix in CHECKS
            ]
        pages_data.append(
            {
                "url": page.url,
                "status": "audited",
                "error": None,
                "checks": checks,
            }
        )

    if result.queued_remaining > 0:
        coverage_partial = True
        coverage_message = (
            f"Partial coverage — stopped at the {result.max_pages}-page limit "
            f"with {result.queued_remaining} queued page(s) not visited."
        )
    elif result.failed_count > 0 or result.skipped_count > 0:
        coverage_partial = True
        coverage_message = (
            f"Partial coverage — limited crawl (max {result.max_pages} pages); "
            "not all linked pages were audited."
        )
    else:
        coverage_partial = False
        coverage_message = (
            f"Limited crawl checked {result.audited_count} discovered same-origin HTML page(s) "
            f"(max {result.max_pages}); this is not a complete website audit."
        )

    return {
        "source": "site",
        "start_url": result.start_url,
        "max_pages": result.max_pages,
        "attempts": result.attempts,
        "audited": result.audited_count,
        "skipped": result.skipped_count,
        "failed": result.failed_count,
        "queued_remaining": result.queued_remaining,
        "crawl_delay": result.crawl_delay,
        "robots_status": result.robots_status,
        "skipped_reasons": skipped_reasons,
        "coverage_partial": coverage_partial,
        "coverage_message": coverage_message,
        "broken_links_count": len(result.broken_links),
        "link_tracking_truncated": result.link_tracking_truncated,
        "broken_links": [
            {
                "url": item.url,
                "status_code": item.status_code,
                "final_url": item.final_url,
                "source_pages": list(item.source_pages),
                "source_count": item.source_count,
                "sources_truncated": item.sources_truncated,
            }
            for item in result.broken_links
        ],
        "pages": pages_data,
    }


def build_meta_description_tag(description: str) -> str:
    escaped = html_lib.escape(description.strip(), quote=True)
    return f'<meta name="description" content="{escaped}">'


def _pos_to_offset(lines: list[str], pos: tuple[int, int]) -> int:
    lineno, col = pos
    return sum(len(line) for line in lines[: lineno - 1]) + col


def prepare_meta_description_preview(
    html: str,
    description: str,
) -> tuple[str, str, bool, str | None]:
    """Build a preview meta tag and apply it in memory without duplicating tags.

    Returns (preview_html, meta_tag, can_apply_safely, unsafe_reason).
    """
    meta_tag = build_meta_description_tag(description)
    inspector = _HeadDescriptionInspector()
    inspector.feed(html)
    inspector.close()

    if inspector.head_count > 1:
        return (
            html,
            meta_tag,
            False,
            "Multiple <head> sections were found; fix cannot be applied safely for download.",
        )

    if len(inspector.description_tags) > 1:
        return (
            html,
            meta_tag,
            False,
            "Multiple meta description tags were found in <head>; download is unavailable to avoid duplicates.",
        )

    if len(inspector.description_tags) == 1:
        pos, raw_text, has_content = inspector.description_tags[0]
        if has_content:
            return (
                html,
                meta_tag,
                False,
                "A non-empty meta description already exists in <head>; download is unavailable to avoid duplicates.",
            )
        if not description.strip():
            return (
                html,
                meta_tag,
                False,
                "Enter a non-empty meta description before downloading.",
            )
        if not raw_text:
            return (
                html,
                meta_tag,
                False,
                "The existing meta description tag could not be replaced safely.",
            )
        lines = html.splitlines(keepends=True)
        start_offset = _pos_to_offset(lines, pos)
        end_offset = start_offset + len(raw_text)
        updated_html = f"{html[:start_offset]}{meta_tag}{html[end_offset:]}"
        return updated_html, meta_tag, True, None

    newline = "\r\n" if "\r\n" in html else "\n"
    if inspector.head_start is None or inspector.head_tag_text is None:
        fallback_html = f"<head>{newline}  {meta_tag}{newline}</head>{newline}{html}"
        return (
            fallback_html,
            meta_tag,
            False,
            "No <head> element was found; the meta description could not be inserted safely for download.",
        )

    lines = html.splitlines(keepends=True)
    start_offset = _pos_to_offset(lines, inspector.head_start)
    end_offset = start_offset + len(inspector.head_tag_text)

    if inspector.head_is_self_closing or inspector.head_tag_text.rstrip().endswith("/>"):
        replacement = f"<head>{newline}  {meta_tag}{newline}</head>"
        updated_html = f"{html[:start_offset]}{replacement}{html[end_offset:]}"
    else:
        updated_html = f"{html[:end_offset]}{newline}  {meta_tag}{html[end_offset:]}"

    if not description.strip():
        return (
            updated_html,
            meta_tag,
            False,
            "Enter a non-empty meta description before downloading.",
        )

    return updated_html, meta_tag, True, None


def inject_meta_description(html: str, description: str) -> tuple[str, str]:
    updated_html, meta_tag, _safe, _reason = prepare_meta_description_preview(html, description)
    return updated_html, meta_tag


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
            elif self.path == "/api/audit-site":
                self._handle_audit_site()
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

        report = build_report(
            result.final_url,
            result.html,
            page_url=result.final_url,
            x_robots_tags=result.x_robots_tags,
        )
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
        # Return fetched HTML and X-Robots-Tag headers only in memory when needed
        # for consistent meta description fix preview without re-fetching.
        if missing_description:
            report["html"] = result.html
            report["x_robots_tags"] = list(result.x_robots_tags)
        self._send_json(HTTPStatus.OK, report)

    def _handle_audit_site(self) -> None:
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

        allowed_keys = {"url", "max_pages"}
        if not isinstance(data, dict) or "url" not in data or not set(data.keys()).issubset(allowed_keys):
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                "Request body must be a JSON object with 'url' and optional 'max_pages'.",
            )

        raw_url = data.get("url")
        if not isinstance(raw_url, str) or not raw_url.strip():
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Please enter a public HTTP(S) starting URL.")

        raw_max_pages = data.get("max_pages", DEFAULT_MAX_PAGES)
        if not isinstance(raw_max_pages, int) or isinstance(raw_max_pages, bool):
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                f"Page limit must be an integer between {MIN_PAGES} and {MAX_PAGES_LIMIT}.",
            )
        if raw_max_pages < MIN_PAGES or raw_max_pages > MAX_PAGES_LIMIT:
            raise _PayloadError(
                HTTPStatus.BAD_REQUEST,
                f"Page limit must be between {MIN_PAGES} and {MAX_PAGES_LIMIT}.",
            )

        crawl_lock: threading.Lock = self.server.crawl_lock  # type: ignore[attr-defined]
        if not crawl_lock.acquire(blocking=False):
            raise _PayloadError(
                HTTPStatus.CONFLICT,
                "Another website crawl is already running. Wait for it to finish before starting a new one.",
            )

        try:
            result = crawl_site(raw_url.strip(), max_pages=raw_max_pages)
        except FetchError as exc:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, str(exc)) from exc
        finally:
            crawl_lock.release()

        self._send_json(HTTPStatus.OK, serialize_site_audit(result))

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
        raw_source = data.get("source")
        if raw_source is None:
            source = "file"
        elif raw_source in {"file", "url"}:
            source = raw_source
        else:
            raise _PayloadError(HTTPStatus.BAD_REQUEST, "Invalid preview source.")

        raw_page_url = data.get("page_url")
        raw_x_robots = data.get("x_robots_tags")
        preview_page_url: str | None = None
        preview_x_robots: tuple[str, ...] | None = None

        if source == "file":
            if raw_page_url is not None or raw_x_robots is not None:
                raise _PayloadError(
                    HTTPStatus.BAD_REQUEST,
                    "page_url and x_robots_tags are not accepted for local file previews.",
                )
        else:
            if raw_page_url is not None:
                if (
                    not isinstance(raw_page_url, str)
                    or len(raw_page_url) > MAX_PREVIEW_PAGE_URL_LENGTH
                    or _CONTROL_CHARS_RE.search(raw_page_url)
                ):
                    raise _PayloadError(HTTPStatus.BAD_REQUEST, "Invalid page_url.")
                preview_page_url = raw_page_url.strip() or None

            if raw_x_robots is not None:
                if not isinstance(raw_x_robots, list) or len(raw_x_robots) > MAX_X_ROBOTS_TAGS:
                    raise _PayloadError(HTTPStatus.BAD_REQUEST, "Invalid x_robots_tags.")
                total_header_bytes = 0
                cleaned_headers: list[str] = []
                for item in raw_x_robots:
                    if not isinstance(item, str) or _CONTROL_CHARS_RE.search(item):
                        raise _PayloadError(HTTPStatus.BAD_REQUEST, "Invalid x_robots_tags.")
                    total_header_bytes += len(item.encode("utf-8"))
                    if total_header_bytes > MAX_X_ROBOTS_TOTAL_BYTES:
                        raise _PayloadError(
                            HTTPStatus.BAD_REQUEST,
                            "x_robots_tags exceeds the allowed size limit.",
                        )
                    stripped = item.strip()
                    if stripped:
                        cleaned_headers.append(stripped)
                preview_x_robots = tuple(cleaned_headers)
            else:
                preview_x_robots = ()

        filename = sanitize_filename(raw_filename if isinstance(raw_filename, str) else None)
        preview_html, meta_tag, can_apply_safely, unsafe_reason = prepare_meta_description_preview(
            raw_html,
            description,
        )
        report = build_report(
            filename,
            preview_html,
            page_url=preview_page_url,
            x_robots_tags=preview_x_robots,
        )
        checks = report["checks"]
        description_passes = isinstance(checks, list) and any(
            isinstance(item, dict)
            and item.get("code") == "missing_description"
            and item.get("status") == "PASS"
            for item in checks
        )

        # Double-check the resulting HTML never has duplicate meta description tags.
        post_inspector = _HeadDescriptionInspector()
        post_inspector.feed(preview_html)
        post_inspector.close()
        single_description_tag = len(post_inspector.description_tags) == 1

        response_data: dict[str, object] = {
            "meta_tag": meta_tag,
            "report": report,
            "downloadable": False,
            "download_reason": None,
        }

        if source != "file":
            response_data["download_reason"] = (
                "Website URL mode is preview-only. Download is available only for uploaded HTML files."
            )
        elif not can_apply_safely:
            response_data["download_reason"] = unsafe_reason
        elif not description_passes:
            response_data["download_reason"] = (
                "The preview still reports a missing meta description; download is unavailable."
            )
        elif not single_description_tag:
            response_data["download_reason"] = (
                "Download is unavailable because the preview would not contain exactly one meta description tag."
            )
        else:
            response_data["downloadable"] = True
            response_data["download_filename"] = build_fixed_filename(raw_filename if isinstance(raw_filename, str) else None)
            response_data["fixed_html"] = preview_html

        self._send_json(HTTPStatus.OK, response_data)

    def log_message(self, format: str, *args: object) -> None:
        # Keep stdout/stderr clean during normal use and tests.
        return


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
    ) -> None:
        super().__init__(server_address, handler_class)
        self.crawl_lock = threading.Lock()


def create_server(host: str = HOST, port: int = PORT) -> DashboardServer:
    return DashboardServer((host, port), DashboardHandler)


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
