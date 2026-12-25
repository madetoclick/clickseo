from __future__ import annotations

import contextlib
import io
import socket
import unittest
from unittest import mock
from urllib.robotparser import RobotFileParser

from clickseo.__main__ import main
from clickseo.crawl import (
    DEFAULT_MAX_PAGES,
    BrokenInternalLink,
    PageAuditResult,
    SiteAuditResult,
    SkippedLink,
    crawl_site,
    extract_anchor_links,
)
from clickseo.fetch import (
    FetchError,
    FetchResult,
    RobotsResult,
    fetch_html,
    fetch_robots_txt,
    url_origin,
    validate_robots_pacing_directives,
    validate_url,
)

PUBLIC_IPV4 = "93.184.216.34"


class _FakeResponse:
    def __init__(
        self,
        status: int = 200,
        reason: str = "OK",
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> None:
        self.status = status
        self.reason = reason
        self._headers = {k.lower(): v for k, v in (headers or {}).items()}
        self._body = body
        self._sent = False

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self._headers.get(name.lower(), default)

    def read(self, _size: int = -1) -> bytes:
        if self._sent:
            return b""
        self._sent = True
        return self._body


class _FakeSocket:
    def __init__(self, peer_ip: str = PUBLIC_IPV4) -> None:
        self.peer_ip = peer_ip
        self.closed = False

    def settimeout(self, _timeout: float) -> None:
        pass

    def connect(self, _sockaddr: tuple[object, ...]) -> None:
        pass

    def getpeername(self) -> tuple[object, ...]:
        return (self.peer_ip, 443)

    def close(self) -> None:
        self.closed = True


class _FakeConn:
    def __init__(self, response: _FakeResponse) -> None:
        self.response = response
        self.sock = _FakeSocket()
        self.closed = False

    def request(self, _method: str, _target: str, headers: dict[str, str]) -> None:
        del headers

    def getresponse(self) -> _FakeResponse:
        return self.response

    def close(self) -> None:
        self.closed = True


def _addrinfo(ip: str, port: int = 443) -> tuple[int, int, int, str, tuple[object, ...]]:
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))


def _make_robots(text: str | None, delay: float | None = None, status: int = 200) -> RobotsResult:
    if text is None:
        return RobotsResult("https://example.com/robots.txt", 404, None, delay)
    parser = RobotFileParser()
    parser.parse(text.splitlines())
    return RobotsResult("https://example.com/robots.txt", status, parser, delay)


class TestLinkExtraction(unittest.TestCase):
    def test_extracts_only_anchor_hrefs_and_resolves_relative_links(self) -> None:
        html = """<!doctype html>
<html>
<head>
  <link rel="stylesheet" href="/style.css">
  <script src="/app.js"></script>
</head>
<body>
  <img src="/logo.png">
  <form action="/submit"></form>
  <a href="">Empty</a>
  <a href="#top">Fragment only</a>
  <a href="about">About</a>
  <a href="../team#lead">Team</a>
  <a href="/docs/guide.html">Guide</a>
</body>
</html>
"""
        links = extract_anchor_links(html, "https://example.com/blog/post")
        self.assertEqual(
            links,
            [
                "https://example.com/blog/about",
                "https://example.com/team#lead",
                "https://example.com/docs/guide.html",
            ],
        )


