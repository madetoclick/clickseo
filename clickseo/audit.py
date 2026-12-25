from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

CORE_CHECKS: tuple[tuple[str, str, str], ...] = (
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

_ALLOWED_HTTP_SCHEMES = {"http", "https"}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_USERINFO_RE = re.compile(r"(://)[^/?#@\s]+@")
_CRAWLER_PREFIX_RE = re.compile(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$")
_COLON_PARAMETER_DIRECTIVES = frozenset(
    {
        "unavailable_after",
        "max-snippet",
        "max-image-preview",
        "max-video-preview",
    }
)
_BLOCKING_DIRECTIVES = frozenset({"noindex", "none"})
_ALLOWING_DIRECTIVES = frozenset({"index", "all"})


@dataclass(frozen=True)
class CheckResult:
    code: str
    label: str
    status: str  # "PASS", "MISSING", or "REVIEW"
    detail: str | None = None
    fix: str | None = None
    category: str = "core"  # "core" or "review"


def sanitize_display_url(raw_url: str) -> str:
    """Strip credentials, query strings, fragments, and control chars for display."""
    cleaned = _CONTROL_CHARS_RE.sub("", raw_url).strip()
    if not cleaned:
        return ""
    try:
        parts = urlsplit(cleaned)
    except ValueError:
        stripped = cleaned.split("#", 1)[0].split("?", 1)[0]
        return _USERINFO_RE.sub(r"\1", stripped)

    scheme = parts.scheme.lower()
    if scheme in _ALLOWED_HTTP_SCHEMES and parts.hostname:
        host = parts.hostname.lower().rstrip(".")
        host_display = f"[{host}]" if ":" in host else host
        try:
            parsed_port = parts.port
        except ValueError:
            parsed_port = None
        default_port = 443 if scheme == "https" else 80
        netloc = (
            host_display
            if parsed_port is None or parsed_port == default_port
            else f"{host_display}:{parsed_port}"
        )
        path = parts.path or "/"
        return urlunsplit((scheme, netloc, path, "", ""))

    stripped = cleaned.split("#", 1)[0].split("?", 1)[0]
    return _USERINFO_RE.sub(r"\1", stripped)


_ERROR_URL_RE = re.compile(r"https?://[^\s<>'\"]+", re.IGNORECASE)


def sanitize_display_error(raw_error: str) -> str:
    """Strip credentials, query strings, and fragments from URLs inside error text."""
    cleaned = _CONTROL_CHARS_RE.sub("", raw_error).strip()

    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        trimmed = token.rstrip(".,;:!?)")
        suffix = token[len(trimmed):]
        return f"{sanitize_display_url(trimmed)}{suffix}"

    return _ERROR_URL_RE.sub(_replace, cleaned)


def _normalize_http_url(raw_url: str) -> tuple[str | None, str | None]:
    """Validate and normalize an absolute HTTP(S) URL for comparison.

    Returns (normalized_url_with_query_no_fragment, error_code).
    error_code is one of: None, "credentials", "malformed".
    """
    if not raw_url or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw_url):
        return None, "malformed"

    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return None, "malformed"

    scheme = parts.scheme.lower()
    if scheme not in _ALLOWED_HTTP_SCHEMES:
        return None, "malformed"

    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None, "credentials"

    hostname = parts.hostname
    if not hostname:
        return None, "malformed"

    try:
        parsed_port = parts.port
    except ValueError:
        return None, "malformed"

    if parsed_port is not None and not (1 <= parsed_port <= 65535):
        return None, "malformed"

    host = hostname.lower().rstrip(".")
    host_display = f"[{host}]" if ":" in host else host
    default_port = 443 if scheme == "https" else 80
    netloc = (
        host_display
        if parsed_port is None or parsed_port == default_port
        else f"{host_display}:{parsed_port}"
    )
    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, "")), None


def _is_relative_reference(raw_href: str) -> bool:
    try:
        parts = urlsplit(raw_href)
    except ValueError:
        return False
    return not parts.scheme


