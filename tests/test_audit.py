import unittest

from clickseo.audit import audit_html, audit_page


class TestAuditHtml(unittest.TestCase):
    def test_reports_missing_title_when_description_present_but_title_absent(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        findings = audit_html(html)
        self.assertIn("missing_title", findings)

    def test_returns_empty_list_when_head_has_valid_title(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), [])

    def test_reports_missing_title_when_title_is_whitespace_only(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>   </title>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_title"])

    def test_reports_missing_description_when_absent(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head><title>ClickSEO</title></head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_description"])

    def test_reports_missing_description_when_content_attribute_is_missing(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_description"])

    def test_reports_missing_description_when_content_is_empty_or_whitespace(self) -> None:
        for content in ("", "   "):
            with self.subTest(content=content):
                html = f"""<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="{content}">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
                self.assertEqual(audit_html(html), ["missing_description"])

    def test_reports_missing_description_when_only_og_description_present(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta property="og:description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_description"])

    def test_accepts_mixed_case_description_name_with_reversed_attributes(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta content="Local-first SEO toolkit." name="DeScRiPtIoN">
</head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), [])

    def test_reports_missing_title_and_description_when_head_is_empty(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head></head>
<body>
  <h1>Welcome to ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_title", "missing_description"])

    def test_reports_missing_h1_when_absent_in_body(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <p>No main heading here.</p>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_h1"])

    def test_reports_missing_h1_when_h1_is_empty_or_whitespace(self) -> None:
        for heading in ("", "   "):
            with self.subTest(heading=heading):
                html = f"""<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1>{heading}</h1>
</body>
</html>
"""
                self.assertEqual(audit_html(html), ["missing_h1"])

    def test_ignores_h1_outside_body(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
  <h1>Misplaced heading</h1>
</head>
<body>
  <p>Body without H1.</p>
</body>
</html>
"""
        self.assertEqual(audit_html(html), ["missing_h1"])

    def test_accepts_h1_with_nested_inline_text(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
</head>
<body>
  <h1><span>Welcome to</span> ClickSEO</h1>
</body>
</html>
"""
        self.assertEqual(audit_html(html), [])

    def test_reports_all_three_issues_in_order_when_missing(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head></head>
<body></body>
</html>
"""
        self.assertEqual(
            audit_html(html),
            ["missing_title", "missing_description", "missing_h1"],
        )


def _by_code(checks):
    return {item.code: item for item in checks}


class TestCanonicalAndIndexability(unittest.TestCase):
    def test_audit_page_returns_all_five_checks_preserving_core_checks(self) -> None:
        html = """<!doctype html>
<html>
<head>
  <title>ClickSEO</title>
  <meta name="description" content="Local-first SEO toolkit.">
  <link rel="canonical" href="https://example.com/page">
</head>
<body><h1>Welcome</h1></body>
</html>
"""
        checks = _by_code(
            audit_page(html, page_url="https://example.com/page", x_robots_tags=())
        )
        self.assertEqual(
            list(checks.keys()),
            [
                "missing_title",
                "missing_description",
                "missing_h1",
                "canonical_url",
                "indexability",
            ],
        )
        self.assertEqual(checks["missing_title"].status, "PASS")
        self.assertEqual(checks["missing_description"].status, "PASS")
        self.assertEqual(checks["missing_h1"].status, "PASS")
        self.assertEqual(checks["canonical_url"].status, "PASS")
        self.assertIn("points to this page", (checks["canonical_url"].detail or "").lower())
        self.assertEqual(checks["indexability"].status, "PASS")
        self.assertIn("no noindex detected", (checks["indexability"].detail or "").lower())
        self.assertNotIn("indexed", (checks["indexability"].detail or "").lower())

    def test_canonical_case_insensitive_rel_tokens_and_body_ignored(self) -> None:
        html_ok = """<!doctype html>
<html>
<head>
  <title>T</title><meta name="description" content="D">
  <link rel="ALTERNATE CaNoNiCaL" href="https://EXAMPLE.COM:443/page#section">
</head>
<body><h1>H</h1></body>
</html>
"""
        checks = _by_code(audit_page(html_ok, page_url="https://example.com/page", x_robots_tags=()))
        self.assertEqual(checks["canonical_url"].status, "PASS")
        self.assertNotIn("#section", checks["canonical_url"].detail or "")

        html_body = """<!doctype html>
<html>
<head><title>T</title><meta name="description" content="D"></head>
<body><link rel="canonical" href="https://example.com/page"><h1>H</h1></body>
</html>
"""
        body_checks = _by_code(audit_page(html_body, page_url="https://example.com/page", x_robots_tags=()))
        self.assertEqual(body_checks["canonical_url"].status, "REVIEW")
        self.assertIn("no canonical", (body_checks["canonical_url"].detail or "").lower())

    def test_canonical_missing_empty_malformed_and_duplicates(self) -> None:
        cases = [
            ("", "no canonical"),
            ('<link rel="canonical">', "missing or empty"),
            ('<link rel="canonical" href="   ">', "missing or empty"),
            ('<link rel="canonical" href="javascript:alert(1)">', "malformed"),
            ('<link rel="canonical" href="https://user:pass@example.com/page">', "credentials"),
            ('<link rel="canonical" href="https://example.com:99999/page">', "malformed"),
            (
                '<link rel="canonical" href="https://example.com/a"><link rel="canonical" href="https://example.com/b">',
                "multiple",
            ),
        ]
        for head_extra, expected in cases:
            with self.subTest(head_extra=head_extra):
                html = f"<html><head><title>T</title>{head_extra}</head><body><h1>H</h1></body></html>"
                checks = _by_code(audit_page(html, page_url="https://example.com/page", x_robots_tags=()))
                canonical = checks["canonical_url"]
                self.assertEqual(canonical.status, "REVIEW")
                self.assertEqual(canonical.category, "review")
                self.assertIsNone(canonical.fix)
                self.assertIn(expected, (canonical.detail or "").lower())
                self.assertNotIn("user:pass", canonical.detail or "")

    def test_canonical_relative_url_and_base_href(self) -> None:
        html_rel = """<html><head>
  <title>T</title><meta name="description" content="D">
  <link rel="canonical" href="post">
</head><body><h1>H</h1></body></html>"""
        self_checks = _by_code(
            audit_page(html_rel, page_url="https://example.com/blog/post", x_robots_tags=())
        )
        self.assertEqual(self_checks["canonical_url"].status, "PASS")
        self.assertIn("https://example.com/blog/post", self_checks["canonical_url"].detail or "")

        html_base = """<html><head>
  <title>T</title><meta name="description" content="D">
  <base href="https://example.com/docs/">
  <link rel="canonical" href="guide">
</head><body><h1>H</h1></body></html>"""
        base_self = _by_code(
            audit_page(html_base, page_url="https://example.com/docs/guide", x_robots_tags=())
        )
        self.assertEqual(base_self["canonical_url"].status, "PASS")
        self.assertIn("base", (base_self["canonical_url"].detail or "").lower())

        base_other = _by_code(
            audit_page(html_base, page_url="https://example.com/old/guide", x_robots_tags=())
        )
        self.assertEqual(base_other["canonical_url"].status, "REVIEW")
        self.assertIn("another page", (base_other["canonical_url"].detail or "").lower())
        self.assertIn("https://example.com/docs/guide", base_other["canonical_url"].detail or "")

        # Relative <base href> resolves against final page URL.
        html_rel_base = """<html><head>
  <title>T</title>
  <base href="/articles/">
  <link rel="canonical" href="item">
</head><body><h1>H</h1></body></html>"""
        rel_base_checks = _by_code(
            audit_page(html_rel_base, page_url="https://example.com/articles/item", x_robots_tags=())
        )
        self.assertEqual(rel_base_checks["canonical_url"].status, "PASS")

        # Invalid <base href> is ignored safely.
        html_bad_base = """<html><head>
  <title>T</title>
  <base href="javascript:alert(1)">
  <link rel="canonical" href="page">
</head><body><h1>H</h1></body></html>"""
        bad_base_checks = _by_code(
            audit_page(html_bad_base, page_url="https://example.com/dir/page", x_robots_tags=())
        )
        self.assertEqual(bad_base_checks["canonical_url"].status, "PASS")
        self.assertIn("ignored", (bad_base_checks["canonical_url"].detail or "").lower())

    def test_canonical_masks_query_and_fragment_and_notes_query_difference(self) -> None:
        html = """<html><head>
  <title>T</title><meta name="description" content="D">
  <link rel="canonical" href="https://example.com/item?secret=canon#top">
</head><body><h1>H</h1></body></html>"""
        checks = _by_code(
            audit_page(html, page_url="https://example.com/item?secret=page#bottom", x_robots_tags=())
        )
        detail = checks["canonical_url"].detail or ""
        self.assertEqual(checks["canonical_url"].status, "REVIEW")
        self.assertIn("query", detail.lower())
        self.assertNotIn("secret=", detail)
        self.assertNotIn("#top", detail)
        self.assertNotIn("#bottom", detail)

    def test_canonical_for_local_file_never_invents_origin(self) -> None:
        html_rel = '<html><head><title>T</title><link rel="canonical" href="/about"></head><body><h1>H</h1></body></html>'
        rel_checks = _by_code(audit_page(html_rel, page_url=None, x_robots_tags=None))
        self.assertEqual(rel_checks["canonical_url"].status, "REVIEW")
        self.assertIn("cannot be resolved", (rel_checks["canonical_url"].detail or "").lower())

        html_abs = '<html><head><title>T</title><link rel="canonical" href="https://example.com/about?x=1"></head><body><h1>H</h1></body></html>'
        abs_checks = _by_code(audit_page(html_abs, page_url=None, x_robots_tags=None))
        self.assertEqual(abs_checks["canonical_url"].status, "REVIEW")
        self.assertIn("https://example.com/about", abs_checks["canonical_url"].detail or "")
        self.assertNotIn("x=1", abs_checks["canonical_url"].detail or "")
        self.assertIn("local file", (abs_checks["canonical_url"].detail or "").lower())

        html_base = '<html><head><title>T</title><base href="https://example.com/docs/"><link rel="canonical" href="intro"></head><body><h1>H</h1></body></html>'
        base_checks = _by_code(audit_page(html_base, page_url=None, x_robots_tags=None))
        self.assertEqual(base_checks["canonical_url"].status, "REVIEW")
        self.assertIn("https://example.com/docs/intro", base_checks["canonical_url"].detail or "")

    def test_indexability_local_file_notes_headers_not_checked(self) -> None:
        html = '<html><head><title>T</title><meta name="description" content="D"></head><body><h1>H</h1></body></html>'
        checks = _by_code(audit_page(html, page_url=None, x_robots_tags=None))
        idx = checks["indexability"]
        self.assertEqual(idx.status, "PASS")
        self.assertIn("no noindex detected", (idx.detail or "").lower())
        self.assertIn("headers were not checked", (idx.detail or "").lower())
        self.assertNotIn("indexed", (idx.detail or "").lower())

    def test_indexability_meta_directives_case_multiple_none_and_conflicts(self) -> None:
        # Mixed case + noindex
        html_noindex = '<html><head><title>T</title><meta name="RoBoTs" content="NoInDeX, follow"></head><body><h1>H</h1></body></html>'
        idx = _by_code(audit_page(html_noindex, page_url="https://example.com/", x_robots_tags=()))["indexability"]
        self.assertEqual(idx.status, "REVIEW")
        self.assertIn("noindex", (idx.detail or "").lower())
        self.assertIn("meta robots", (idx.detail or "").lower())

        # none implies noindex, nofollow
        html_none = '<html><head><title>T</title><meta name="robots" content="none"></head><body><h1>H</h1></body></html>'
        idx_none = _by_code(audit_page(html_none, page_url="https://example.com/", x_robots_tags=()))["indexability"]
        self.assertEqual(idx_none.status, "REVIEW")
        self.assertIn("none", (idx_none.detail or "").lower())

        # Conflicting multiple tags in general scope
        html_conflict = (
            '<html><head><title>T</title>'
            '<meta name="robots" content="index, follow">'
            '<meta name="robots" content="noindex">'
            '</head><body><h1>H</h1></body></html>'
        )
        idx_conflict = _by_code(audit_page(html_conflict, page_url="https://example.com/", x_robots_tags=()))["indexability"]
        self.assertEqual(idx_conflict.status, "REVIEW")
        self.assertIn("conflict", (idx_conflict.detail or "").lower())
        self.assertIn("meta robots", (idx_conflict.detail or "").lower())

        # Googlebot-only stays distinct from general
        html_gbot = (
            '<html><head><title>T</title>'
            '<meta name="robots" content="index">'
            '<meta name="Googlebot" content="noindex">'
            '</head><body><h1>H</h1></body></html>'
        )
        idx_gbot = _by_code(audit_page(html_gbot, page_url="https://example.com/", x_robots_tags=()))["indexability"]
        self.assertEqual(idx_gbot.status, "REVIEW")
        self.assertIn("googlebot-only", (idx_gbot.detail or "").lower())
        self.assertIn("meta googlebot", (idx_gbot.detail or "").lower())

    def test_indexability_x_robots_tag_repeated_crawler_specific_and_parameters(self) -> None:
        html = '<html><head><title>T</title><meta name="description" content="D"></head><body><h1>H</h1></body></html>'

        # Header-only noindex
        idx_hdr = _by_code(
            audit_page(html, page_url="https://example.com/", x_robots_tags=("noindex, nofollow",))
        )["indexability"]
        self.assertEqual(idx_hdr.status, "REVIEW")
        self.assertIn("x-robots-tag", (idx_hdr.detail or "").lower())
        self.assertIn("noindex", (idx_hdr.detail or "").lower())

        # Colon-parameter directives must NOT be misparsed as crawler names.
        idx_param = _by_code(
            audit_page(
                html,
                page_url="https://example.com/",
                x_robots_tags=("max-image-preview:large, noindex",),
            )
        )["indexability"]
        self.assertEqual(idx_param.status, "REVIEW")
        self.assertIn("x-robots-tag", (idx_param.detail or "").lower())
        self.assertNotIn("max-image-preview-only", (idx_param.detail or "").lower())

        # Repeated headers with Googlebot-only restriction.
        idx_rep = _by_code(
            audit_page(
                html,
                page_url="https://example.com/",
                x_robots_tags=("max-snippet:-1", "googlebot: noindex"),
            )
        )["indexability"]
        self.assertEqual(idx_rep.status, "REVIEW")
        self.assertIn("googlebot-only", (idx_rep.detail or "").lower())
        self.assertIn("x-robots-tag (googlebot)", (idx_rep.detail or "").lower())

        # Other crawler-specific restriction stays distinct from general/Googlebot.
        idx_other = _by_code(
            audit_page(
                html,
                page_url="https://example.com/",
                x_robots_tags=("bingbot: noindex",),
            )
        )["indexability"]
        self.assertEqual(idx_other.status, "REVIEW")
        self.assertIn("bingbot", (idx_other.detail or "").lower())
        self.assertIn("no general or googlebot noindex detected", (idx_other.detail or "").lower())

        # Cross-source conflict: meta robots index vs X-Robots-Tag noindex
        html_index = '<html><head><title>T</title><meta name="robots" content="index"></head><body><h1>H</h1></body></html>'
        idx_cross = _by_code(
            audit_page(html_index, page_url="https://example.com/", x_robots_tags=("noindex",))
        )["indexability"]
        self.assertEqual(idx_cross.status, "REVIEW")
        self.assertIn("conflict", (idx_cross.detail or "").lower())
        self.assertIn("meta robots", (idx_cross.detail or "").lower())
        self.assertIn("x-robots-tag", (idx_cross.detail or "").lower())

        # Googlebot conflict between meta googlebot and X-Robots-Tag googlebot
        html_gb_idx = '<html><head><title>T</title><meta name="googlebot" content="index"></head><body><h1>H</h1></body></html>'
        idx_gb_cross = _by_code(
            audit_page(html_gb_idx, page_url="https://example.com/", x_robots_tags=("googlebot: none",))
        )["indexability"]
        self.assertEqual(idx_gb_cross.status, "REVIEW")
        self.assertIn("conflict", (idx_gb_cross.detail or "").lower())
        self.assertIn("googlebot", (idx_gb_cross.detail or "").lower())

        # Safe non-blocking X-Robots-Tag header
        idx_ok = _by_code(
            audit_page(
                html,
                page_url="https://example.com/",
                x_robots_tags=("max-image-preview:large", "follow"),
            )
        )["indexability"]
        self.assertEqual(idx_ok.status, "PASS")
        self.assertIn("no noindex detected", (idx_ok.detail or "").lower())
        self.assertNotIn("indexed", (idx_ok.detail or "").lower())


if __name__ == "__main__":
    unittest.main()
