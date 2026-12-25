import argparse
import sys
from pathlib import Path

from clickseo.audit import audit_html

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m clickseo",
        description="Audit a local UTF-8 HTML file for basic SEO elements.",
    )
    parser.add_argument("path", help="Path to a local UTF-8 HTML file")
    args = parser.parse_args(argv)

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

    issues = set(audit_html(html))
    print(f"ClickSEO Audit: {args.path}")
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
