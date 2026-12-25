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
BROKEN_HTTP_STATUSES = frozenset({404, 410})
MAX_SOURCES_PER_TARGET = 50
MAX_TRACKED_LINK_TARGETS = 200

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
        self._in_head = False
        self.base_hrefs: list[str] = []
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self._in_head = True
            return
        if tag == "base" and self._in_head:
            for key, value in attrs:
                if key.lower() == "href" and value is not None and value.strip():
                    self.base_hrefs.append(value.strip())
                    break
            return
        if tag != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value is not None:
                self.hrefs.append(value)
                break

    def handle_endtag(self, tag: str) -> None:
        if tag == "head":
            self._in_head = False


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
class BrokenInternalLink:
    url: str
    status_code: int
    final_url: str | None = None
    source_pages: tuple[str, ...] = ()
    source_count: int = 0
    sources_truncated: bool = False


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
    broken_links: tuple[BrokenInternalLink, ...] = ()
    link_tracking_truncated: bool = False

    @property
    def audited_count(self) -> int:
        return sum(1 for page in self.pages if page.status == "audited")

    @property
    def failed_count(self) -> int:
        return sum(1 for page in self.pages if page.status == "failed")

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)

    @property
    def broken_link_count(self) -> int:
        return len(self.broken_links)


def extract_anchor_links(html: str, base_url: str) -> list[str]:
    """Extract and resolve anchor hrefs against base_url or a valid <base href>."""
    parser = _AnchorLinkParser()
    parser.feed(html)
    parser.close()

    effective_base = base_url
    if parser.base_hrefs:
        candidate = urljoin(base_url, parser.base_hrefs[0])
        try:
            validated_base = validate_url(candidate)
        except FetchError:
            effective_base = base_url
        else:
            effective_base = validated_base.url

    resolved: list[str] = []
    for raw_href in parser.hrefs:
        href = raw_href.strip()
        if not href or href.startswith("#"):
            continue
        resolved.append(urljoin(effective_base, href))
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
    max_sources_per_target: int = MAX_SOURCES_PER_TARGET,
    max_tracked_targets: int = MAX_TRACKED_LINK_TARGETS,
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
    link_sources: dict[str, list[str]] = {}
    link_source_seen: dict[str, set[str]] = {}
    link_source_counts: dict[str, int] = {}
    broken_targets: dict[str, tuple[int, str | None]] = {}
    link_tracking_truncated = False
    attempts = 0

    def record_link_source(target_url: str, source_url: str) -> None:
        nonlocal link_tracking_truncated
        if target_url not in link_sources:
            if len(link_sources) >= max_tracked_targets:
                link_tracking_truncated = True
                return
            link_sources[target_url] = []
            link_source_seen[target_url] = set()
            link_source_counts[target_url] = 0

        seen = link_source_seen[target_url]
        if source_url in seen:
            return
        seen.add(source_url)
        link_source_counts[target_url] += 1
        stored = link_sources[target_url]
        if len(stored) < max_sources_per_target:
            stored.append(source_url)
        else:
            link_tracking_truncated = True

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
            if exc.http_status in BROKEN_HTTP_STATUSES:
                fail_final_url: str | None = None
                if exc.final_url:
                    try:
                        normalized_fail = canonicalize_url(exc.final_url)
                    except FetchError:
                        normalized_fail = exc.final_url
                    if normalized_fail != candidate_url:
                        fail_final_url = normalized_fail
                broken_targets[candidate_url] = (exc.http_status, fail_final_url)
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
                record_link_source(normalized_link, final_url)
                continue

            if not _can_fetch(robots, normalized_link):
                record_skip(normalized_link, "robots_txt")
                continue

            if len(queue) >= max_queue:
                record_skip(normalized_link, "queue_limit")
                continue

            record_link_source(normalized_link, final_url)
            queue.append(normalized_link)
            queued_set.add(normalized_link)

    broken_links: list[BrokenInternalLink] = []
    for target_url, (status_code, fail_final_url) in broken_targets.items():
        source_count = link_source_counts.get(target_url, 0)
        if source_count == 0:
            # A failed start URL with no linking audited page is not a broken internal link.
            continue
        stored_sources = tuple(link_sources.get(target_url, ()))
        broken_links.append(
            BrokenInternalLink(
                url=target_url,
                status_code=status_code,
                final_url=fail_final_url,
                source_pages=stored_sources,
                source_count=source_count,
                sources_truncated=source_count > len(stored_sources),
            )
        )

    return SiteAuditResult(
        start_url=canonical_start,
        max_pages=max_pages,
        attempts=attempts,
        pages=tuple(pages),
        skipped=tuple(skipped),
        queued_remaining=len(queue),
        crawl_delay=crawl_delay,
        robots_status=robots.status,
        broken_links=tuple(broken_links),
        link_tracking_truncated=link_tracking_truncated,
    )