class _HeadMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_head = False
        self._in_title = False
        self._in_body = False
        self._h1_depth = 0
        self._title_parts: list[str] = []
        self.has_description = False
        self.has_h1 = False
        self.base_hrefs: list[str] = []
        self.canonical_hrefs: list[str | None] = []
        self.robots_meta: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self._in_head = True
            return
        if tag == "body":
            self._in_body = True
            return
        if tag == "title" and self._in_head:
            self._in_title = True
            return
        if tag == "h1" and self._in_body:
            self._h1_depth += 1
            return

        if not self._in_head:
            return

        attr_map: dict[str, str | None] = {}
        for key, value in attrs:
            attr_map.setdefault(key.lower(), value)

        if tag == "meta":
            name = attr_map.get("name")
            content = attr_map.get("content")
            if name is None or content is None or not content.strip():
                return
            lower_name = name.strip().lower()
            if lower_name == "description":
                self.has_description = True
            elif lower_name in {"robots", "googlebot"}:
                self.robots_meta.append((lower_name, content))
        elif tag == "link":
            rel = attr_map.get("rel")
            if rel is not None and "canonical" in rel.lower().split():
                self.canonical_hrefs.append(attr_map.get("href"))
        elif tag == "base":
            href = attr_map.get("href")
            if href is not None and href.strip():
                self.base_hrefs.append(href.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            self._in_head = False
            self._in_title = False
        elif tag == "h1" and self._h1_depth > 0:
            self._h1_depth -= 1
        elif tag == "body":
            self._in_body = False
            self._h1_depth = 0

    def handle_data(self, data: str) -> None:
        if self._in_head and self._in_title:
            self._title_parts.append(data)
        if self._in_body and self._h1_depth > 0 and data.strip():
            self.has_h1 = True

    @property
    def has_title(self) -> bool:
        return bool("".join(self._title_parts).strip())


def _resolve_base_href(
    raw_bases: list[str],
    page_url: str | None,
) -> tuple[str | None, bool]:
    """Return (effective_valid_base_url, ignored_invalid_base)."""
    if not raw_bases:
        return page_url, False

    raw_base = raw_bases[0]
    candidate = urljoin(page_url, raw_base) if page_url is not None else raw_base
    normalized_base, error = _normalize_http_url(candidate)
    if error is not None or normalized_base is None:
        return page_url, True
    return normalized_base, False


def _evaluate_canonical(
    parser: _HeadMetadataParser,
    page_url: str | None,
) -> CheckResult:
    canonical_count = len(parser.canonical_hrefs)
    if canonical_count == 0:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                "No canonical link found in <head>. Consider adding one if duplicate URLs "
                "are possible; this is a review item, not proof of an SEO error."
            ),
            fix=None,
            category="review",
        )

    if canonical_count > 1:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                f"Multiple canonical links ({canonical_count}) found in <head>. "
                "Keep a single canonical URL so search engines receive a clear signal "
                "(targets were not fetched)."
            ),
            fix=None,
            category="review",
        )

    raw_href = parser.canonical_hrefs[0]
    if raw_href is None or not raw_href.strip():
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                "Canonical link in <head> has a missing or empty href attribute "
                "(review manually)."
            ),
            fix=None,
            category="review",
        )

    href = raw_href.strip()
    effective_base, ignored_bad_base = _resolve_base_href(parser.base_hrefs, page_url)
    base_note = " (invalid <base href> ignored)" if ignored_bad_base else ""

    if page_url is None:
        # Local file mode: never invent a website origin.
        if effective_base is None:
            if _is_relative_reference(href):
                return CheckResult(
                    code="canonical_url",
                    label="Canonical URL",
                    status="REVIEW",
                    detail=(
                        "Relative canonical URL cannot be resolved for a local file without "
                        f"a valid absolute <base href> URL{base_note}."
                    ),
                    fix=None,
                    category="review",
                )
            resolved = href
            used_base = False
        else:
            if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in href):
                return CheckResult(
                    code="canonical_url",
                    label="Canonical URL",
                    status="REVIEW",
                    detail="Canonical URL is malformed (contains whitespace or control characters).",
                    fix=None,
                    category="review",
                )
            resolved = urljoin(effective_base, href)
            used_base = _is_relative_reference(href)

        normalized, error = _normalize_http_url(resolved)
        if error == "credentials":
            return CheckResult(
                code="canonical_url",
                label="Canonical URL",
                status="REVIEW",
                detail=(
                    "Canonical URL contains credentials and should be reviewed "
                    "(credentials omitted; target was not fetched)."
                ),
                fix=None,
                category="review",
            )
        if error is not None or normalized is None:
            return CheckResult(
                code="canonical_url",
                label="Canonical URL",
                status="REVIEW",
                detail=(
                    f"Canonical URL is malformed or uses an unsupported scheme{base_note} "
                    "(target was not fetched)."
                ),
                fix=None,
                category="review",
            )

        shown = sanitize_display_url(normalized)
        via_base = (
            f" (resolved via <base href> {sanitize_display_url(effective_base)})"
            if used_base and effective_base is not None
            else ""
        )
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                f"Points to {shown}{via_base}. Cannot compare to a live page URL for a "
                f"local file{base_note} (target was not fetched)."
            ),
            fix=None,
            category="review",
        )

    # Fetched page mode (URL audit or crawl).
    normalized_page, page_err = _normalize_http_url(page_url)
    if page_err is not None or normalized_page is None or effective_base is None:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                "Canonical URL could not be compared against the page URL "
                "(target was not fetched)."
            ),
            fix=None,
            category="review",
        )

    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in href):
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail="Canonical URL is malformed (contains whitespace or control characters).",
            fix=None,
            category="review",
        )

    resolved_canonical = urljoin(effective_base, href)
    normalized_canonical, error = _normalize_http_url(resolved_canonical)
    if error == "credentials":
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                "Canonical URL contains credentials and should be reviewed "
                "(credentials omitted; target was not fetched)."
            ),
            fix=None,
            category="review",
        )
    if error is not None or normalized_canonical is None:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                f"Canonical URL is malformed or uses an unsupported scheme{base_note} "
                "(target was not fetched)."
            ),
            fix=None,
            category="review",
        )

    shown_canonical = sanitize_display_url(normalized_canonical)
    shown_page = sanitize_display_url(normalized_page)
    used_base = (
        not ignored_bad_base
        and bool(parser.base_hrefs)
        and effective_base != page_url
        and _is_relative_reference(href)
    )
    via_base = (
        f" (resolved via <base href> {sanitize_display_url(effective_base)})"
        if used_base
        else ""
    )

    if normalized_canonical == normalized_page:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="PASS",
            detail=(
                f"Points to this page: {shown_canonical}{via_base}{base_note}. "
                "Target was not fetched."
            ),
            fix=None,
            category="review",
        )

    if shown_canonical == shown_page:
        return CheckResult(
            code="canonical_url",
            label="Canonical URL",
            status="REVIEW",
            detail=(
                f"Points to another URL variant on {shown_canonical} (query string differs; "
                f"review item, not proof of an SEO error){via_base}{base_note}. Target was not fetched."
            ),
            fix=None,
            category="review",
        )

    return CheckResult(
        code="canonical_url",
        label="Canonical URL",
        status="REVIEW",
        detail=(
            f"Points to another page: {shown_canonical}{via_base}{base_note}. "
            "Review whether this page should canonicalize elsewhere (not proof of an SEO error; "
            "target was not fetched)."
        ),
        fix=None,
        category="review",
    )


