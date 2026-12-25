# ClickSEO

**An open-source project by Made to Click.**

ClickSEO is a local-first toolkit for auditing local UTF-8 HTML files, a single public HTTP(S) page, or a limited same-origin set of linked pages (`1–10` attempts) for basic technical SEO elements. It provides a command-line tool and a local web dashboard sharing `clickseo.audit`, `clickseo.fetch`, and `clickseo.crawl`.

> **Project status:** Early development. Local UTF-8 HTML auditing, single-page public HTTP(S) URL auditing, limited multi-page same-origin site audits (`1–10` page attempts), broken internal link reporting (`HTTP 404`/`410` only), and printable A4 reports are implemented in both the CLI and the local dashboard for title, meta description, H1, canonical URL, and indexability signals. Production releases and automatic fixes are not yet available.

## Requirements

- **Runtime:** Python (standard library only; no third-party packages required) and a web browser for the local dashboard.
- **Tests:** Python (`unittest`) and Node.js (`node` available on `PATH`) for the 19 frontend regression tests in `tests/test_frontend.py` (no npm packages required). If `node` is missing from `PATH`, those 19 tests fail with `FileNotFoundError` rather than being skipped.

### Substantiated versions & platforms

- **Locally verified:** macOS (`Darwin arm64`) with **Python `3.15.2`** and **Node.js `v26.13.1`**.
- **Configured in CI (`.github/workflows/ci.yml`):** `ubuntu-latest` with Python `3.12` and Node.js `22` (not yet run on GitHub).
- Minimum supported Python/Node.js versions and other platforms (such as Windows or local Linux setups) have not been verified yet.

## Fresh-clone setup

From a fresh clone, enter the repository root and create a virtual environment (no package installs are needed):

```bash
cd clickseo
python3 -m venv .venv
```

Commands below use `.venv/bin/python` (macOS/Linux virtual environment layout).

- **Run the CLI demo:**

  ```bash
  .venv/bin/python -m clickseo examples/demo.html
  ```

- **Start the local dashboard:**

  ```bash
  .venv/bin/python -m clickseo.dashboard
  ```

  Then open `http://127.0.0.1:8765` in your browser.

- **Run the full offline test suite:**

  ```bash
  .venv/bin/python -m unittest discover -s tests -v
  ```

## What it checks

Both the CLI and the local dashboard accept a **local UTF-8 HTML file**, a **single public HTTP(S) URL**, or a **limited same-origin website crawl**. All three run five read-only checks on file-provided or server-returned HTML (and `X-Robots-Tag` headers for fetched pages) **without executing JavaScript**:

1. **Title** (`missing_title`, core): non-empty `<title>` inside `<head>`.
2. **Meta description** (`missing_description`, core): `<meta>` inside `<head>` with `name="description"` (case-insensitive) and non-empty `content`.
3. **H1** (`missing_h1`, core): non-empty `<h1>` inside `<body>`.
4. **Canonical URL** (`canonical_url`, review): inspects `<link rel="canonical">` inside `<head>` (case-insensitive `rel` tokens), flagging missing, empty, malformed, credential-bearing, or duplicate tags as `REVIEW` items. For URL audits and crawls, relative canonicals resolve against the final page URL while respecting a valid HTML `<base href>`; matching self-canonicals pass, while different targets are marked `REVIEW` (not proof of an SEO error). For local files, ClickSEO never invents a website origin and notes when relative canonicals cannot be resolved. **Canonical targets are never fetched.**
5. **Indexability signals** (`indexability`, review): checks HTML `robots` and `googlebot` `<meta>` tags (mixed case, multiple tags, `noindex`, `none`, and conflicting directives) and, for fetched pages, repeated and crawler-specific `X-Robots-Tag` response headers (keeping Googlebot-only and other crawler-specific restrictions distinct from general rules). Explicit `noindex`/`none` signals are reported with their source as `REVIEW`; otherwise ClickSEO reports **"No noindex detected"** (never "Indexed"). For local files, ClickSEO notes that HTTP headers were not checked. **Indexing is never inferred from `robots.txt`.**

