# ClickSEO

**An open-source project by Made to Click.**

ClickSEO is a local-first toolkit for auditing local HTML files or a single public HTTP(S) page for basic technical SEO elements. It currently provides a command-line tool and a local web dashboard sharing one audit function (`clickseo.audit.audit_html`).

> **Project status:** Early development. Local UTF-8 HTML auditing (CLI and dashboard) and single-page public URL auditing (CLI only) for title, meta description, and H1 are implemented. Full-site crawling, automatic fixes, and production releases are not yet available.

## Requirements

- **Runtime:** Python (standard library only; no third-party packages required) and a web browser for the local dashboard.
- **Tests:** Python (`unittest`) and Node.js (`node` available on `PATH`) for the frontend regression tests in `tests/test_frontend.py` (no npm packages required). If `node` is not installed or not on `PATH`, those 6 tests fail with `FileNotFoundError` rather than being skipped.

Examples below use `.venv/bin/python`; minimum Python and Node.js versions are not yet specified.

## Quick start

On macOS/Linux, from the cloned repository root, create the virtual environment before running the commands below with `.venv/bin/python`:

```bash
python3 -m venv .venv
```

No package installs are needed for runtime.

## What it checks

The CLI accepts a local UTF-8 HTML file or a single public HTTP(S) URL via `--url`. The local dashboard accepts **local UTF-8 HTML files only**. Both run three read-only checks on server-returned or file-provided HTML **without executing JavaScript**:

1. **Title** (`missing_title`): non-empty `<title>` inside `<head>`.
2. **Meta description** (`missing_description`): `<meta>` inside `<head>` with `name="description"` (case-insensitive) and non-empty `content`.
3. **H1** (`missing_h1`): non-empty `<h1>` inside `<body>`.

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
Summary: 2 passed, 1 missing
```

Missing files, directories, permission errors, and invalid UTF-8 files print an error to `stderr` and exit with code `1`.

### Single-page URL audit (CLI only)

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

## Local dashboard

Start the dashboard server:

```bash
.venv/bin/python -m clickseo.dashboard
```

Open `http://127.0.0.1:8765` in your browser. The server binds only to `127.0.0.1:8765`.

- **Input limit:** 2 MiB per file (empty files, invalid UTF-8, and files over 2 MiB are rejected with clear errors).
- **Read-only inspection:** Selected HTML is sent as raw bytes to `POST /api/audit` and inspected as text only—never executed, rendered, or saved. Server-side file paths are not accepted.
- **Meta description preview:** When a meta description is missing, you can enter a proposed description and click **Preview fix**. The dashboard displays the escaped `<meta name="description" content="...">` tag and re-audits a temporary in-memory copy separately from the original audit. It never modifies or saves the original file.
- **Changed files on disk:** If a selected file changes on disk and cannot be read, the dashboard clears the previous result and prompts you to choose the file again before rerunning the audit.
- **Port 8765 already in use:** Check whether the dashboard is already running at `http://127.0.0.1:8765` (or another local process is using port `8765`) before starting another server.

## Tests

Run the full test suite:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

`tests/test_frontend.py` runs `node` directly using Node's built-in `assert`, `fs`, and `vm` modules. If `node` is missing from `PATH`, those tests fail with `FileNotFoundError`.

## Design principles

- Local-first, with no mandatory paid AI API.
- Read-only audits; previewed fixes never change files or websites automatically.
- No link crawling, form submission, or JavaScript execution.
- Explain findings clearly; never promise search rankings.

## Roadmap

- [x] Title, meta description, and H1 checks for local UTF-8 HTML files
- [x] Local web dashboard (local files) and command-line interface sharing one audit engine
- [x] Single-page public URL audit in the CLI (`--url`)
- [x] Automated tests and initial usage documentation
- [ ] Multi-page site crawling and page discovery
- [ ] Canonical and indexability checks
- [ ] Broken link detection
- [ ] Sitemap and robots.txt generation
- [ ] Open Graph metadata and structured data generation
- [ ] Exportable audit reports with actionable recommendations

## Contributing

Ideas, bug reports and feature proposals are welcome through GitHub Issues.

## License

MIT — see [LICENSE](LICENSE).

## Maintained by

[Made to Click](https://github.com/madetoclick) · [Instagram](https://www.instagram.com/workwithmadetoclick/)
