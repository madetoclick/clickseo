# First Public Release Checklist

Use this checklist before tagging or publishing ClickSEO's first public release.

## Scope & honest limitations (verify docs and UI match)

- [ ] **10-attempt crawl limit:** Documented clearly across CLI, dashboard, and README (`--max-pages 1–10`, default `10`; failed attempts count toward the limit; pending queue capped at 100 URLs).
- [ ] **Partial coverage:** Limited same-origin crawls are never presented as complete website audits. Skipped, failed, and queued-but-unvisited pages are reported honestly. Broken internal link tracking bounds (`200` targets, `50` sources per target) disclose any truncation.
- [ ] **Server-returned HTML only:** JavaScript is not executed; canonical targets are never fetched; indexing is never inferred from `robots.txt`; indexability checks say **"No noindex detected"**, never "Indexed".
- [ ] **Broken internal links:** Only observed structured HTTP `404` / `410` responses on linked same-origin targets are reported; failed start URLs alone, `403`, `5xx`, timeouts, TLS errors, blocked redirects, skipped links, and unvisited links stay separate.
- [ ] **Read-only behavior & approvals:** Original files and websites are never modified. Approval-gated `-fixed.html` downloads stay restricted to uploaded HTML files and note that confirmation is self-confirmation only.

## PDF sharing check

- [ ] **Chrome PDF tip:** Before sharing an exported PDF from Chrome, turn off **Headers and footers** in the print dialog so Chrome does not print the local dashboard address (`http://127.0.0.1:8765`) or extra browser chrome on each page.
- [ ] Confirm displayed URLs and error messages mask credentials, query strings, and fragments in both visible dashboard results and exported PDFs.

## Verification before release

- [ ] Fresh-clone setup works in a clean virtual environment with no third-party installs.
- [ ] Run `.venv/bin/python -m unittest discover -s tests -v` and verify:
  - All tests pass with **0 skipped**.
  - `tests/test_frontend.py` runs under Node.js (missing `node` fails instead of skipping).
  - Tests remain completely offline (no live requests).
- [ ] Run `git diff --check` with no whitespace or conflict errors.
- [ ] Smoke-test the CLI demo: `.venv/bin/python -m clickseo examples/demo.html`.
- [ ] Smoke-test the local dashboard at `http://127.0.0.1:8765` (loopback-only binding, desktop/mobile layout, print preview).
- [ ] Confirm GitHub Actions CI (`.github/workflows/ci.yml`) actually runs and passes on the release pull request and `main` (do not claim CI passed until it runs).

## Repository checks

- [ ] `README.md` accurately separates runtime vs. test requirements and documents only substantiated versions/platforms.
- [ ] `LICENSE` (MIT) and attribution (`ClickSEO by Made to Click`) are intact.
- [ ] No temporary files, secrets, local paths, or unreviewed changes are committed.
- [ ] Release notes explicitly mention early-development status, the 10-attempt crawl limit, partial coverage, and server-returned HTML only.
