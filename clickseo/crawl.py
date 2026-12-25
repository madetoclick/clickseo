from __future__ import annotations

import math
import posixpath
import time
from collections import deque
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import urljoin, urlsplit

from clickseo.audit import CheckResult, audit_page
from clickseo.fetch import (
    BOT_NAME,
    FetchError,
    FetchResult,
    RobotsResult,
    ValidatedURL,
    canonicalize_url,
    fetch_html,
    fetch_robots_txt,
    parse_robots_delays,
    url_origin,
    validate_url,
)

DEFAULT_MAX_PAGES = 10
MIN_PAGES = 1
MAX_PAGES_LIMIT = 10
MAX_PENDING_QUEUE = 100
MAX_CRAWL_DELAY_SECONDS = 10.0

NON_HTML_EXTENSIONS = frozenset(
    {
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".rar",
        ".7z",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".bmp",
        ".tiff",
        ".avif",
        ".mp3",
        ".wav",
        ".ogg",
        ".flac",
        ".mp4",
        ".webm",
        ".avi",
        ".mov",
        ".wmv",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".css",
        ".js",
        ".mjs",
        ".cjs",
        ".json",
        ".xml",
        ".rss",
        ".atom",
        ".csv",
        ".txt",
        ".md",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".dmg",
        ".exe",
        ".pkg",
        ".apk",
    }
)


class _AnchorLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value is not None:
                self.hrefs.append(value)
                break


@dataclass(frozen=True)
class PageAuditResult:
    url: str
    status: str  # "audited" or "failed"
    issues: tuple[str, ...] = ()
    error: str | None = None
    checks: tuple[CheckResult, ...] = ()
    x_robots_tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SkippedLink:
    url: str
    reason: str


@dataclass(frozen=True)
class SiteAuditResult:
    start_url: str
    max_pages: int
    attempts: int
    pages: tuple[PageAuditResult, ...]
    skipped: tuple[SkippedLink, ...]
    queued_remaining: int
    crawl_delay: float
    robots_status: int

    @property
    def audited_count(self) -> int:
        return sum(1 for page in self.pages if page.status == "audited")

    @property
    def failed_count(self) -> int:
        return sum(1 for page in self.pages if page.status == "failed")

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)


def extract_anchor_links(html: str, base_url: str) -> list[str]:
    """Extract and resolve HTTP(S)/candidate anchor hrefs relative to base_url."""
    parser = _AnchorLinkParser()
    parser.feed(html)
    parser.close()

    resolved: list[str] = []
    for raw_href in parser.hrefs:
        href = raw_href.strip()
        if not href or href.startswith("#"):
            continue
        resolved.append(urljoin(base_url, href))
    return resolved


def _is_non_html_path(url: str) -> bool:
    path = urlsplit(url).path.lower()
    _, ext = posixpath.splitext(path)
    return ext in NON_HTML_EXTENSIONS


def _validate_delay_value(label: str, raw_delay: float | None) -> float:
    if raw_delay is None:
        return 0.0
    if not math.isfinite(raw_delay) or raw_delay < 0:
        raise FetchError(f"Could not safely check robots.txt: invalid {label} value.")
    if raw_delay > MAX_CRAWL_DELAY_SECONDS:
        raise FetchError(
            f"Site requests a {label} of {raw_delay:g}s, exceeding the "
            f"{MAX_CRAWL_DELAY_SECONDS:g}s safety limit."
        )
    return raw_delay


def _effective_crawl_delay(robots: RobotsResult) -> float:
    """Return the strictest delay required by Crawl-delay and Request-rate."""
    crawl_delay = _validate_delay_value("Crawl-delay", robots.crawl_delay)
    rate_delay = _validate_delay_value("Request-rate interval", robots.request_rate_delay)

    if robots.parser is not None:
        parsed_crawl, parsed_rate = parse_robots_delays(robots.parser, BOT_NAME)
        crawl_delay = max(crawl_delay, _validate_delay_value("Crawl-delay", parsed_crawl))
        rate_delay = max(rate_delay, _validate_delay_value("Request-rate interval", parsed_rate))

    return max(crawl_delay, rate_delay)


def _can_fetch(robots: RobotsResult, url: str) -> bool:
    if robots.parser is None:
        return True
    return robots.parser.can_fetch(BOT_NAME, url)