def _extract_directive_tokens(directive_text: str) -> set[str]:
    tokens: set[str] = set()
    for part in directive_text.split(","):
        cleaned = part.strip().lower()
        if not cleaned:
            continue
        if ":" in cleaned:
            key = cleaned.split(":", 1)[0].strip()
            if key:
                tokens.add(key)
            continue
        for token in cleaned.split():
            if token:
                tokens.add(token)
    return tokens


def _parse_x_robots_header(value: str) -> tuple[str, set[str]]:
    """Return (scope, directive_tokens) where scope is 'all' or a bot name."""
    stripped = value.strip()
    if not stripped:
        return "all", set()

    match = _CRAWLER_PREFIX_RE.match(stripped)
    if match is not None:
        candidate_bot = match.group(1).lower()
        if candidate_bot not in _COLON_PARAMETER_DIRECTIVES:
            return candidate_bot, _extract_directive_tokens(match.group(2))

    return "all", _extract_directive_tokens(stripped)


def _append_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _evaluate_indexability(
    parser: _HeadMetadataParser,
    x_robots_tags: tuple[str, ...] | None,
) -> CheckResult:
    general_block: list[str] = []
    general_block_directives: list[str] = []
    general_allow: list[str] = []
    general_allow_directives: list[str] = []

    google_block: list[str] = []
    google_block_directives: list[str] = []
    google_allow: list[str] = []
    google_allow_directives: list[str] = []

    other_bot_blocks: dict[str, list[str]] = {}

    for meta_name, content in parser.robots_meta:
        tokens = _extract_directive_tokens(content)
        block_hits = sorted(tokens & _BLOCKING_DIRECTIVES)
        allow_hits = sorted(tokens & _ALLOWING_DIRECTIVES)
        source_label = f"meta {meta_name}"

        if meta_name == "robots":
            if block_hits:
                _append_unique(general_block, source_label)
                for tok in block_hits:
                    _append_unique(general_block_directives, tok)
            if allow_hits:
                _append_unique(general_allow, source_label)
                for tok in allow_hits:
                    _append_unique(general_allow_directives, tok)
        elif meta_name == "googlebot":
            if block_hits:
                _append_unique(google_block, source_label)
                for tok in block_hits:
                    _append_unique(google_block_directives, tok)
            if allow_hits:
                _append_unique(google_allow, source_label)
                for tok in allow_hits:
                    _append_unique(google_allow_directives, tok)

    if x_robots_tags is not None:
        for header_value in x_robots_tags:
            scope, tokens = _parse_x_robots_header(header_value)
            block_hits = sorted(tokens & _BLOCKING_DIRECTIVES)
            allow_hits = sorted(tokens & _ALLOWING_DIRECTIVES)
            if scope == "all":
                source_label = "X-Robots-Tag"
                if block_hits:
                    _append_unique(general_block, source_label)
                    for tok in block_hits:
                        _append_unique(general_block_directives, tok)
                if allow_hits:
                    _append_unique(general_allow, source_label)
                    for tok in allow_hits:
                        _append_unique(general_allow_directives, tok)
            elif scope == "googlebot":
                source_label = "X-Robots-Tag (googlebot)"
                if block_hits:
                    _append_unique(google_block, source_label)
                    for tok in block_hits:
                        _append_unique(google_block_directives, tok)
                if allow_hits:
                    _append_unique(google_allow, source_label)
                    for tok in allow_hits:
                        _append_unique(google_allow_directives, tok)
            elif block_hits:
                other_bot_blocks.setdefault(scope, [])
                for tok in block_hits:
                    _append_unique(other_bot_blocks[scope], tok)

    findings: list[str] = []

    if general_block:
        dir_text = "/".join(general_block_directives)
        none_note = " (none implies noindex, nofollow)" if "none" in general_block_directives else ""
        msg = f"Explicit {dir_text}{none_note} detected (source: {', '.join(general_block)})."
        if general_allow:
            allow_text = "/".join(general_allow_directives)
            msg += (
                f" Conflicting {allow_text} directive also present "
                f"(source: {', '.join(general_allow)})."
            )
        findings.append(msg)

    if google_block:
        dir_text = "/".join(google_block_directives)
        none_note = " (none implies noindex, nofollow)" if "none" in google_block_directives else ""
        if general_block:
            msg = (
                f"Googlebot-specific {dir_text}{none_note} also detected "
                f"(source: {', '.join(google_block)})."
            )
        else:
            msg = (
                f"Googlebot-only {dir_text}{none_note} detected "
                f"(source: {', '.join(google_block)})."
            )
        if google_allow:
            allow_text = "/".join(google_allow_directives)
            msg += (
                f" Conflicting Googlebot {allow_text} directive also present "
                f"(source: {', '.join(google_allow)})."
            )
        findings.append(msg)

    if other_bot_blocks:
        bot_parts = [
            f"{bot} ({'/'.join(dirs)})" for bot, dirs in sorted(other_bot_blocks.items())
        ]
        if not general_block and not google_block:
            findings.append(
                "No general or Googlebot noindex detected. "
                f"Crawler-specific restriction detected for: {', '.join(bot_parts)} "
                "(source: X-Robots-Tag)."
            )
        else:
            findings.append(
                f"Other crawler-specific restrictions: {', '.join(bot_parts)} "
                "(source: X-Robots-Tag)."
            )

    if findings:
        header_note = (
            " HTTP headers were not checked for local files."
            if x_robots_tags is None
            else ""
        )
        return CheckResult(
            code="indexability",
            label="Indexability signals",
            status="REVIEW",
            detail=" ".join(findings) + header_note,
            fix=None,
            category="review",
        )

    if x_robots_tags is None:
        detail = (
            "No noindex detected in HTML meta robots/googlebot tags "
            "(HTTP headers were not checked for local files)."
        )
    else:
        detail = (
            "No noindex detected (checked HTML meta robots/googlebot and "
            "X-Robots-Tag headers)."
        )

    return CheckResult(
        code="indexability",
        label="Indexability signals",
        status="PASS",
        detail=detail,
        fix=None,
        category="review",
    )


