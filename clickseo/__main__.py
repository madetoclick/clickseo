import argparse
import sys
from pathlib import Path

from clickseo.audit import CORE_CHECKS, CheckResult, audit_page
from clickseo.crawl import DEFAULT_MAX_PAGES, MAX_PAGES_LIMIT, MIN_PAGES, SiteAuditResult, crawl_site
from clickseo.fetch import FetchError, fetch_html

CHECKS = CORE_CHECKS

SKIP_REASON_LABELS = {
    "external_origin": "external origin",
    "non_http_or_invalid": "non-HTTP(S) or invalid link",
    "non_html_file": "non-HTML file",
    "robots_txt": "disallowed by robots.txt",
    "queue_limit": "queue limit reached",
    "duplicate_redirect": "duplicate redirect target",
}


def _read_html(path_arg: str) -> str:
    path = Path(path_arg)
    return path.read_text(encoding="utf-8")


def _print_report(
    target: str,
    html: str,
    *,
    page_url: str | None = None,
    x_robots_tags: tuple[str, ...] | None = None,
) -> None:
    checks = audit_page(html, page_url=page_url, x_robots_tags=x_robots_tags)
    print(f"ClickSEO Audit: {target}")
    passed = 0
    missing = 0
    review = 0
    for check in checks:
        print(f"[{check.status}] {check.label}")
        if check.status == "MISSING":
            if check.fix:
                print(f"  Fix: {check.fix}")
            missing += 1
        elif check.status == "REVIEW":
            if check.detail:
                print(f"  Detail: {check.detail}")
            review += 1
        else:
            if check.detail:
                print(f"  Detail: {check.detail}")
            passed += 1
    print(f"Summary: {passed} passed, {missing} missing, {review} to review")


def _fallback_page_checks(issues: tuple[str, ...]) -> tuple[CheckResult, ...]:
    issue_set = set(issues)
    return tuple(
        CheckResult(
            code=code,
            label=label,
            status="MISSING" if code in issue_set else "PASS",
            detail=None,
            fix=fix if code in issue_set else None,
            category="core",
        )
        for code, label, fix in CHECKS
    )


def _print_site_report(result: SiteAuditResult) -> None:
    print(
        f"ClickSEO Site Audit: {result.start_url} "
        f"(limited single-origin crawl, max {result.max_pages} pages)"
    )
    if result.crawl_delay > 0:
        print(f"Crawl delay respected: {result.crawl_delay:g}s")
    print(
        "Note: Checks server-returned HTML and X-Robots-Tag headers only; "
        "JavaScript is not executed. Canonical targets are not fetched and "
        "indexing is not inferred from robots.txt."
    )
    print()

    for page in result.pages:
        if page.status == "failed":
            print(f"[FAILED] {page.url}")
            print(f"  Error: {page.error}")
            continue
        checks = page.checks if page.checks else _fallback_page_checks(page.issues)
        statuses = " | ".join(f"{check.label}: {check.status}" for check in checks)
        print(f"[AUDITED] {page.url}")
        print(f"  {statuses}")
        for check in checks:
            if check.status == "REVIEW" and check.detail:
                print(f"  {check.label}: {check.detail}")

    print()
    print(
        f"Totals: {result.audited_count} audited, {result.skipped_count} skipped, "
        f"{result.failed_count} failed ({result.attempts}/{result.max_pages} page attempts)"
    )

    if result.skipped:
        counts: dict[str, int] = {}
        for item in result.skipped:
            counts[item.reason] = counts.get(item.reason, 0) + 1
        parts = [
            f"{count} {SKIP_REASON_LABELS.get(reason, reason)}"
            for reason, count in counts.items()
        ]
        print(f"Skipped breakdown: {', '.join(parts)}")

    if result.queued_remaining > 0:
        print(
            f"Coverage: Partial — stopped at the {result.max_pages}-page limit "
            f"with {result.queued_remaining} queued page(s) not visited."
        )
    elif result.failed_count > 0 or result.skipped_count > 0:
        print(
            f"Coverage: Partial — limited crawl (max {result.max_pages} pages); "
            f"not all linked pages were audited."
        )
    else:
        print(
            f"Coverage: Limited crawl checked {result.audited_count} discovered "
            f"same-origin HTML page(s) (max {result.max_pages}); this is not a complete website audit."
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m clickseo",
        description=(
            "Audit a local UTF-8 HTML file, a single public HTTP(S) page, "
            "or a limited same-origin set of pages for basic SEO elements."
        ),
    )
    parser.add_argument("path", nargs="?", help="Path to a local UTF-8 HTML file")
    parser.add_argument(
        "--url",
        help="Public HTTP(S) URL to fetch and audit (single page only)",
    )
    parser.add_argument(
        "--site",
        help="Public HTTP(S) start URL for a limited breadth-first same-origin audit",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help=(
            f"Maximum pages to attempt with --site, including the start page "
            f"({MIN_PAGES}-{MAX_PAGES_LIMIT}, default {DEFAULT_MAX_PAGES})"
        ),
    )
    args = parser.parse_args(argv)

    modes = sum(value is not None for value in (args.path, args.url, args.site))
    if modes > 1:
        parser.error("Provide only one of a local file path, --url, or --site.")
    if modes == 0:
        parser.error("Provide a local file path, --url, or --site.")

    if args.max_pages is not None and args.site is None:
        parser.error("--max-pages can only be used with --site.")

    if args.site is not None:
        max_pages = DEFAULT_MAX_PAGES if args.max_pages is None else args.max_pages
        if max_pages < MIN_PAGES or max_pages > MAX_PAGES_LIMIT:
            parser.error(f"--max-pages must be between {MIN_PAGES} and {MAX_PAGES_LIMIT}.")
        try:
            site_result = crawl_site(args.site, max_pages=max_pages)
        except FetchError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        _print_site_report(site_result)
        return 0 if site_result.audited_count > 0 else 1

    if args.url is not None:
        try:
            result = fetch_html(args.url)
        except FetchError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        _print_report(
            result.final_url,
            result.html,
            page_url=result.final_url,
            x_robots_tags=result.x_robots_tags,
        )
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
