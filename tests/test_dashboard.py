import http.client
import json
import threading
import unittest
from pathlib import Path

from unittest import mock

from clickseo.audit import audit_html
from clickseo.dashboard import (
    HOST,
    MAX_INPUT_BYTES,
    MAX_URL_REQUEST_BYTES,
    PORT,
    build_fixed_filename,
    create_server,
    inject_meta_description,
    prepare_meta_description_preview,
    sanitize_filename,
)
from clickseo.crawl import BrokenInternalLink, PageAuditResult, SiteAuditResult, SkippedLink
from clickseo.fetch import FetchError, FetchResult


class TestDashboardHelpers(unittest.TestCase):
    def test_defaults_bind_to_localhost_8765(self) -> None:
        self.assertEqual(HOST, "127.0.0.1")
        self.assertEqual(PORT, 8765)

    def test_sanitize_filename_strips_paths_and_controls(self) -> None:
        self.assertEqual(sanitize_filename("../../etc/passwd"), "passwd")
        self.assertEqual(sanitize_filename(r"C:\secret\page.html"), "page.html")
        self.assertEqual(sanitize_filename("dir%2Fdemo.html\r\n"), "demo.html")
        self.assertEqual(sanitize_filename(None), "uploaded.html")

    def test_build_fixed_filename_is_safe_and_ends_with_fixed_html(self) -> None:
        self.assertEqual(build_fixed_filename("demo.html"), "demo-fixed.html")
        self.assertEqual(build_fixed_filename("My Page.HTM"), "My-Page-fixed.html")
        self.assertEqual(build_fixed_filename("../../secret/report:1?.html"), "report-1-fixed.html")
        self.assertEqual(build_fixed_filename("..."), "page-fixed.html")
        self.assertEqual(build_fixed_filename(None), "uploaded-fixed.html")

    def test_prepare_preview_replaces_empty_tag_and_prevents_duplicates(self) -> None:
        html_empty_tag = (
            "<!doctype html><html><head>\n"
            '  <title>T</title>\n  <meta name="description" content="   ">\n'
            "</head><body><h1>H</h1><!-- keep --></body></html>"
        )
        updated, tag, safe, reason = prepare_meta_description_preview(html_empty_tag, "Fresh summary")
        self.assertTrue(safe)
        self.assertIsNone(reason)
        self.assertEqual(updated.count('name="description"'), 1)
        self.assertIn(tag, updated)
        self.assertIn("<!-- keep -->", updated)
        self.assertEqual(audit_html(updated), [])

        html_existing = (
            '<!doctype html><html><head><title>T</title><meta name="description" content="Already here">'
            "</head><body><h1>H</h1></body></html>"
        )
        unchanged, _, safe, reason = prepare_meta_description_preview(html_existing, "New")
        self.assertFalse(safe)
        self.assertIn("duplicate", (reason or "").lower())
        self.assertEqual(unchanged, html_existing)

        html_multiple = (
            '<!doctype html><html><head><title>T</title><meta name="description">'
            '<meta name="DESCRIPTION" content=""></head><body><h1>H</h1></body></html>'
        )
        unchanged_multi, _, safe, reason = prepare_meta_description_preview(html_multiple, "New")
        self.assertFalse(safe)
        self.assertIn("multiple", (reason or "").lower())
        self.assertEqual(unchanged_multi, html_multiple)

        html_multi_head = (
            "<!doctype html><html><head><title>T</title></head><head></head><body><h1>H</h1></body></html>"
        )
        unchanged_head, _, safe, reason = prepare_meta_description_preview(html_multi_head, "New")
        self.assertFalse(safe)
        self.assertIn("multiple <head>", (reason or "").lower())
        self.assertEqual(unchanged_head, html_multi_head)

        html_no_head = "<!doctype html><html><body><h1>H</h1></body></html>"
        _, _, safe, reason = prepare_meta_description_preview(html_no_head, "New")
        self.assertFalse(safe)
        self.assertIn("no <head>", (reason or "").lower())

    def test_inject_meta_description_handles_missing_and_self_closing_head(self) -> None:
        updated_missing, tag = inject_meta_description(
            "<html><body><h1>Hi</h1></body></html>",
            'A "quoted" & <safe> summary',
        )
        self.assertEqual(
            tag,
            '<meta name="description" content="A &quot;quoted&quot; &amp; &lt;safe&gt; summary">',
        )
        self.assertTrue(updated_missing.startswith("<head>\n  <meta name=\"description\""))

        updated_self_closing, _ = inject_meta_description(
            "<html><head/><body><h1>Hi</h1></body></html>",
            "Summary",
        )
        self.assertIn("<head>\n  <meta name=\"description\" content=\"Summary\">\n</head>", updated_self_closing)


