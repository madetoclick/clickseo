import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from clickseo.__main__ import main


class TestCli(unittest.TestCase):
    def _run_main(self, args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = main(args)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_all_checks_pass(self) -> None:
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
        with tempfile.TemporaryDirectory() as tmpdir:
            page = Path(tmpdir) / "ok.html"
            page.write_text(html, encoding="utf-8")

            exit_code, stdout, stderr = self._run_main([str(page)])

        self.assertEqual(exit_code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("[PASS] Title", stdout)
        self.assertIn("[PASS] Meta description", stdout)
        self.assertIn("[PASS] H1", stdout)
        self.assertNotIn("MISSING", stdout)
        self.assertNotIn("Fix:", stdout)

    def test_reports_missing_items_with_fixes(self) -> None:
        html = """<!doctype html>
<html lang="en">
<head></head>
<body></body>
</html>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            page = Path(tmpdir) / "empty.html"
            page.write_text(html, encoding="utf-8")

            exit_code, stdout, stderr = self._run_main([str(page)])

        self.assertEqual(exit_code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("[MISSING] Title", stdout)
        self.assertIn("[MISSING] Meta description", stdout)
        self.assertIn("[MISSING] H1", stdout)
        self.assertEqual(stdout.count("Fix:"), 3)

    def test_missing_file_returns_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "does-not-exist.html"

            exit_code, stdout, stderr = self._run_main([str(missing)])

        self.assertEqual(exit_code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("file not found", stderr.lower())
        self.assertIn(str(missing), stderr)

    def test_directory_path_returns_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            exit_code, stdout, stderr = self._run_main([tmpdir])

        self.assertEqual(exit_code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("directory", stderr.lower())
        self.assertIn(tmpdir, stderr)

    def test_invalid_utf8_file_returns_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bad = Path(tmpdir) / "bad.html"
            bad.write_bytes(b"\xff\xfe\x00\x00")

            exit_code, stdout, stderr = self._run_main([str(bad)])

        self.assertEqual(exit_code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("utf-8", stderr.lower())
        self.assertIn(str(bad), stderr)

    def test_module_cli_runs_demo_html(self) -> None:
        demo_path = Path(__file__).resolve().parent.parent / "examples" / "demo.html"
        result = subprocess.run(
            [sys.executable, "-m", "clickseo", str(demo_path)],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertIn("[PASS] Title", result.stdout)
        self.assertIn("[MISSING] Meta description", result.stdout)
        self.assertIn("[PASS] H1", result.stdout)
        self.assertIn("Fix:", result.stdout)


if __name__ == "__main__":
    unittest.main()
