import unittest

from clickseo.audit import audit_html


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


if __name__ == "__main__":
    unittest.main()