class TestDashboardServer(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server("127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            data = response.read()
            resp_headers = {k.lower(): v for k, v in response.getheaders()}
            return response.status, resp_headers, data
        finally:
            conn.close()

    def test_serves_dashboard_assets_and_security_headers(self) -> None:
        status, headers, body = self._request("GET", "/")
        html = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("Click", html)
        self.assertIn("SEO", html)
        self.assertIn("by Made to Click", html)
        self.assertIn("Content-Security-Policy".lower(), headers)
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertIn('id="preview-fix-btn" class="btn btn-secondary" type="submit" disabled', html)
        self.assertIn('id="print-report-btn"', html)
        self.assertIn('id="site-print-report-btn"', html)
        self.assertIn('id="print-report"', html)
        self.assertIn('id="report-site-audited-section"', html)
        self.assertIn('id="report-site-failed-section"', html)
        self.assertIn('id="mode-site-btn"', html)
        self.assertIn('id="site-panel"', html)
        self.assertIn("Proposed fix — not applied", html)

        status, _, css_body = self._request("GET", "/static/styles.css")
        css = css_body.decode("utf-8").lower()
        self.assertEqual(status, 200)
        self.assertIn("#ff4549", css)
        self.assertIn("white-space: pre-wrap;", css)
        self.assertIn("overflow-wrap: anywhere;", css)
        self.assertIn("@media print", css)
        self.assertIn("size: a4;", css)

        status, _, js_body = self._request("GET", "/static/app.js")
        js = js_body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("/api/audit", js)
        self.assertIn("previewRequestId", js)
        self.assertIn("AbortController", js)
        self.assertIn("sanitizeReportUrl", js)
        self.assertIn("window.print", js)

        status, _, _ = self._request("GET", "/unknown")
        self.assertEqual(status, 404)

    def test_audit_endpoint_reports_demo_html_and_leaves_file_unchanged(self) -> None:
        demo_path = Path(__file__).resolve().parent.parent / "examples" / "demo.html"
        original_bytes = demo_path.read_bytes()

        status, _, body = self._request(
            "POST",
            "/api/audit",
            body=original_bytes,
            headers={
                "Content-Type": "application/octet-stream",
                "X-Filename": "examples%2Fdemo.html",
            },
        )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["filename"], "demo.html")
        self.assertEqual(data["passed"], 3)
        self.assertEqual(data["missing"], 1)
        self.assertEqual(data["review"], 1)
        self.assertEqual(data["total"], 5)

        by_code = {item["code"]: item for item in data["checks"]}
        self.assertEqual(by_code["missing_title"]["status"], "PASS")
        self.assertEqual(by_code["missing_description"]["status"], "MISSING")
        self.assertTrue(by_code["missing_description"]["fix"])
        self.assertEqual(by_code["missing_h1"]["status"], "PASS")
        self.assertEqual(by_code["canonical_url"]["status"], "REVIEW")
        self.assertEqual(by_code["canonical_url"]["category"], "review")
        self.assertIsNone(by_code["canonical_url"]["fix"])
        self.assertEqual(by_code["indexability"]["status"], "PASS")
        self.assertIn("headers were not checked", (by_code["indexability"]["detail"] or "").lower())
        self.assertEqual(demo_path.read_bytes(), original_bytes)

    def test_audit_endpoint_rejects_empty_invalid_utf8_json_and_oversized_input(self) -> None:
        status, _, body = self._request(
            "POST",
            "/api/audit",
            body=b"",
            headers={"Content-Type": "application/octet-stream"},
        )
        self.assertEqual(status, 400)
        self.assertIn("empty", json.loads(body.decode("utf-8"))["error"].lower())

        status, _, body = self._request(
            "POST",
            "/api/audit",
            body=b"\xff\xfe\x00\x00",
            headers={"Content-Type": "application/octet-stream"},
        )
        self.assertEqual(status, 400)
        self.assertIn("utf-8", json.loads(body.decode("utf-8"))["error"].lower())

        status, _, body = self._request(
            "POST",
            "/api/audit",
            body=json.dumps({"path": "/etc/passwd"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 415)
        self.assertIn("file paths", json.loads(body.decode("utf-8"))["error"].lower())

        oversized = b"a" * (MAX_INPUT_BYTES + 1)
        try:
            status, _, body = self._request(
                "POST",
                "/api/audit",
                body=oversized,
                headers={"Content-Type": "application/octet-stream"},
            )
            self.assertEqual(status, 413)
            self.assertIn("2 mib", json.loads(body.decode("utf-8"))["error"].lower())
        except (BrokenPipeError, ConnectionResetError):
            self.fail("Server closed socket before returning 413 JSON response.")

    def test_audit_endpoint_accepts_exact_2_mib_utf8_file(self) -> None:
        prefix = b"<!doctype html><html><head><title>T</title><meta name=\"description\" content=\"D\"></head><body><h1>H</h1><!--"
        suffix = b"--></body></html>"
        padding = b"x" * (MAX_INPUT_BYTES - len(prefix) - len(suffix))
        payload = prefix + padding + suffix
        self.assertEqual(len(payload), MAX_INPUT_BYTES)

        status, _, body = self._request(
            "POST",
            "/api/audit",
            body=payload,
            headers={"Content-Type": "application/octet-stream", "X-Filename": "max.html"},
        )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["passed"], 4)
        self.assertEqual(data["missing"], 0)
        self.assertEqual(data["review"], 1)

    def test_preview_fix_escapes_tag_and_reaudits_in_memory(self) -> None:
        demo_path = Path(__file__).resolve().parent.parent / "examples" / "demo.html"
        original_text = demo_path.read_text(encoding="utf-8")

        payload = json.dumps(
            {
                "filename": "demo.html",
                "html": original_text,
                "description": 'Fast <script>alert("x")</script> & local SEO',
            }
        ).encode("utf-8")
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(
            data["meta_tag"],
            '<meta name="description" content="Fast &lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; local SEO">',
        )
        self.assertEqual(data["report"]["passed"], 4)
        self.assertEqual(data["report"]["missing"], 0)
        self.assertEqual(data["report"]["review"], 1)
        self.assertTrue(data["downloadable"])
        self.assertEqual(data["download_filename"], "demo-fixed.html")
        self.assertIn(data["meta_tag"], data["fixed_html"])
        self.assertEqual(data["fixed_html"].count('name="description"'), 1)
        self.assertIn("Welcome to ClickSEO", data["fixed_html"])
        self.assertEqual(audit_html(data["fixed_html"]), [])
        self.assertEqual(demo_path.read_text(encoding="utf-8"), original_text)

    def test_preview_fix_excludes_url_mode_and_reports_remaining_issues(self) -> None:
        html_no_h1 = "<!doctype html><html><head><title>Only title</title></head><body><p>Body</p></body></html>"

        # URL mode stays preview-only even when the HTML is fixable.
        url_payload = json.dumps(
            {
                "source": "url",
                "filename": "https://example.com/",
                "html": html_no_h1,
                "description": "Summary",
            }
        ).encode("utf-8")
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=url_payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        url_data = json.loads(body.decode("utf-8"))
        self.assertFalse(url_data["downloadable"])
        self.assertNotIn("fixed_html", url_data)
        self.assertIn("preview-only", url_data["download_reason"].lower())

        # File mode returns exact fixed HTML and still reports missing H1.
        file_payload = json.dumps(
            {
                "source": "file",
                "filename": "landing.html",
                "html": html_no_h1,
                "description": "Summary",
            }
        ).encode("utf-8")
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=file_payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        file_data = json.loads(body.decode("utf-8"))
        self.assertTrue(file_data["downloadable"])
        self.assertEqual(file_data["download_filename"], "landing-fixed.html")
        self.assertEqual(audit_html(file_data["fixed_html"]), ["missing_h1"])
        self.assertEqual(file_data["report"]["passed"], 3)
        self.assertEqual(file_data["report"]["missing"], 1)
        self.assertEqual(file_data["report"]["review"], 1)

    def test_preview_fix_blocks_download_when_unsafe_or_invalid_source(self) -> None:
        unsafe_html = (
            '<!doctype html><html><head><title>T</title><meta name="description" content="Existing">'
            "</head><body><h1>H</h1></body></html>"
        )
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=json.dumps({"filename": "dup.html", "html": unsafe_html, "description": "New"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertFalse(data["downloadable"])
        self.assertNotIn("fixed_html", data)
        self.assertIn("duplicate", data["download_reason"].lower())

        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=json.dumps({"source": "other", "html": unsafe_html, "description": "New"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("source", json.loads(body.decode("utf-8"))["error"].lower())

    def test_preview_fix_with_whitespace_description_stays_missing(self) -> None:
        html = "<!doctype html><html><head><title>T</title></head><body><h1>H</h1></body></html>"
        payload = json.dumps(
            {"filename": "sample.html", "html": html, "description": "   "}
        ).encode("utf-8")
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["report"]["passed"], 3)
        self.assertEqual(data["report"]["missing"], 1)
        self.assertEqual(data["report"]["review"], 1)

    def test_preview_fix_rejects_server_paths_and_bad_requests(self) -> None:
        bad_payloads = [
            (b"\xff\xfe", 400, "utf-8"),
            (b"{not-json", 400, "json"),
            (b'["list"]', 400, "object"),
            (json.dumps({"path": "examples/demo.html", "html": "", "description": "x"}).encode("utf-8"), 400, "file paths"),
            (json.dumps({"html": 123, "description": "x"}).encode("utf-8"), 400, "strings"),
        ]
        for body, expected_status, expected_text in bad_payloads:
            with self.subTest(body=body):
                status, _, resp = self._request(
                    "POST",
                    "/api/preview-fix",
                    body=body,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(status, expected_status)
                self.assertIn(expected_text, json.loads(resp.decode("utf-8"))["error"].lower())

    def test_rejects_unexpected_host_and_cross_origin_without_cors(self) -> None:
        status, headers, body = self._request(
            "GET",
            "/",
            headers={"Host": "evil.example:8765"},
        )
        self.assertEqual(status, 403)
        self.assertIn("host", json.loads(body.decode("utf-8"))["error"].lower())
        self.assertNotIn("access-control-allow-origin", headers)

        for extra_headers in (
            {"Origin": "https://evil.example"},
            {"Origin": "http://localhost:8765"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(headers=extra_headers):
                req_headers = {"Content-Type": "application/json", **extra_headers}
                status, headers, body = self._request(
                    "POST",
                    "/api/audit-url",
                    body=json.dumps({"url": "https://example.com/"}).encode("utf-8"),
                    headers=req_headers,
                )
                self.assertEqual(status, 403)
                self.assertIn("cross-origin", json.loads(body.decode("utf-8"))["error"].lower())
                self.assertNotIn("access-control-allow-origin", headers)

    def test_audit_url_endpoint_reuses_fetch_and_audit_html_without_forwarding_cookies(self) -> None:
        fetched_html = "<!doctype html><html><head><title>Example</title></head><body><h1>Hi</h1></body></html>"
        fake_result = FetchResult(final_url="https://example.com/final", html=fetched_html, redirects=1)

        with mock.patch("clickseo.dashboard.fetch_html", return_value=fake_result) as mock_fetch:
            status, headers, body = self._request(
                "POST",
                "/api/audit-url",
                body=json.dumps({"url": "https://example.com/start"}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{self.port}",
                    "Sec-Fetch-Site": "same-origin",
                    "Cookie": "session=secret-cookie",
                    "Authorization": "Bearer secret-token",
                },
            )

        mock_fetch.assert_called_once_with("https://example.com/start")
        self.assertEqual(status, 200)
        self.assertNotIn("access-control-allow-origin", headers)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["source"], "url")
        self.assertEqual(data["final_url"], "https://example.com/final")
        self.assertEqual(data["filename"], "https://example.com/final")
        self.assertEqual(data["redirects"], 1)
        self.assertEqual(data["passed"], 3)
        self.assertEqual(data["missing"], 1)
        self.assertEqual(data["review"], 1)
        self.assertEqual(data["html"], fetched_html)
        self.assertEqual(data["x_robots_tags"], [])

    def test_url_audit_and_preview_preserve_canonical_and_x_robots_headers(self) -> None:
        fetched_html = (
            '<!doctype html><html><head><title>Docs</title>'
            '<link rel="canonical" href="guide">'
            "</head><body><h1>Guide</h1></body></html>"
        )
        fake_result = FetchResult(
            final_url="https://example.com/docs/guide",
            html=fetched_html,
            redirects=1,
            x_robots_tags=("max-image-preview:large", "noindex"),
        )
        with mock.patch("clickseo.dashboard.fetch_html", return_value=fake_result) as mock_fetch:
            status, _, body = self._request(
                "POST",
                "/api/audit-url",
                body=json.dumps({"url": "https://example.com/start"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        mock_fetch.assert_called_once_with("https://example.com/start")
        self.assertEqual(status, 200)
        audit_data = json.loads(body.decode("utf-8"))
        self.assertEqual(audit_data["x_robots_tags"], ["max-image-preview:large", "noindex"])
        audit_by_code = {c["code"]: c for c in audit_data["checks"]}
        self.assertEqual(audit_by_code["canonical_url"]["status"], "PASS")
        self.assertEqual(audit_by_code["indexability"]["status"], "REVIEW")
        self.assertIn("x-robots-tag", (audit_by_code["indexability"]["detail"] or "").lower())

        # Preview re-audit with returned page_url and x_robots_tags keeps canonical & indexability identical.
        preview_payload = json.dumps(
            {
                "source": "url",
                "filename": audit_data["final_url"],
                "page_url": audit_data["final_url"],
                "x_robots_tags": audit_data["x_robots_tags"],
                "html": audit_data["html"],
                "description": "Added summary",
            }
        ).encode("utf-8")
        status, _, pbody = self._request(
            "POST",
            "/api/preview-fix",
            body=preview_payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        pdata = json.loads(pbody.decode("utf-8"))
        self.assertFalse(pdata["downloadable"])
        preview_by_code = {c["code"]: c for c in pdata["report"]["checks"]}
        self.assertEqual(preview_by_code["missing_description"]["status"], "PASS")
        self.assertEqual(preview_by_code["canonical_url"]["status"], "PASS")
        self.assertEqual(preview_by_code["indexability"]["status"], "REVIEW")
        self.assertEqual(
            preview_by_code["indexability"]["detail"],
            audit_by_code["indexability"]["detail"],
        )

        # Reject page_url / x_robots_tags for local file previews.
        status, _, err_body = self._request(
            "POST",
            "/api/preview-fix",
            body=json.dumps(
                {
                    "source": "file",
                    "html": fetched_html,
                    "description": "Summary",
                    "page_url": "https://example.com/",
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("local file", json.loads(err_body.decode("utf-8"))["error"].lower())

        # Reject malformed x_robots_tags for URL previews.
        status, _, err_body = self._request(
            "POST",
            "/api/preview-fix",
            body=json.dumps(
                {
                    "source": "url",
                    "html": fetched_html,
                    "description": "Summary",
                    "x_robots_tags": "noindex",
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("x_robots_tags", json.loads(err_body.decode("utf-8"))["error"].lower())

    def test_query_only_canonical_difference_and_indexability_preserved_in_preview(self) -> None:
        fetched_html = (
            '<!doctype html><html><head><title>Guide</title>'
            '<link rel="canonical" href="https://example.com/docs/guide?canon_token=canon_secret">'
            "</head><body><h1>Guide</h1></body></html>"
        )
        fake_result = FetchResult(
            final_url="https://example.com/docs/guide?page_token=page_secret",
            html=fetched_html,
            redirects=1,
            x_robots_tags=("googlebot: noindex",),
        )
        with mock.patch("clickseo.dashboard.fetch_html", return_value=fake_result):
            status, _, body = self._request(
                "POST",
                "/api/audit-url",
                body=json.dumps({"url": "https://example.com/start?ref=1"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 200)
        audit_data = json.loads(body.decode("utf-8"))
        audit_by_code = {c["code"]: c for c in audit_data["checks"]}
        self.assertEqual(audit_by_code["canonical_url"]["status"], "REVIEW")
        self.assertIn("query string differs", (audit_by_code["canonical_url"]["detail"] or "").lower())
        self.assertNotIn("page_secret", audit_by_code["canonical_url"]["detail"] or "")
        self.assertNotIn("canon_secret", audit_by_code["canonical_url"]["detail"] or "")
        self.assertEqual(audit_by_code["indexability"]["status"], "REVIEW")
        self.assertIn("googlebot-only noindex", (audit_by_code["indexability"]["detail"] or "").lower())

        # Preview re-audit with exact final_url + x_robots_tags preserves both REVIEW findings.
        status, _, pbody = self._request(
            "POST",
            "/api/preview-fix",
            body=json.dumps(
                {
                    "source": "url",
                    "filename": audit_data["final_url"],
                    "page_url": audit_data["final_url"],
                    "x_robots_tags": audit_data["x_robots_tags"],
                    "html": audit_data["html"],
                    "description": "Added summary",
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        pdata = json.loads(pbody.decode("utf-8"))
        preview_by_code = {c["code"]: c for c in pdata["report"]["checks"]}
        self.assertEqual(preview_by_code["missing_description"]["status"], "PASS")
        self.assertEqual(preview_by_code["canonical_url"]["status"], "REVIEW")
        self.assertIn("query string differs", (preview_by_code["canonical_url"]["detail"] or "").lower())
        self.assertNotIn("page_secret", preview_by_code["canonical_url"]["detail"] or "")
        self.assertNotIn("canon_secret", preview_by_code["canonical_url"]["detail"] or "")
        self.assertEqual(preview_by_code["indexability"]["status"], "REVIEW")
        self.assertEqual(
            preview_by_code["indexability"]["detail"],
            audit_by_code["indexability"]["detail"],
        )

    def test_audit_url_omits_html_when_description_present(self) -> None:
        fetched_html = (
            "<!doctype html><html><head><title>Example</title>"
            '<meta name="description" content="Desc"></head><body><h1>Hi</h1></body></html>'
        )
        fake_result = FetchResult(final_url="https://example.com/", html=fetched_html, redirects=0)

        with mock.patch("clickseo.dashboard.fetch_html", return_value=fake_result):
            status, _, body = self._request(
                "POST",
                "/api/audit-url",
                body=json.dumps({"url": "https://example.com/"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )

        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["passed"], 4)
        self.assertEqual(data["missing"], 0)
        self.assertEqual(data["review"], 1)
        self.assertNotIn("html", data)
        self.assertNotIn("x_robots_tags", data)

    def test_audit_url_validates_content_type_size_body_and_fetch_errors(self) -> None:
        status, _, body = self._request(
            "POST",
            "/api/audit-url",
            body=b"url=https://example.com/",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(status, 415)

        oversized = b"{" + b" " * MAX_URL_REQUEST_BYTES + b"}"
        status, _, body = self._request(
            "POST",
            "/api/audit-url",
            body=oversized,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 413)

        bad_bodies = [
            (b"\xff\xfe", "utf-8"),
            (b"{bad-json", "json"),
            (json.dumps({"url": "https://example.com/", "path": "/etc/passwd"}).encode("utf-8"), "only 'url'"),
            (json.dumps({"url": "https://example.com/", "cookies": "a=b"}).encode("utf-8"), "only 'url'"),
            (json.dumps({"other": "https://example.com/"}).encode("utf-8"), "only 'url'"),
            (json.dumps({"url": "   "}).encode("utf-8"), "url"),
        ]
        for payload, expected_text in bad_bodies:
            with self.subTest(payload=payload):
                status, _, resp = self._request(
                    "POST",
                    "/api/audit-url",
                    body=payload,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(status, 400)
                self.assertIn(expected_text, json.loads(resp.decode("utf-8"))["error"].lower())

        with mock.patch("clickseo.dashboard.fetch_html", side_effect=FetchError("Non-public destination is not allowed.")):
            status, _, resp = self._request(
                "POST",
                "/api/audit-url",
                body=json.dumps({"url": "http://127.0.0.1/"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 400)
        self.assertIn("non-public", json.loads(resp.decode("utf-8"))["error"].lower())

    def test_preview_fix_rejects_non_json_content_type(self) -> None:
        status, _, body = self._request(
            "POST",
            "/api/preview-fix",
            body=b"plain text",
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)
        self.assertIn("application/json", json.loads(body.decode("utf-8"))["error"].lower())

    def test_audit_site_endpoint_reuses_crawl_site_without_returning_raw_html(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=4,
            attempts=3,
            pages=(
                PageAuditResult("https://example.com/", "audited", issues=()),
                PageAuditResult("https://example.com/missing", "failed", error="Request failed with HTTP 404 Not Found."),
                PageAuditResult("https://example.com/about", "audited", issues=("missing_description",)),
            ),
            skipped=(
                SkippedLink("https://other.example/", "external_origin"),
                SkippedLink("https://example.com/file.pdf", "non_html_file"),
            ),
            queued_remaining=1,
            crawl_delay=1.5,
            robots_status=200,
        )

        with mock.patch("clickseo.dashboard.crawl_site", return_value=fake_result) as mock_crawl:
            status, headers, body = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/", "max_pages": 4}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://127.0.0.1:{self.port}",
                    "Sec-Fetch-Site": "same-origin",
                },
            )

        mock_crawl.assert_called_once_with("https://example.com/", max_pages=4)
        self.assertEqual(status, 200)
        self.assertNotIn("access-control-allow-origin", headers)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["source"], "site")
        self.assertEqual(data["audited"], 2)
        self.assertEqual(data["skipped"], 2)
        self.assertEqual(data["failed"], 1)
        self.assertEqual(data["attempts"], 3)
        self.assertEqual(data["max_pages"], 4)
        self.assertEqual(data["crawl_delay"], 1.5)
        self.assertTrue(data["coverage_partial"])
        self.assertIn("partial coverage", data["coverage_message"].lower())
        self.assertNotIn("html", data)
        for page in data["pages"]:
            self.assertNotIn("html", page)
        self.assertEqual(len(data["skipped_reasons"]), 2)
        self.assertEqual(data["pages"][1]["status"], "failed")
        self.assertIn("404", data["pages"][1]["error"])
        self.assertEqual(data["broken_links_count"], 0)
        self.assertEqual(data["broken_links"], [])
        self.assertFalse(data["link_tracking_truncated"])

    def test_audit_site_serializes_broken_internal_links_and_truncation(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=5,
            attempts=4,
            pages=(
                PageAuditResult("https://example.com/", "audited", issues=()),
                PageAuditResult("https://example.com/about", "audited", issues=()),
                PageAuditResult("https://example.com/missing", "failed", error="Request failed with HTTP 404 Not Found."),
                PageAuditResult("https://example.com/timeout", "failed", error="Request timed out."),
            ),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
            broken_links=(
                BrokenInternalLink(
                    url="https://example.com/missing?a=1",
                    status_code=404,
                    final_url="https://example.com/gone?b=2",
                    source_pages=("https://example.com/", "https://example.com/about"),
                    source_count=3,
                    sources_truncated=True,
                ),
            ),
            link_tracking_truncated=True,
        )
        with mock.patch("clickseo.dashboard.crawl_site", return_value=fake_result):
            status, _, body = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/", "max_pages": 5}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data["broken_links_count"], 1)
        self.assertTrue(data["link_tracking_truncated"])
        self.assertEqual(len(data["broken_links"]), 1)
        item = data["broken_links"][0]
        self.assertEqual(item["url"], "https://example.com/missing?a=1")
        self.assertEqual(item["status_code"], 404)
        self.assertEqual(item["final_url"], "https://example.com/gone?b=2")
        self.assertEqual(item["source_count"], 3)
        self.assertTrue(item["sources_truncated"])
        self.assertEqual(data["failed"], 2)
        self.assertNotIn("html", data)

    def test_audit_site_defaults_max_pages_and_validates_inputs(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=10,
            attempts=1,
            pages=(PageAuditResult("https://example.com/", "audited", issues=()),),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
        )
        with mock.patch("clickseo.dashboard.crawl_site", return_value=fake_result) as mock_crawl:
            status, _, _ = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 200)
        mock_crawl.assert_called_once_with("https://example.com/", max_pages=10)

        # Cross-origin & bad content-type rejected.
        status, _, _ = self._request(
            "POST",
            "/api/audit-site",
            body=json.dumps({"url": "https://example.com/"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)

        status, _, _ = self._request(
            "POST",
            "/api/audit-site",
            body=b"url=https://example.com/",
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)

        # Oversized body rejected.
        status, _, _ = self._request(
            "POST",
            "/api/audit-site",
            body=b"{" + b" " * MAX_URL_REQUEST_BYTES + b"}",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 413)

        bad_bodies = [
            (b"\xff\xfe", "utf-8"),
            (b"{bad", "json"),
            (json.dumps({"max_pages": 5}).encode("utf-8"), "url"),
            (json.dumps({"url": "   "}).encode("utf-8"), "url"),
            (json.dumps({"url": "https://example.com/", "extra": 1}).encode("utf-8"), "optional 'max_pages'"),
            (json.dumps({"url": "https://example.com/", "max_pages": 0}).encode("utf-8"), "1 and 10"),
            (json.dumps({"url": "https://example.com/", "max_pages": 11}).encode("utf-8"), "1 and 10"),
            (json.dumps({"url": "https://example.com/", "max_pages": True}).encode("utf-8"), "integer"),
            (json.dumps({"url": "https://example.com/", "max_pages": "4"}).encode("utf-8"), "integer"),
        ]
        for body, expected in bad_bodies:
            with self.subTest(body=body):
                status, _, resp = self._request(
                    "POST",
                    "/api/audit-site",
                    body=body,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(status, 400)
                self.assertIn(expected, json.loads(resp.decode("utf-8"))["error"].lower())

        with mock.patch("clickseo.dashboard.crawl_site", side_effect=FetchError("Could not safely check robots.txt.")):
            status, _, resp = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/", "max_pages": 3}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status, 400)
        self.assertIn("robots.txt", json.loads(resp.decode("utf-8"))["error"].lower())

    def test_audit_site_allows_only_one_active_crawl_per_server(self) -> None:
        started = threading.Event()
        release = threading.Event()
        first_result: list[tuple[int, bytes]] = []
        fake_site = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=2,
            attempts=1,
            pages=(PageAuditResult("https://example.com/", "audited", issues=()),),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
        )

        def blocking_crawl(_url: str, *, max_pages: int = 10) -> SiteAuditResult:
            del max_pages
            started.set()
            release.wait(timeout=5)
            return fake_site

        def run_first() -> None:
            status, _, body = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/", "max_pages": 2}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            first_result.append((status, body))

        with mock.patch("clickseo.dashboard.crawl_site", side_effect=blocking_crawl):
            worker = threading.Thread(target=run_first)
            worker.start()
            self.assertTrue(started.wait(timeout=5), "First crawl did not start in time.")

            try:
                status2, _, body2 = self._request(
                    "POST",
                    "/api/audit-site",
                    body=json.dumps({"url": "https://example.com/", "max_pages": 2}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(status2, 409)
                self.assertIn("already running", json.loads(body2.decode("utf-8"))["error"].lower())
            finally:
                release.set()
                worker.join(timeout=5)

        self.assertEqual(first_result[0][0], 200)

        # Lock is released after completion, so a subsequent crawl succeeds.
        with mock.patch("clickseo.dashboard.crawl_site", return_value=fake_site):
            status3, _, _ = self._request(
                "POST",
                "/api/audit-site",
                body=json.dumps({"url": "https://example.com/", "max_pages": 2}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(status3, 200)


if __name__ == "__main__":
    unittest.main()