Statuses stay strictly distinct across CLI, dashboard, crawl cards, and printable A4 reports: **`PASS`**, **`MISSING`** (core fields), **`REVIEW`** (canonical/indexability review items), and **`FAILED`** (HTTP/network fetch failures in crawl mode).

## CLI usage

Run the CLI against the included sample file:

```bash
.venv/bin/python -m clickseo examples/demo.html
```

Expected output:

```text
ClickSEO Audit: examples/demo.html
[PASS] Title
[MISSING] Meta description
  Fix: Add a non-empty <meta name="description" content="..."> inside <head>.
[PASS] H1
[REVIEW] Canonical URL
  Detail: No canonical link found in <head>. Consider adding one if duplicate URLs are possible; this is a review item, not proof of an SEO error.
[PASS] Indexability signals
  Detail: No noindex detected in HTML meta robots/googlebot tags (HTTP headers were not checked for local files).
Summary: 3 passed, 1 missing, 1 to review
```

Missing files, directories, permission errors, and invalid UTF-8 files print an error to `stderr` and exit with code `1`.

### Single-page URL audit

Audit one public HTTP(S) page with `--url` (do not pass both a file path and `--url`):

```bash
.venv/bin/python -m clickseo --url https://example.com/
```

The CLI uses the same report format as local file audits and prints the final URL after any allowed redirects. It fetches the single page with `GET`, checks the server-returned HTML without executing JavaScript, does not crawl links or submit forms, and never modifies the site.

URL audit limits and safety checks:

- **Schemes & credentials:** HTTP and HTTPS only; URLs with credentials (`user:pass@` or `@` in the host section) are rejected.
- **Public destinations only:** `localhost` and non-public IP addresses (private, loopback, link-local, multicast, reserved, unspecified, and IPv4-mapped non-public IPv6 addresses) are rejected. The host is rejected if any resolved address is non-public, and connections are pinned to the validated resolved IP address (with TLS hostname verification still using the original hostname).
- **Redirects:** Maximum 5 redirects. Each redirect target is re-validated before connecting. HTTP-to-HTTPS and HTTPS-to-HTTPS redirects are allowed; **HTTPS-to-HTTP redirects are blocked** before opening a new connection.
- **Response limits:** 2 MiB maximum response size, `Accept-Encoding: identity` only (compressed responses such as `gzip`, `br`, or `deflate` are rejected), `text/html` or `application/xhtml+xml` content types only, and strict UTF-8 decoding (non-UTF-8 charsets or bytes are rejected).
- **Timeout:** A 10-second timeout is applied as a **best-effort** limit across socket connection, redirects, and reads—not a hard wall-clock limit, because DNS resolution (`socket.getaddrinfo`) can exceed it.
- **Errors:** Unsupported URLs, non-public destinations, HTTP errors, invalid content/encoding/UTF-8, oversized responses, TLS errors, and timeouts print an error to `stderr` and exit with code `1`.

### Multi-page site audit (limited crawl)

Run a bounded, breadth-first, same-origin audit of up to 10 pages (default `10`, valid range `1`–`10`, including the start page):

```bash
.venv/bin/python -m clickseo --site https://example.com/ --max-pages 10
```