class TestFetchRobotsTxtOffline(unittest.TestCase):
    def test_parses_robots_disallow_and_crawl_delay(self) -> None:
        robots_body = b"User-agent: *\nDisallow: /private/\nCrawl-delay: 2\n"
        conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/plain; charset=utf-8"},
                body=robots_body,
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
        ):
            result = fetch_robots_txt("https://example.com/start")

        self.assertEqual(result.robots_url, "https://example.com/robots.txt")
        self.assertEqual(result.status, 200)
        self.assertEqual(result.crawl_delay, 2.0)
        assert result.parser is not None
        self.assertFalse(result.parser.can_fetch("ClickSEO", "https://example.com/private/page"))
        self.assertTrue(result.parser.can_fetch("ClickSEO", "https://example.com/public"))

    def test_404_and_410_mean_no_robots_rules(self) -> None:
        for status in (404, 410):
            with self.subTest(status=status):
                conn = _FakeConn(_FakeResponse(status=status, reason="Not Found"))
                with (
                    mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
                    mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
                    mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
                ):
                    result = fetch_robots_txt("https://example.com/")
                self.assertIsNone(result.parser)
                self.assertEqual(result.status, status)

    def test_robots_errors_fail_closed(self) -> None:
        cases = [
            (_FakeResponse(status=500, reason="Server Error"), "500"),
            (_FakeResponse(status=403, reason="Forbidden"), "403"),
            (_FakeResponse(status=302, headers={"Location": "https://other.example/robots.txt"}), "leaves the site origin"),
            (_FakeResponse(status=302, headers={"Location": "http://example.com/robots.txt"}), "https-to-http"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain", "Content-Encoding": "gzip"}, body=b"x"), "encoding"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"\xff\xfe"), "utf-8"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nRequest-rate: 0/5\n"), "request-rate"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nRequest-rate: 1/0\n"), "request-rate"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nRequest-rate: abc\n"), "request-rate"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nRequest-rate: -1/5\n"), "request-rate"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nCrawl-delay: -2\n"), "crawl-delay"),
            (_FakeResponse(status=200, headers={"Content-Type": "text/plain"}, body=b"User-agent: *\nCrawl-delay: slow\n"), "crawl-delay"),
        ]
        for response, expected in cases:
            with self.subTest(expected=expected):
                conn = _FakeConn(response)
                with (
                    mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
                    mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
                    mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
                ):
                    with self.assertRaises(FetchError) as ctx:
                        fetch_robots_txt("https://example.com/")
                self.assertIn(expected, str(ctx.exception).lower())

    def test_validates_pacing_directives_ignores_comments_and_unrelated_agents(self) -> None:
        # Absent directives return (None, None).
        self.assertEqual(
            validate_robots_pacing_directives("User-agent: *\nAllow: /\n"),
            (None, None),
        )

        # Commented-out malformed lines and inline comments are handled cleanly.
        self.assertEqual(
            validate_robots_pacing_directives(
                "User-agent: *\n"
                "# Request-rate: abc\n"
                "# Crawl-delay: -5\n"
                "Crawl-delay: 1.5 # decimal delay\n"
                "Request-rate: 2/8 # 4s per request\n"
            ),
            (1.5, 4.0),
        )

        # Malformed rules under unrelated user agents do not reject the crawl.
        self.assertEqual(
            validate_robots_pacing_directives(
                "User-agent: OtherBot\n"
                "Request-rate: abc\n"
                "Crawl-delay: -1\n"
                "\n"
                "User-agent: *\n"
                "Allow: /\n"
            ),
            (None, None),
        )

        # Specific ClickSEO group overrides wildcard group rules.
        self.assertEqual(
            validate_robots_pacing_directives(
                "User-agent: *\n"
                "Request-rate: abc\n"
                "\n"
                "User-agent: ClickSEO\n"
                "Crawl-delay: 2\n"
            ),
            (2.0, None),
        )

        # Malformed applicable rules are rejected.
        for bad_text, expected in (
            ("User-agent: *\nRequest-rate: abc\n", "invalid request-rate"),
            ("User-agent: *\nRequest-rate: -1/5\n", "invalid request-rate"),
            ("User-agent: *\nRequest-rate: 1/\n", "invalid request-rate"),
            ("User-agent: *\nRequest-rate: 0/5\n", "invalid request-rate"),
            ("User-agent: *\nRequest-rate: 1/0\n", "invalid request-rate"),
            ("User-agent: *\nCrawl-delay: -1\n", "invalid crawl-delay"),
            ("User-agent: *\nCrawl-delay: fast\n", "invalid crawl-delay"),
            ("User-agent: *\nCrawl-delay: \n", "invalid crawl-delay"),
            ("User-agent: ClickSEO\nRequest-rate: -1/5\n", "invalid request-rate"),
        ):
            with self.subTest(bad_text=bad_text):
                with self.assertRaises(FetchError) as ctx:
                    validate_robots_pacing_directives(bad_text)
                self.assertIn(expected, str(ctx.exception).lower())

    def test_decimal_crawl_delay_is_preserved_by_fetch_robots_txt(self) -> None:
        conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/plain"},
                body=b"User-agent: *\nCrawl-delay: 1.5\n",
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
        ):
            result = fetch_robots_txt("https://example.com/")
        self.assertEqual(result.crawl_delay, 1.5)

    def test_malformed_robots_pacing_stops_before_fetching_any_page(self) -> None:
        page_fetcher = mock.Mock()
        conn = _FakeConn(
            _FakeResponse(
                status=200,
                headers={"Content-Type": "text/plain"},
                body=b"User-agent: *\nRequest-rate: abc\n",
            )
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=conn),
        ):
            with self.assertRaises(FetchError) as ctx:
                crawl_site("https://example.com/", page_fetcher=page_fetcher)
        self.assertIn("invalid request-rate", str(ctx.exception).lower())
        page_fetcher.assert_not_called()


