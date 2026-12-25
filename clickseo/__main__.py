import argparse
import sys
from pathlib import Path

from clickseo.audit import audit_html
from clickseo.fetch import FetchError, fetch_html

CHECKS = (
    (
        "missing_title",
        "Title",
        "Add a non-empty <title>...</title> inside <head>.",
    ),
    (
        "missing_description",
        "Meta description",
        'Add a non-empty <meta name="description" content="..."> inside <head>.',
    ),
    (
        "missing_h1",
        "H1",
        "Add a non-empty <h1>...</h1> inside <body>.",
    ),
)


def _read_html(path_arg: str) -> str:
    path = Path(path_arg)
    return path.read_text(encoding="utf-8")


def _print_report(target: str, html: str) -> None:
    issues = set(audit_html(html))
    print(f"ClickSEO Audit: {target}")
    passed = 0
    missing = 0
    for code, label, fix in CHECKS:
        if code in issues:
            print(f"[MISSING] {label}")
            print(f"  Fix: {fix}")
            missing += 1
        else:
            print(f"[PASS] {label}")
            passed += 1
    print(f"Summary: {passed} passed, {missing} missing")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m clickseo",
        description="Audit a local UTF-8 HTML file or a single public HTTP(S) page for basic SEO elements.",
    )
    parser.add_argument("path", nargs="?", help="Path to a local UTF-8 HTML file")
    parser.add_argument(
        "--url",
        help="Public HTTP(S) URL to fetch and audit (single page only)",
    )
    args = parser.parse_args(argv)

    if args.url is not None and args.path is not None:
        parser.error("Provide either a local file path or --url, not both.")
    if args.url is None and args.path is None:
        parser.error("Provide a local file path or --url.")

    if args.url is not None:
        try:
            result = fetch_html(args.url)
        except FetchError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        _print_report(result.final_url, result.html)
        return 0

    try:
        html = _read_html(args.path)
    except FileNotFoundError:
        print(f"Error: file not found: {args.path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: {args.path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: cannot read file (permission denied): {args.path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not valid UTF-8: {args.path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file: {args.path} ({exc})", file=sys.stderr)
        return 1

    _print_report(args.path, html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