- Follows HTML `<a href>` links breadth-first, one page at a time, on the **same origin only** (same scheme, hostname, and port), resolving relative links against the page URL or a valid `<base href>` in `<head>`. Fragments are removed and duplicate URLs are skipped.
- Skips external links, non-HTTP(S) links, and obvious non-HTML file extensions (such as `.pdf`, images, CSS, JS, archives, and feeds).
- Counts failed page attempts toward `--max-pages` and bounds the pending queue (100 URLs).
- **Broken internal links (observed HTTP 404/410 only):** Reports distinct same-origin internal targets that returned a structured HTTP `404` or `410` during the crawl—using **only requests already made by the crawl** (no `HEAD` requests, extra `GET`s, or retries). Lists each target's HTTP status, redirect destination when a redirect ends in `404`/`410`, and every distinct audited source page (deduplicating repeated anchors from the same page and retaining late-discovered sources). A failed start URL alone, `403`, `5xx`, timeouts, TLS errors, blocked redirects, skipped links, and unvisited links are **never** classified as broken internal links. Source tracking is bounded (`200` tracked targets, `50` stored sources per target) with any truncation disclosed explicitly. When none are observed, ClickSEO states **"No broken internal links detected in checked pages."** (never implying the entire site was checked). Displayed URLs and errors mask credentials, query strings, and fragments.
- Fetches and enforces `robots.txt` using the same pinned-socket public-IP, TLS, redirect, and timeout protections. Both `Crawl-delay` (including decimal values) and `Request-rate` directives are parsed and enforced for applicable `User-agent` rules (with specific `ClickSEO` groups taking precedence over `*`, comments stripped, and unrelated user agents ignored). When both directives apply, the stricter minimum interval is enforced across `robots.txt`, page fetches, and allowed redirect hops. Only `404`/`410` are treated as no `robots.txt` rules; if `robots.txt` cannot be checked safely, contains a malformed/invalid pacing directive (such as `Request-rate: abc`, `-1/5`, `0/5`, `1/0`, or negative/non-numeric `Crawl-delay`), or requests a delay/interval over the 10s safety cap, the audit stops before fetching any HTML page.
- Rejects out-of-origin redirects and redirects to `robots.txt`-disallowed paths before opening a connection to the destination.
- Checks server-returned HTML only (JavaScript is not executed). Shows Title, Meta description, and H1 results per page plus totals for audited, skipped, and failed pages, and reports partial coverage honestly rather than calling a limited crawl a complete website audit.

## Local dashboard

Start the dashboard server:

```bash
.venv/bin/python -m clickseo.dashboard
```

Open `http://127.0.0.1:8765` in your browser. The server binds only to `127.0.0.1:8765`, requires the expected local `Host` header, rejects cross-origin requests, and does not enable CORS.

- **Three audit modes:** Use the **HTML file** / **Website URL** / **Website crawl** toggle (defaults to **HTML file**). Switching modes, editing inputs, starting a new audit, or encountering an error clears previous results, preview, print report, and cached HTML and cancels any pending browser request.
- **HTML file mode:** Accepts local UTF-8 HTML files up to 2 MiB sent as raw bytes to `POST /api/audit`. Server-side file paths are not accepted. If a selected file changes on disk and cannot be read, the dashboard clears the previous result and prompts you to choose the file again before rerunning the audit.
- **Website URL mode:** Sends a bounded JSON body (`{"url": "..."}`, up to 8 KiB) to `POST /api/audit-url`, reusing `clickseo.fetch.fetch_html()` and `audit_html()` with the same URL, public-destination, redirect (including blocking HTTPS-to-HTTP downgrades), 2 MiB response, UTF-8, and best-effort 10-second timeout limits listed above. Browser cookies and credentials are not forwarded. The dashboard checks one page's server-returned HTML without executing JavaScript and displays the final URL after any allowed redirects.
- **Website crawl mode:** Sends a bounded JSON body (`{"url": "...", "max_pages": 1..10}`, up to 8 KiB, default `10`) to `POST /api/audit-site`, reusing `clickseo.crawl.crawl_site()` with all existing `robots.txt`, pacing, redirect, and network protections. Only one active crawl is allowed per server (`409 Conflict` if another is running), raw HTML is never returned, and leaving the tab may not stop a crawl already running on the server. Shows audited/skipped/failed totals, attempts vs. limit, skipped reasons, explicit partial-coverage messaging, observed broken internal links (`HTTP 404`/`410` only, with distinct target count and masked source pages, kept separate from timeouts and other fetch failures), and per-page results for all five SEO checks (or failure reason). Displayed URLs and errors mask credentials, query strings, and fragments without altering editable inputs or fetch URLs. Fix preview and HTML download controls stay hidden in crawl mode.
- **Read-only inspection:** HTML is inspected as text only—never executed, rendered, or saved to disk.
- **Meta description preview:** When a meta description is missing, you can enter a proposed description and click **Preview fix**. The dashboard displays the escaped `<meta name="description" content="...">` tag and re-audits a temporary in-memory copy separately from the original audit. For URL audits, the preview reuses the exact HTML and `X-Robots-Tag` headers returned by the successful audit (along with the final page URL) without fetching the URL again, keeping canonical and indexability results consistent (if that HTML is unavailable, the dashboard explains why while keeping the audit results visible). Original files and websites are never modified or saved.
- **Approval-gated HTML download (uploaded files only):** After a successful meta description preview where the description check passes and the fix can be applied safely without duplicating tags (a single `<head>` with zero or one empty/missing-content description tag), you can check **"I confirm the client approved this change."** to enable **Download fixed HTML**. This downloads a separate UTF-8 copy ending in `-fixed.html` using the exact HTML from the preview—never modifying the original file or writing to disk on the server. Remaining issues (such as a missing title or H1) are shown before download. This checkbox is **self-confirmation only**; ClickSEO does not verify client approval. Editing the description, switching modes, starting a new audit/preview, or encountering an error clears confirmation and invalidates the download. **Website URL mode stays preview-only.**
- **Print / Save as PDF report:** After a successful file, URL, or crawl audit (including partial crawls with failed pages), click **Print / Save as PDF** to open the browser print dialog with an A4 client-facing report built only from the current in-memory results (no re-fetch, no extra dependencies). Single-page reports include ClickSEO by Made to Click branding, audit date, filename or final URL, the three check results, suggested fixes, and (when a current preview exists) the plain proposed meta description and before/after results labeled **"Proposed fix — not applied"** (never presented as verified client approval). Multi-page crawl reports include the sanitized starting URL, page limit, attempts, audited/skipped/failed totals, skip reasons, explicit limited-crawl coverage messaging, audited page cards with checks/fixes, and failed pages in a separate section with error reasons. Credentials, query strings, and fragments are stripped from displayed report URLs (including URLs inside error messages); raw HTML, local file paths, controls, and server details are excluded. Stale reports clear on edits, failed audits, retries, or mode changes. Before sharing an exported PDF from Chrome, turn off **Headers and footers** in the print dialog so Chrome does not print the local dashboard address (`http://127.0.0.1:8765`) or extra chrome on each page.
- **Port 8765 already in use:** Check whether the dashboard is already running at `http://127.0.0.1:8765` (or another local process is using port `8765`) before starting another server.