class TestCrawlSiteOffline(unittest.TestCase):
    def test_bfs_order_deduplication_and_filtering(self) -> None:
        pages = {
            "https://example.com/": """
                <html><head><title>Home</title><meta name="description" content="Home"></head>
                <body><h1>Home</h1>
                  <a href="https://EXAMPLE.COM:443/#dup-home">Home again</a>
                  <a href="/a">A</a>
                  <a href="/b#section">B</a>
                  <a href="https://other.example/ext">External</a>
                  <a href="http://example.com/insecure">Wrong scheme</a>
                  <a href="mailto:test@example.com">Email</a>
                  <a href="/brochure.pdf">PDF</a>
                  <a href="/logo.png">Image</a>
                </body></html>
            """,
            "https://example.com/a": """
                <html><head><title>A</title></head>
                <body><h1>A</h1><a href="/c">C</a><a href="/b">B dup</a></body></html>
            """,
            "https://example.com/b": """
                <html><head><title>B</title><meta name="description" content="B"></head>
                <body><p>No H1</p><a href="/d">D</a></body></html>
            """,
            "https://example.com/c": "<html><head></head><body><h1>C</h1></body></html>",
            "https://example.com/d": "<html><head><title>D</title></head><body><h1>D</h1></body></html>",
        }
        visited_order: list[str] = []

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            visited_order.append(url)
            return FetchResult(final_url=url, html=pages[url], redirects=0)

        result = crawl_site(
            "https://example.com",
            max_pages=4,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )

        self.assertEqual(
            visited_order,
            [
                "https://example.com/",
                "https://example.com/a",
                "https://example.com/b",
                "https://example.com/c",
            ],
        )
        self.assertEqual(result.audited_count, 4)
        self.assertEqual(result.failed_count, 0)
        self.assertEqual(result.attempts, 4)
        self.assertEqual(result.queued_remaining, 1)  # /d remains queued

        skip_reasons = {item.reason for item in result.skipped}
        self.assertIn("external_origin", skip_reasons)
        self.assertIn("non_http_or_invalid", skip_reasons)
        self.assertIn("non_html_file", skip_reasons)

    def test_failed_attempts_count_toward_max_pages(self) -> None:
        pages = {
            "https://example.com/": '<html><head><title>H</title></head><body><h1>H</h1><a href="/bad">Bad</a><a href="/ok">Ok</a></body></html>',
            "https://example.com/ok": "<html><head><title>Ok</title></head><body><h1>Ok</h1></body></html>",
        }

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url.endswith("/bad"):
                raise FetchError("Request failed with HTTP 500.")
            return FetchResult(final_url=url, html=pages[url], redirects=0)

        result = crawl_site(
            "https://example.com/",
            max_pages=2,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )

        self.assertEqual(result.attempts, 2)
        self.assertEqual(result.audited_count, 1)
        self.assertEqual(result.failed_count, 1)
        self.assertEqual(result.queued_remaining, 1)  # /ok never visited

    def test_bounds_pending_queue(self) -> None:
        links = "".join(f'<a href="/p{i}">P{i}</a>' for i in range(6))
        home = f"<html><head><title>H</title></head><body><h1>H</h1>{links}</body></html>"

        result = crawl_site(
            "https://example.com/",
            max_pages=1,
            max_queue=2,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=lambda u, **_kw: FetchResult(u, home, 0),
            sleep_fn=lambda _s: None,
        )

        self.assertEqual(result.queued_remaining, 2)
        queue_skips = [s for s in result.skipped if s.reason == "queue_limit"]
        self.assertEqual(len(queue_skips), 4)

    def test_respects_robots_disallow_and_crawl_delay(self) -> None:
        robots = _make_robots("User-agent: *\nDisallow: /private/\nCrawl-delay: 1.5\n", delay=1.5)
        now = [0.0]
        sleeps: list[float] = []

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        pages = {
            "https://example.com/": (
                '<html><head><title>H</title></head><body><h1>H</h1>'
                '<a href="/private/secret">Private</a><a href="/public">Public</a></body></html>'
            ),
            "https://example.com/public": "<html><head><title>P</title></head><body><h1>P</h1></body></html>",
        }

        result = crawl_site(
            "https://example.com/",
            max_pages=5,
            robots_fetcher=lambda _u: robots,
            page_fetcher=lambda u, **_kw: FetchResult(u, pages[u], 0),
            sleep_fn=fake_sleep,
            clock_fn=lambda: now[0],
        )

        self.assertEqual(result.audited_count, 2)
        self.assertEqual(sleeps, [1.5, 1.5])
        self.assertTrue(any(s.url == "https://example.com/private/secret" and s.reason == "robots_txt" for s in result.skipped))

    def test_request_rate_and_crawl_delay_enforced_with_fake_clock_including_redirects(self) -> None:
        # Both directives present; Request-rate (1/4 = 4s) is stricter than Crawl-delay (1s).
        robots_rate_wins = _make_robots("User-agent: *\nCrawl-delay: 1\nRequest-rate: 1/4\n")
        now = [0.0]
        timestamps: list[tuple[str, float]] = []
        sleeps: list[float] = []

        def fake_clock() -> float:
            return now[0]

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        def fake_robots(_url: str) -> RobotsResult:
            timestamps.append(("robots.txt", now[0]))
            return robots_rate_wins

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            timestamps.append((url, now[0]))
            if url == "https://example.com/":
                if redirect_validator is not None:
                    redirect_validator(validate_url("https://example.com/home"))
                timestamps.append(("https://example.com/home", now[0]))
                return FetchResult(
                    final_url="https://example.com/home",
                    html='<html><head><title>H</title></head><body><h1>H</h1><a href="/next">Next</a></body></html>',
                    redirects=1,
                )
            return FetchResult(
                final_url=url,
                html="<html><head><title>N</title></head><body><h1>N</h1></body></html>",
                redirects=0,
            )

        result = crawl_site(
            "https://example.com/",
            max_pages=4,
            robots_fetcher=fake_robots,
            page_fetcher=fake_fetch,
            sleep_fn=fake_sleep,
            clock_fn=fake_clock,
        )

        self.assertEqual(result.crawl_delay, 4.0)
        self.assertEqual(sleeps, [4.0, 4.0, 4.0])
        self.assertEqual(
            timestamps,
            [
                ("robots.txt", 0.0),
                ("https://example.com/", 4.0),
                ("https://example.com/home", 8.0),
                ("https://example.com/next", 12.0),
            ],
        )

        # Both directives present; Crawl-delay (3s) is stricter than Request-rate (1/2 = 2s).
        robots_delay_wins = _make_robots("User-agent: *\nCrawl-delay: 3\nRequest-rate: 1/2\n")
        now2 = [0.0]
        sleeps2: list[float] = []
        result2 = crawl_site(
            "https://example.com/",
            max_pages=2,
            robots_fetcher=lambda _u: robots_delay_wins,
            page_fetcher=lambda u, **_kw: FetchResult(u, '<html><head><title>H</title></head><body><h1>H</h1><a href="/a">A</a></body></html>', 0),
            sleep_fn=lambda s: (sleeps2.append(s), now2.__setitem__(0, now2[0] + s)),
            clock_fn=lambda: now2[0],
        )
        self.assertEqual(result2.crawl_delay, 3.0)
        self.assertEqual(sleeps2, [3.0, 3.0])

        # Request-rate only (2/4 = 2.0s) enforced without Crawl-delay.
        robots_rate_only = _make_robots("User-agent: *\nRequest-rate: 2/4\n")
        now3 = [0.0]
        sleeps3: list[float] = []
        result3 = crawl_site(
            "https://example.com/",
            max_pages=2,
            robots_fetcher=lambda _u: robots_rate_only,
            page_fetcher=lambda u, **_kw: FetchResult(u, '<html><head><title>H</title></head><body><h1>H</h1><a href="/a">A</a></body></html>', 0),
            sleep_fn=lambda s: (sleeps3.append(s), now3.__setitem__(0, now3[0] + s)),
            clock_fn=lambda: now3[0],
        )
        self.assertEqual(result3.crawl_delay, 2.0)
        self.assertEqual(sleeps3, [2.0, 2.0])

    def test_excessive_or_invalid_request_rate_stops_crawl(self) -> None:
        for robots_txt, expected in (
            ("User-agent: *\nRequest-rate: 1/30\n", "request-rate"),
            ("User-agent: *\nRequest-rate: 0/5\n", "invalid request-rate"),
            ("User-agent: *\nRequest-rate: 1/0\n", "invalid request-rate"),
        ):
            with self.subTest(robots_txt=robots_txt):
                robots = _make_robots(robots_txt)
                with self.assertRaises(FetchError) as ctx:
                    crawl_site(
                        "https://example.com/",
                        robots_fetcher=lambda _u: robots,
                        page_fetcher=lambda *_a, **_kw: self.fail("must not crawl with invalid/excessive rate"),
                    )
                self.assertIn(expected, str(ctx.exception).lower())

    def test_second_page_404_continues_and_audits_pages_three_and_four(self) -> None:
        request_order: list[str] = []
        pages = {
            "https://example.com/": (
                '<html><head><title>Home</title><meta name="description" content="Home"></head>'
                '<body><h1>Home</h1><a href="/missing">Missing</a><a href="/about">About</a><a href="/contact">Contact</a></body></html>'
            ),
            "https://example.com/about": (
                '<html><head><title>About</title></head><body><h1>About</h1></body></html>'
            ),
            "https://example.com/contact": (
                '<html><head><title>Contact</title><meta name="description" content="Contact"></head><body><h1>Contact</h1></body></html>'
            ),
        }

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            request_order.append(url)
            if url == "https://example.com/missing":
                raise FetchError("Request failed with HTTP 404 Not Found.")
            return FetchResult(final_url=url, html=pages[url], redirects=0)

        stdout = io.StringIO()
        stderr = io.StringIO()
        real_crawl = crawl_site
        with mock.patch(
            "clickseo.__main__.crawl_site",
            side_effect=lambda u, *, max_pages=10: real_crawl(
                u,
                max_pages=max_pages,
                robots_fetcher=lambda _u: _make_robots(None),
                page_fetcher=fake_fetch,
                sleep_fn=lambda _s: None,
            ),
        ):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main(["--site", "https://example.com/", "--max-pages", "4"])

        output = stdout.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(
            request_order,
            [
                "https://example.com/",
                "https://example.com/missing",
                "https://example.com/about",
                "https://example.com/contact",
            ],
        )
        self.assertIn("[FAILED] https://example.com/missing", output)
        self.assertIn("[AUDITED] https://example.com/about", output)
        self.assertIn("[AUDITED] https://example.com/contact", output)
        self.assertIn("Totals: 3 audited, 0 skipped, 1 failed (4/4 page attempts)", output)

    def test_stops_when_robots_blocks_start_url_or_exceeds_delay_limit(self) -> None:
        blocked = _make_robots("User-agent: *\nDisallow: /\n")
        with self.assertRaises(FetchError) as ctx:
            crawl_site(
                "https://example.com/",
                robots_fetcher=lambda _u: blocked,
                page_fetcher=lambda *_a, **_kw: self.fail("must not fetch disallowed start URL"),
            )
        self.assertIn("robots.txt", str(ctx.exception).lower())

        huge_delay = _make_robots("User-agent: *\nCrawl-delay: 60\n", delay=60.0)
        with self.assertRaises(FetchError) as ctx:
            crawl_site(
                "https://example.com/",
                robots_fetcher=lambda _u: huge_delay,
                page_fetcher=lambda *_a, **_kw: self.fail("must not ignore excessive crawl delay"),
            )
        self.assertIn("crawl-delay", str(ctx.exception).lower())

    def test_stops_when_robots_cannot_be_fetched_safely(self) -> None:
        def failing_robots(_url: str) -> RobotsResult:
            raise FetchError("Could not safely check robots.txt (HTTP 503).")

        with self.assertRaises(FetchError) as ctx:
            crawl_site(
                "https://example.com/",
                robots_fetcher=failing_robots,
                page_fetcher=lambda *_a, **_kw: self.fail("must not crawl without safe robots.txt check"),
            )
        self.assertIn("robots.txt", str(ctx.exception).lower())

    def test_rejects_out_of_scope_redirect_before_connecting(self) -> None:
        origin = url_origin(validate_url("https://example.com/start"))

        def check_origin(next_target) -> None:
            if url_origin(next_target) != origin:
                raise FetchError("Redirect leaves the allowed origin.")

        first_conn = _FakeConn(
            _FakeResponse(status=302, headers={"Location": "https://other.example/landing"})
        )
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]) as mock_dns,
            mock.patch("clickseo.fetch.socket.socket", return_value=_FakeSocket()) as mock_sock,
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", return_value=first_conn) as mock_https,
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/start", redirect_validator=check_origin)

        self.assertIn("allowed origin", str(ctx.exception).lower())
        self.assertEqual(mock_dns.call_count, 1)
        self.assertEqual(mock_sock.call_count, 1)
        self.assertEqual(mock_https.call_count, 1)
        self.assertTrue(first_conn.closed)

    def test_redirect_to_already_audited_page_is_not_duplicated(self) -> None:
        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url == "https://example.com/":
                return FetchResult(
                    final_url="https://example.com/",
                    html='<html><head><title>H</title></head><body><h1>H</h1><a href="/alias">Alias</a></body></html>',
                    redirects=0,
                )
            return FetchResult(
                final_url="https://example.com/",
                html="<html><head><title>H</title></head><body><h1>H</h1></body></html>",
                redirects=1,
            )

        result = crawl_site(
            "https://example.com/",
            max_pages=5,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )

        self.assertEqual(result.attempts, 2)
        self.assertEqual(result.audited_count, 1)
        self.assertTrue(any(s.reason == "duplicate_redirect" for s in result.skipped))

    def test_crawl_resolves_canonical_after_redirect_and_checks_x_robots_tag(self) -> None:
        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url == "https://example.com/":
                return FetchResult(
                    final_url="https://example.com/home",
                    html=(
                        '<html><head><title>Home</title><meta name="description" content="Home">'
                        '<link rel="canonical" href="home"></head>'
                        '<body><h1>Home</h1><a href="/private-header">Next</a></body></html>'
                    ),
                    redirects=1,
                    x_robots_tags=("max-image-preview:large",),
                )
            return FetchResult(
                final_url="https://example.com/private-header",
                html=(
                    '<html><head><title>Private</title><meta name="description" content="Private">'
                    '<link rel="canonical" href="https://example.com/other"></head>'
                    "<body><h1>Private</h1></body></html>"
                ),
                redirects=0,
                x_robots_tags=("googlebot: noindex",),
            )

        result = crawl_site(
            "https://example.com/",
            max_pages=4,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )

        self.assertEqual(result.audited_count, 2)
        home_checks = {c.code: c for c in result.pages[0].checks}
        self.assertEqual(home_checks["canonical_url"].status, "PASS")
        self.assertIn("https://example.com/home", home_checks["canonical_url"].detail or "")
        self.assertEqual(home_checks["indexability"].status, "PASS")
        self.assertEqual(result.pages[0].issues, ())

        priv_checks = {c.code: c for c in result.pages[1].checks}
        self.assertEqual(priv_checks["canonical_url"].status, "REVIEW")
        self.assertIn("another page", (priv_checks["canonical_url"].detail or "").lower())
        self.assertEqual(priv_checks["indexability"].status, "REVIEW")
        self.assertIn("googlebot-only", (priv_checks["indexability"].detail or "").lower())
        self.assertEqual(result.pages[1].issues, ())

    def test_extract_anchor_links_respects_valid_base_href_and_ignores_invalid(self) -> None:
        html_valid = (
            '<html><head><base href="https://example.com/docs/"></head>'
            '<body><a href="guide">Guide</a><a href="missing#sec">Missing</a></body></html>'
        )
        self.assertEqual(
            extract_anchor_links(html_valid, "https://example.com/start"),
            ["https://example.com/docs/guide", "https://example.com/docs/missing#sec"],
        )

        html_invalid = (
            '<html><head><base href="javascript:alert(1)"></head>'
            '<body><a href="guide">Guide</a></body></html>'
        )
        self.assertEqual(
            extract_anchor_links(html_invalid, "https://example.com/blog/post"),
            ["https://example.com/blog/guide"],
        )

        html_body_base = (
            '<html><head></head><body><base href="https://example.com/ignored/">'
            '<a href="guide">Guide</a></body></html>'
        )
        self.assertEqual(
            extract_anchor_links(html_body_base, "https://example.com/blog/post"),
            ["https://example.com/blog/guide"],
        )

    def test_broken_links_shared_target_repeated_anchors_and_late_source(self) -> None:
        requests: list[str] = []
        pages = {
            "https://example.com/": (
                '<html><head><title>Home</title></head><body><h1>Home</h1>'
                '<a href="/missing#one">M1</a>'
                '<a href="/missing#two">M2</a>'
                '<a href="/about">About</a>'
                "</body></html>"
            ),
            # /about is audited AFTER /missing has already returned 404.
            "https://example.com/about": (
                '<html><head><title>About</title></head><body><h1>About</h1>'
                '<a href="/missing">Missing again</a>'
                '<a href="/missing">Missing dup</a>'
                "</body></html>"
            ),
        }

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            requests.append(url)
            if url == "https://example.com/missing":
                raise FetchError("Request failed with HTTP 404 Not Found.", http_status=404, final_url=url)
            return FetchResult(final_url=url, html=pages[url], redirects=0)

        result = crawl_site(
            "https://example.com/",
            max_pages=5,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )

        # No extra requests, HEADs, or retries beyond the 3 BFS page attempts.
        self.assertEqual(
            requests,
            ["https://example.com/", "https://example.com/missing", "https://example.com/about"],
        )
        self.assertEqual(result.attempts, 3)
        self.assertEqual(result.audited_count, 2)
        self.assertEqual(result.failed_count, 1)
        self.assertEqual(len(result.broken_links), 1)

        broken = result.broken_links[0]
        self.assertEqual(broken.url, "https://example.com/missing")
        self.assertEqual(broken.status_code, 404)
        self.assertIsNone(broken.final_url)
        self.assertEqual(broken.source_count, 2)
        self.assertEqual(broken.source_pages, ("https://example.com/", "https://example.com/about"))
        self.assertFalse(broken.sources_truncated)
        self.assertFalse(result.link_tracking_truncated)

    def test_broken_link_redirect_to_410_and_fetch_html_structured_status(self) -> None:
        first_conn = _FakeConn(_FakeResponse(status=301, headers={"Location": "/removed"}))
        second_conn = _FakeConn(_FakeResponse(status=404, reason="Not Found"))
        with (
            mock.patch("clickseo.fetch.socket.getaddrinfo", return_value=[_addrinfo(PUBLIC_IPV4)]),
            mock.patch("clickseo.fetch.socket.socket", side_effect=[_FakeSocket(), _FakeSocket()]),
            mock.patch("clickseo.fetch._PinnedHTTPSConnection", side_effect=[first_conn, second_conn]),
        ):
            with self.assertRaises(FetchError) as ctx:
                fetch_html("https://example.com/old")
        self.assertEqual(ctx.exception.http_status, 404)
        self.assertEqual(ctx.exception.final_url, "https://example.com/removed")

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url == "https://example.com/":
                return FetchResult(
                    final_url=url,
                    html='<html><head><title>H</title></head><body><h1>H</h1><a href="/legacy">Old</a></body></html>',
                    redirects=0,
                )
            raise FetchError(
                "Request failed with HTTP 410 Gone.",
                http_status=410,
                final_url="https://example.com/archived?secret=1",
            )

        result = crawl_site(
            "https://example.com/",
            max_pages=4,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(len(result.broken_links), 1)
        broken = result.broken_links[0]
        self.assertEqual(broken.url, "https://example.com/legacy")
        self.assertEqual(broken.status_code, 410)
        self.assertEqual(broken.final_url, "https://example.com/archived?secret=1")
        self.assertEqual(broken.source_pages, ("https://example.com/",))

    def test_non_404_failures_start_url_404_and_skipped_links_are_not_broken(self) -> None:
        # Start URL failing with 404 alone is NOT reported as a broken internal link.
        start_only = crawl_site(
            "https://example.com/",
            max_pages=3,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=lambda u, **_kw: (_ for _ in ()).throw(
                FetchError("Request failed with HTTP 404 Not Found.", http_status=404, final_url=u)
            ),
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(start_only.failed_count, 1)
        self.assertEqual(start_only.broken_links, ())

        # 403, 500, timeout, TLS, error mentioning "404" without structured status, skipped, and unvisited.
        robots = _make_robots("User-agent: *\nDisallow: /blocked\n")
        home = (
            '<html><head><title>H</title></head><body><h1>H</h1>'
            '<a href="/forbidden">403</a>'
            '<a href="/error">500</a>'
            '<a href="/slow">timeout</a>'
            '<a href="/fake-msg">fake</a>'
            '<a href="/blocked">robots</a>'
            '<a href="/doc.pdf">pdf</a>'
            '<a href="/unvisited">unvisited</a>'
            "</body></html>"
        )
        errors = {
            "https://example.com/forbidden": FetchError("HTTP 403 Forbidden", http_status=403),
            "https://example.com/error": FetchError("HTTP 500 Server Error", http_status=500),
            "https://example.com/slow": FetchError("Request timed out."),
            # Must NOT match string "404" when http_status is None.
            "https://example.com/fake-msg": FetchError("Upstream proxy said HTTP 404 in text"),
        }

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url in errors:
                raise errors[url]
            return FetchResult(final_url=url, html=home, redirects=0)

        result = crawl_site(
            "https://example.com/",
            max_pages=5,
            robots_fetcher=lambda _u: robots,
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )
        self.assertEqual(result.failed_count, 4)
        self.assertEqual(result.queued_remaining, 1)
        self.assertEqual(result.broken_links, ())

    def test_broken_link_source_tracking_bounds_and_truncation(self) -> None:
        pages = {
            "https://example.com/": (
                '<html><head><title>H</title></head><body><h1>H</h1>'
                '<a href="/missing">M</a><a href="/a">A</a></body></html>'
            ),
            "https://example.com/a": (
                '<html><head><title>A</title></head><body><h1>A</h1>'
                '<a href="/missing">M</a></body></html>'
            ),
        }

        def fake_fetch(url: str, *, redirect_validator=None) -> FetchResult:
            del redirect_validator
            if url == "https://example.com/missing":
                raise FetchError("HTTP 404 Not Found.", http_status=404, final_url=url)
            return FetchResult(final_url=url, html=pages[url], redirects=0)

        result = crawl_site(
            "https://example.com/",
            max_pages=5,
            max_sources_per_target=1,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=fake_fetch,
            sleep_fn=lambda _s: None,
        )
        self.assertTrue(result.link_tracking_truncated)
        self.assertEqual(len(result.broken_links), 1)
        broken = result.broken_links[0]
        self.assertEqual(broken.source_count, 2)
        self.assertEqual(broken.source_pages, ("https://example.com/",))
        self.assertTrue(broken.sources_truncated)

        # Target cap sets link_tracking_truncated as well.
        capped = crawl_site(
            "https://example.com/",
            max_pages=1,
            max_tracked_targets=1,
            robots_fetcher=lambda _u: _make_robots(None),
            page_fetcher=lambda u, **_kw: FetchResult(u, pages["https://example.com/"], 0),
            sleep_fn=lambda _s: None,
        )
        self.assertTrue(capped.link_tracking_truncated)

    def test_validates_max_pages_bounds(self) -> None:
        for bad in (0, -1, 11, 100, True, False):
            with self.subTest(bad=bad):
                with self.assertRaises(FetchError):
                    crawl_site("https://example.com/", max_pages=bad)  # type: ignore[arg-type]


class TestCliSiteMode(unittest.TestCase):
    def _run_main(self, args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_site_prints_results_totals_and_partial_coverage(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=3,
            attempts=3,
            pages=(
                PageAuditResult("https://example.com/", "audited", issues=("missing_description",)),
                PageAuditResult("https://example.com/about", "audited", issues=()),
                PageAuditResult("https://example.com/broken", "failed", error="HTTP 404 Not Found"),
            ),
            skipped=(
                SkippedLink("https://other.example/", "external_origin"),
                SkippedLink("https://example.com/file.pdf", "non_html_file"),
            ),
            queued_remaining=2,
            crawl_delay=1.0,
            robots_status=200,
        )

        with mock.patch("clickseo.__main__.crawl_site", return_value=fake_result) as mock_crawl:
            code, stdout, stderr = self._run_main(["--site", "https://example.com/", "--max-pages", "3"])

        mock_crawl.assert_called_once_with("https://example.com/", max_pages=3)
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("limited single-origin crawl, max 3 pages", stdout)
        self.assertIn("Crawl delay respected: 1s", stdout)
        self.assertIn("[AUDITED] https://example.com/", stdout)
        self.assertIn("Title: PASS | Meta description: MISSING | H1: PASS", stdout)
        self.assertIn("[FAILED] https://example.com/broken", stdout)
        self.assertIn("Totals: 2 audited, 2 skipped, 1 failed (3/3 page attempts)", stdout)
        self.assertIn("No broken internal links detected in checked pages.", stdout)
        self.assertIn("Coverage: Partial", stdout)
        self.assertNotIn("complete website audit", stdout.lower())

    def test_cli_site_reports_and_masks_broken_internal_links(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://user:pass@example.com/?ref=1#top",
            max_pages=5,
            attempts=4,
            pages=(
                PageAuditResult("https://example.com/?s=1", "audited", issues=()),
                PageAuditResult("https://example.com/about?s=2", "audited", issues=()),
                PageAuditResult(
                    "https://example.com/old?token=secret#a",
                    "failed",
                    error="Request failed with HTTP 404 Not Found: https://user:pass@example.com/gone?x=9#b",
                ),
                PageAuditResult(
                    "https://example.com/slow?session=xyz",
                    "failed",
                    error="Request timed out.",
                ),
            ),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
            broken_links=(
                BrokenInternalLink(
                    url="https://example.com/old?token=secret#a",
                    status_code=404,
                    final_url="https://example.com/gone?dest=secret#c",
                    source_pages=("https://example.com/?s=1",),
                    source_count=2,
                    sources_truncated=True,
                ),
            ),
            link_tracking_truncated=True,
        )
        with mock.patch("clickseo.__main__.crawl_site", return_value=fake_result):
            code, stdout, stderr = self._run_main(["--site", "https://example.com/"])

        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("Broken internal links (1 distinct target):", stdout)
        self.assertIn("[HTTP 404] https://example.com/old -> https://example.com/gone", stdout)
        self.assertIn("Linked from (2; showing first 1): https://example.com/", stdout)
        self.assertIn("safety limit", stdout.lower())
        for secret in ("user:pass", "token=secret", "dest=secret", "session=xyz", "ref=1", "x=9", "#top", "#a", "#b", "#c"):
            self.assertNotIn(secret, stdout)

    def test_cli_site_default_max_pages_and_argument_errors(self) -> None:
        fake_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=DEFAULT_MAX_PAGES,
            attempts=1,
            pages=(PageAuditResult("https://example.com/", "audited", issues=()),),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
        )
        with mock.patch("clickseo.__main__.crawl_site", return_value=fake_result) as mock_crawl:
            code, stdout, _ = self._run_main(["--site", "https://example.com/"])
        mock_crawl.assert_called_once_with("https://example.com/", max_pages=10)
        self.assertEqual(code, 0)
        self.assertIn("not a complete website audit", stdout.lower())

        invalid_args = [
            ["--site", "https://example.com/", "--max-pages", "0"],
            ["--site", "https://example.com/", "--max-pages", "11"],
            ["--max-pages", "5", "examples/demo.html"],
            ["--max-pages", "5", "--url", "https://example.com/"],
            ["--site", "https://example.com/", "--url", "https://example.com/"],
            ["--site", "https://example.com/", "examples/demo.html"],
        ]
        for args in invalid_args:
            with self.subTest(args=args):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as ctx:
                    main(args)
                self.assertEqual(ctx.exception.code, 2)

    def test_cli_site_returns_nonzero_when_no_pages_audited_or_robots_error(self) -> None:
        with mock.patch("clickseo.__main__.crawl_site", side_effect=FetchError("Could not safely check robots.txt.")):
            code, stdout, stderr = self._run_main(["--site", "https://example.com/"])
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("robots.txt", stderr.lower())

        empty_result = SiteAuditResult(
            start_url="https://example.com/",
            max_pages=5,
            attempts=1,
            pages=(PageAuditResult("https://example.com/", "failed", error="HTTP 500"),),
            skipped=(),
            queued_remaining=0,
            crawl_delay=0.0,
            robots_status=404,
        )
        with mock.patch("clickseo.__main__.crawl_site", return_value=empty_result):
            code, stdout, _ = self._run_main(["--site", "https://example.com/"])
        self.assertEqual(code, 1)
        self.assertIn("0 audited, 0 skipped, 1 failed", stdout)


if __name__ == "__main__":
    unittest.main()