def audit_html(html: str) -> list[str]:
    parser = _HeadMetadataParser()
    parser.feed(html)
    parser.close()
    issues: list[str] = []
    if not parser.has_title:
        issues.append("missing_title")
    if not parser.has_description:
        issues.append("missing_description")
    if not parser.has_h1:
        issues.append("missing_h1")
    return issues


def audit_page(
    html: str,
    *,
    page_url: str | None = None,
    x_robots_tags: tuple[str, ...] | None = None,
) -> list[CheckResult]:
    """Run all five read-only checks on HTML plus optional URL/header context.

    For local files, leave `page_url=None` and `x_robots_tags=None` so ClickSEO
    never invents a website origin and clearly notes HTTP headers were not checked.
    """
    parser = _HeadMetadataParser()
    parser.feed(html)
    parser.close()

    present = {
        "missing_title": parser.has_title,
        "missing_description": parser.has_description,
        "missing_h1": parser.has_h1,
    }
    results: list[CheckResult] = []
    for code, label, fix in CORE_CHECKS:
        if present[code]:
            results.append(
                CheckResult(
                    code=code,
                    label=label,
                    status="PASS",
                    detail=None,
                    fix=None,
                    category="core",
                )
            )
        else:
            results.append(
                CheckResult(
                    code=code,
                    label=label,
                    status="MISSING",
                    detail=None,
                    fix=fix,
                    category="core",
                )
            )

    results.append(_evaluate_canonical(parser, page_url))
    results.append(_evaluate_indexability(parser, x_robots_tags))
    return results