def crawl_site(
    start_url: str,
    *,
    max_pages: int = DEFAULT_MAX_PAGES,
    max_queue: int = MAX_PENDING_QUEUE,
    robots_fetcher: Callable[[str], RobotsResult] = fetch_robots_txt,
    page_fetcher: Callable[..., FetchResult] = fetch_html,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
) -> SiteAuditResult:
    """Breadth-first, single-origin, read-only HTML audit capped at 1–10 pages."""
    if not isinstance(max_pages, int) or isinstance(max_pages, bool):
        raise FetchError("max_pages must be an integer between 1 and 10.")
    if max_pages < MIN_PAGES or max_pages > MAX_PAGES_LIMIT:
        raise FetchError(f"max_pages must be between {MIN_PAGES} and {MAX_PAGES_LIMIT}.")

    start_target = validate_url(start_url)
    origin = url_origin(start_target)
    canonical_start = canonicalize_url(start_target.url)

    robots = robots_fetcher(canonical_start)
    crawl_delay = _effective_crawl_delay(robots)
    last_request_at: float | None = clock_fn()

    def wait_for_request_slot() -> None:
        nonlocal last_request_at
        if crawl_delay > 0 and last_request_at is not None:
            elapsed = clock_fn() - last_request_at
            remaining = crawl_delay - elapsed
            if remaining > 0:
                sleep_fn(remaining)
        last_request_at = clock_fn()

    if not _can_fetch(robots, canonical_start):
        raise FetchError(f"Start URL is disallowed by robots.txt: {canonical_start}")

    queue: deque[str] = deque([canonical_start])
    queued_set: set[str] = {canonical_start}
    visited: set[str] = set()
    audited_final_urls: set[str] = set()
    skipped_seen: set[tuple[str, str]] = set()
    skipped: list[SkippedLink] = []
    pages: list[PageAuditResult] = []
    attempts = 0

    def record_skip(url: str, reason: str) -> None:
        key = (url, reason)
        if key not in skipped_seen:
            skipped_seen.add(key)
            skipped.append(SkippedLink(url=url, reason=reason))

    def validate_redirect(next_target: ValidatedURL) -> None:
        if url_origin(next_target) != origin:
            raise FetchError(f"Redirect leaves the allowed origin: {next_target.url}")
        next_canonical = canonicalize_url(next_target.url)
        if not _can_fetch(robots, next_canonical):
            raise FetchError(f"Redirect target is disallowed by robots.txt: {next_canonical}")
        wait_for_request_slot()

    while queue and attempts < max_pages:
        candidate_url = queue.popleft()
        queued_set.discard(candidate_url)

        if candidate_url in visited:
            continue

        if not _can_fetch(robots, candidate_url):
            record_skip(candidate_url, "robots_txt")
            continue

        wait_for_request_slot()

        attempts += 1
        visited.add(candidate_url)

        try:
            result = page_fetcher(candidate_url, redirect_validator=validate_redirect)
        except FetchError as exc:
            pages.append(PageAuditResult(url=candidate_url, status="failed", error=str(exc)))
            continue

        final_url = canonicalize_url(result.final_url)
        visited.add(final_url)
        if final_url in audited_final_urls:
            record_skip(candidate_url, "duplicate_redirect")
            continue
        audited_final_urls.add(final_url)

        checks = tuple(
            audit_page(
                result.html,
                page_url=final_url,
                x_robots_tags=result.x_robots_tags,
            )
        )
        issues = tuple(item.code for item in checks if item.status == "MISSING")
        pages.append(
            PageAuditResult(
                url=final_url,
                status="audited",
                issues=issues,
                checks=checks,
                x_robots_tags=result.x_robots_tags,
            )
        )

        for link in extract_anchor_links(result.html, final_url):
            try:
                link_target = validate_url(link)
            except FetchError:
                record_skip(link, "non_http_or_invalid")
                continue

            if url_origin(link_target) != origin:
                record_skip(link_target.url, "external_origin")
                continue

            normalized_link = canonicalize_url(link_target.url)
            if _is_non_html_path(normalized_link):
                record_skip(normalized_link, "non_html_file")
                continue

            if normalized_link in visited or normalized_link in queued_set:
                continue

            if not _can_fetch(robots, normalized_link):
                record_skip(normalized_link, "robots_txt")
                continue

            if len(queue) >= max_queue:
                record_skip(normalized_link, "queue_limit")
                continue

            queue.append(normalized_link)
            queued_set.add(normalized_link)

    return SiteAuditResult(
        start_url=canonical_start,
        max_pages=max_pages,
        attempts=attempts,
        pages=tuple(pages),
        skipped=tuple(skipped),
        queued_remaining=len(queue),
        crawl_delay=crawl_delay,
        robots_status=robots.status,
    )