## Tests

Run the full offline test suite:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

`tests/test_frontend.py` runs `node` directly using Node's built-in `assert`, `fs`, and `vm` modules (19 tests). If `node` is missing from `PATH`, those tests fail with `FileNotFoundError` rather than skipping.

## Continuous integration & release checklist

GitHub Actions (`.github/workflows/ci.yml`) is configured to run on pull requests targeting `main` and pushes to `main` with read-only repository permissions (`contents: read`), verifying both `python --version` and `node --version` before running the full offline `unittest` suite.

See [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) before cutting the first public release.

## Design principles

- Local-first, with no mandatory paid AI API.
- Read-only audits; previewed fixes never change files or websites automatically.
- Single-page audits do not crawl links; site audits are capped at `1–10` same-origin page attempts, with no unbounded crawling, form submission, or JavaScript execution.
- Explain findings clearly; never promise search rankings.

## Roadmap

- [x] Title, meta description, H1, canonical URL, and indexability signal checks
- [x] Local web dashboard and command-line interface sharing one audit engine
- [x] Single-page public URL audit in both the CLI (`--url`) and the dashboard
- [x] Limited multi-page same-origin site audit in both the CLI (`--site`, 1–10 pages) and the dashboard (**Website crawl**)
- [x] Broken internal link reporting (`HTTP 404`/`410` only) across `--site` CLI, dashboard, and multi-page PDF reports
- [x] Printable A4 reports for single-page and multi-page crawl audits
- [x] Automated tests and initial usage documentation
- [ ] Broader site crawling (beyond the 10-page limit)
- [ ] Sitemap and robots.txt generation
- [ ] Open Graph metadata and structured data generation
- [ ] Exportable audit reports with actionable recommendations

## Contributing

Ideas, bug reports and feature proposals are welcome through GitHub Issues.

## License

MIT — see [LICENSE](LICENSE).

## Maintained by

[Made to Click](https://github.com/madetoclick) · [Instagram](https://www.instagram.com/workwithmadetoclick/)
