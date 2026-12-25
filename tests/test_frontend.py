import subprocess
import unittest
from pathlib import Path

APP_JS = Path(__file__).resolve().parent.parent / "clickseo" / "static" / "app.js"

NODE_HARNESS = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const appCode = fs.readFileSync(process.argv[1], "utf8");

function makeElement(id) {
  const listeners = new Map();
  const attributes = new Map();
  let text = "";
  const el = {
    id,
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    get textContent() {
      return text;
    },
    set textContent(next) {
      text = String(next ?? "");
      this.children = [];
    },
    className: "",
    tabIndex: 0,
    href: "",
    download: "",
    files: [],
    children: [],
    focused: false,
    clicked: false,
    removed: false,
    addEventListener(type, fn) {
      listeners.set(type, fn);
    },
    setAttribute(name, value) {
      attributes.set(name, value);
    },
    getAttribute(name) {
      return attributes.get(name);
    },
    focus() {
      this.focused = true;
    },
    click() {
      this.clicked = true;
    },
    remove() {
      this.removed = true;
    },
    appendChild(node) {
      this.children.push(node);
    },
    async dispatch(type, event = { preventDefault() {} }) {
      const fn = listeners.get(type);
      if (fn) {
        await fn(event);
      }
    },
    append(...nodes) {
      this.children.push(...nodes);
      text = this.children
        .map((n) => (typeof n === "string" ? n : n.textContent || ""))
        .join(" ");
    },
  };
  return el;
}

function createHarness(fetchImpl) {
  const ids = [
    "mode-file-btn",
    "mode-url-btn",
    "mode-site-btn",
    "mode-description",
    "file-panel",
    "url-panel",
    "site-panel",
    "audit-form",
    "html-file",
    "url-input",
    "site-url-input",
    "site-max-pages-input",
    "selected-file-label",
    "run-audit-btn",
    "crawl-status-banner",
    "error-banner",
    "site-results-section",
    "site-result-url",
    "site-result-meta",
    "site-result-counts",
    "site-skipped-summary",
    "site-coverage-banner",
    "site-broken-links-section",
    "site-broken-links-count",
    "site-broken-links-empty",
    "site-broken-links-note",
    "site-broken-links-list",
    "site-result-pages",
    "site-print-report-btn",
    "results-section",
    "result-filename",
    "result-meta",
    "result-counts",
    "result-checks",
    "preview-section",
    "preview-unavailable-note",
    "preview-form",
    "description-input",
    "description-length",
    "preview-fix-btn",
    "preview-error-banner",
    "preview-output",
    "preview-counts",
    "preview-meta-tag",
    "preview-checks",
    "download-section",
    "download-unavailable-note",
    "download-controls",
    "download-remaining-issues",
    "approval-checkbox",
    "download-fixed-btn",
    "print-report-btn",
    "print-report",
    "report-title",
    "report-scope",
    "report-date",
    "report-source",
    "report-target-label",
    "report-target",
    "report-redirect-row",
    "report-redirects",
    "report-limit-row",
    "report-limit",
    "report-attempts-row",
    "report-attempts",
    "report-delay-row",
    "report-delay",
    "report-summary",
    "report-skipped-row",
    "report-skipped",
    "report-site-coverage",
    "report-checks-section",
    "report-checks",
    "report-site-broken-section",
    "report-site-broken-heading",
    "report-site-broken-empty",
    "report-site-broken-note",
    "report-site-broken-list",
    "report-site-audited-section",
    "report-site-audited-heading",
    "report-site-audited-list",
    "report-site-failed-section",
    "report-site-failed-heading",
    "report-site-failed-list",
    "report-preview-section",
    "report-proposed-description",
    "report-before-summary",
    "report-before-checks",
    "report-after-summary",
    "report-after-checks",
  ];
  const createdLinks = [];
  const createdBlobs = [];
  const revokedUrls = [];
  let printCalls = 0;
  const elements = Object.fromEntries(ids.map((id) => [id, makeElement(id)]));
  elements["file-panel"].hidden = false;
  elements["url-panel"].hidden = true;
  elements["site-panel"].hidden = true;
  elements["site-max-pages-input"].value = "10";
  elements["crawl-status-banner"].hidden = true;
  elements["site-results-section"].hidden = true;
  elements["site-result-meta"].hidden = true;
  elements["site-skipped-summary"].hidden = true;
  elements["site-coverage-banner"].hidden = true;
  elements["site-broken-links-section"].hidden = true;
  elements["site-broken-links-empty"].hidden = true;
  elements["site-broken-links-note"].hidden = true;
  elements["results-section"].hidden = true;
  elements["result-meta"].hidden = true;
  elements["preview-section"].hidden = true;
  elements["preview-unavailable-note"].hidden = true;
  elements["preview-form"].hidden = false;
  elements["preview-output"].hidden = true;
  elements["download-section"].hidden = true;
  elements["download-unavailable-note"].hidden = true;
  elements["download-controls"].hidden = true;
  elements["download-remaining-issues"].hidden = true;
  elements["download-fixed-btn"].disabled = true;
  elements["print-report-btn"].hidden = true;
  elements["print-report-btn"].disabled = true;
  elements["site-print-report-btn"].hidden = true;
  elements["site-print-report-btn"].disabled = true;
  elements["print-report"].hidden = true;
  elements["report-redirect-row"].hidden = true;
  elements["report-limit-row"].hidden = true;
  elements["report-attempts-row"].hidden = true;
  elements["report-delay-row"].hidden = true;
  elements["report-skipped-row"].hidden = true;
  elements["report-site-coverage"].hidden = true;
  elements["report-site-broken-section"].hidden = true;
  elements["report-site-broken-empty"].hidden = true;
  elements["report-site-broken-note"].hidden = true;
  elements["report-site-audited-section"].hidden = true;
  elements["report-site-failed-section"].hidden = true;
  elements["report-preview-section"].hidden = true;
  elements["error-banner"].hidden = true;
  elements["preview-error-banner"].hidden = true;

  const context = {
    document: {
      body: makeElement("body"),
      getElementById(id) {
        return elements[id];
      },
      createElement(tag) {
        const el = makeElement(tag);
        if (tag === "a") {
          createdLinks.push(el);
        }
        return el;
      },
    },
    window: {
      print() {
        printCalls += 1;
      },
      addEventListener() {},
    },
    fetch: fetchImpl,
    AbortController,
    TextDecoder,
    TextEncoder,
    Blob: class FakeBlob {
      constructor(parts, opts) {
        this.parts = parts;
        this.type = opts && opts.type;
        createdBlobs.push(this);
      }
    },
    URL: Object.assign(URL, {
      createObjectURL() {
        return "blob:clickseo-test";
      },
      revokeObjectURL(url) {
        revokedUrls.push(url);
      },
    }),
    encodeURIComponent,
    DOMException,
    Uint8Array,
    setTimeout(fn) {
      fn();
    },
  };
  vm.createContext(context);
  vm.runInContext(appCode, context);
  return { elements, createdLinks, createdBlobs, revokedUrls, getPrintCalls: () => printCalls };
}

function makeFile(name, text, arrayBufferImpl) {
  const bytes = Buffer.from(text, "utf8");
  return {
    name,
    size: bytes.length,
    arrayBuffer:
      arrayBufferImpl ||
      (async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength)),
  };
}

function reportResponse(filename, passed, missing, checks) {
  return {
    ok: true,
    async json() {
      return { filename, passed, missing, total: 3, checks };
    },
  };
}

function errorResponse(status, message) {
  return {
    ok: false,
    status,
    async json() {
      return { error: message };
    },
  };
}

const THREE_PASSED = [
  { code: "missing_title", label: "Title", status: "PASS", fix: null },
  { code: "missing_description", label: "Meta description", status: "PASS", fix: null },
  { code: "missing_h1", label: "H1", status: "PASS", fix: null },
];

const TWO_PASSED = [
  { code: "missing_title", label: "Title", status: "PASS", fix: null },
  {
    code: "missing_description",
    label: "Meta description",
    status: "MISSING",
    fix: "Add a meta description.",
  },
  { code: "missing_h1", label: "H1", status: "PASS", fix: null },
];

async function run() {
  const scenario = process.argv[2];

  if (scenario === "changed_file_read_error_and_retry") {
    let fetchCalls = 0;
    const { elements } = createHarness(async () => {
      fetchCalls += 1;
      if (fetchCalls === 1) {
        return reportResponse("demo.html", 3, 0, THREE_PASSED);
      }
      return reportResponse("demo.html", 2, 1, TWO_PASSED);
    });

    // 1. Initial audit passes all 3 checks.
    elements["html-file"].value = "C:\\fakepath\\demo.html";
    elements["html-file"].files = [
      makeFile("demo.html", "<html><head><title>T</title><meta name='description' content='D'></head><body><h1>H</h1></body></html>"),
    ];
    await elements["html-file"].dispatch("change");
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["results-section"].hidden, false);
    assert.match(elements["result-counts"].textContent, /3 passed/);
    assert.equal(fetchCalls, 1);

    // 2. Same file becomes unreadable (NotReadableError) without reselecting.
    elements["html-file"].files = [
      makeFile("demo.html", "ignored", async () => {
        throw new DOMException("File changed on disk", "NotReadableError");
      }),
    ];
    await elements["audit-form"].dispatch("submit");

    assert.equal(fetchCalls, 1, "fetch must not be called when file read fails");
    assert.equal(elements["error-banner"].hidden, false);
    assert.equal(
      elements["error-banner"].textContent,
      "This file may have changed. Choose it again, then run the audit."
    );
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["result-filename"].textContent, "");
    assert.equal(elements["result-counts"].textContent, "");
    assert.equal(elements["preview-section"].hidden, true);
    assert.equal(elements["preview-fix-btn"].disabled, true);
    assert.equal(elements["html-file"].value, "", "file input cleared so same file can be reselected");
    assert.equal(elements["selected-file-label"].textContent, "No file selected");

    // Attempting to submit preview must fail because cached HTML was cleared.
    await elements["preview-form"].dispatch("submit");
    assert.equal(elements["preview-output"].hidden, true);
    assert.match(elements["preview-error-banner"].textContent, /Run an audit/);

    // 3. Reselecting the same filename succeeds with updated content (2 passed, 1 missing).
    elements["html-file"].value = "C:\\fakepath\\demo.html";
    elements["html-file"].files = [
      makeFile("demo.html", "<html><head><title>T</title></head><body><h1>H</h1></body></html>"),
    ];
    await elements["html-file"].dispatch("change");
    assert.equal(elements["selected-file-label"].textContent, "demo.html");
    assert.equal(elements["error-banner"].hidden, true);

    await elements["audit-form"].dispatch("submit");
    assert.equal(fetchCalls, 2);
    assert.equal(elements["results-section"].hidden, false);
    assert.match(elements["result-counts"].textContent, /2 passed/);
    assert.match(elements["result-counts"].textContent, /1 missing/);
    assert.equal(elements["preview-section"].hidden, false);
    return;
  }

  if (scenario === "generic_file_read_error") {
    const { elements } = createHarness(async () => {
      throw new Error("fetch should not be called");
    });
    elements["html-file"].value = "C:\\fakepath\\demo.html";
    elements["html-file"].files = [
      makeFile("demo.html", "x", async () => {
        throw new Error("unexpected read failure");
      }),
    ];
    await elements["audit-form"].dispatch("submit");
    assert.equal(
      elements["error-banner"].textContent,
      "Could not read this file. Choose it again, then run the audit."
    );
    assert.equal(elements["html-file"].value, "");
    assert.equal(elements["results-section"].hidden, true);
    return;
  }

  if (scenario === "network_failure_clears_stale_results") {
    let calls = 0;
    const { elements } = createHarness(async () => {
      calls += 1;
      if (calls === 1) {
        return reportResponse("demo.html", 2, 1, TWO_PASSED);
      }
      throw new TypeError("Failed to fetch");
    });

    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html></html>")];
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["results-section"].hidden, false);
    assert.equal(elements["preview-section"].hidden, false);

    // Network failure on second audit must clear report, preview, and cached HTML
    // while keeping the readable file selected for retry.
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["error-banner"].textContent, "Could not reach the local ClickSEO server.");
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["preview-section"].hidden, true);
    assert.equal(elements["preview-output"].hidden, true);
    assert.equal(elements["html-file"].value, "demo.html");

    await elements["preview-form"].dispatch("submit");
    assert.equal(elements["preview-output"].hidden, true);
    assert.match(elements["preview-error-banner"].textContent, /Run an audit/);
    return;
  }

  if (scenario === "api_error_clears_stale_results") {
    let calls = 0;
    const { elements } = createHarness(async () => {
      calls += 1;
      if (calls === 1) {
        return reportResponse("demo.html", 3, 0, THREE_PASSED);
      }
      return errorResponse(400, "File is not valid UTF-8.");
    });

    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html></html>")];
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["results-section"].hidden, false);

    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["error-banner"].textContent, "File is not valid UTF-8.");
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["preview-section"].hidden, true);
    return;
  }

  if (scenario === "stale_audit_response_ignored") {
    const resolvers = [];
    const signals = [];
    const fetchStarted = [];
    const { elements } = createHarness((_url, opts) => {
      signals.push(opts.signal);
      const notify = fetchStarted.shift();
      if (notify) notify();
      return new Promise((resolve) => {
        resolvers.push(resolve);
      });
    });

    // Start audit 1 (slow) and wait until its fetch is actually in flight.
    const firstFetchStarted = new Promise((r) => fetchStarted.push(r));
    elements["html-file"].value = "old.html";
    elements["html-file"].files = [makeFile("old.html", "<html>old</html>")];
    const first = elements["audit-form"].dispatch("submit");
    await firstFetchStarted;

    // Start audit 2 (faster) and wait until its fetch is actually in flight.
    const secondFetchStarted = new Promise((r) => fetchStarted.push(r));
    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html>new</html>")];
    const second = elements["audit-form"].dispatch("submit");
    await secondFetchStarted;

    assert.equal(signals.length, 2);
    assert.equal(signals[0].aborted, true, "older audit request should be aborted");
    assert.equal(signals[1].aborted, false);

    // Resolve newer request first
    resolvers[1](reportResponse("demo.html", 2, 1, TWO_PASSED));
    await second;
    assert.equal(elements["result-filename"].textContent, "demo.html");
    assert.match(elements["result-counts"].textContent, /2 passed/);

    // Now resolve older request late; it must NOT overwrite newer result.
    resolvers[0](reportResponse("old.html", 3, 0, THREE_PASSED));
    await first;
    assert.equal(elements["result-filename"].textContent, "demo.html");
    assert.match(elements["result-counts"].textContent, /2 passed/);
    assert.equal(elements["run-audit-btn"].disabled, false);
    assert.equal(elements["run-audit-btn"].textContent, "Run audit");
    return;
  }

  if (scenario === "stale_file_read_never_fetches") {
    let fetchCalls = 0;
    let resolveFirstRead;
    const { elements } = createHarness(async () => {
      fetchCalls += 1;
      return reportResponse("new.html", 2, 1, TWO_PASSED);
    });

    elements["html-file"].files = [
      makeFile("old.html", "old", () => new Promise((r) => { resolveFirstRead = r; })),
    ];
    const first = elements["audit-form"].dispatch("submit");

    elements["html-file"].files = [makeFile("new.html", "<html>new</html>")];
    const second = elements["audit-form"].dispatch("submit");
    await second;

    resolveFirstRead(Buffer.from("old").buffer);
    await first;

    assert.equal(fetchCalls, 1, "superseded file read must not trigger fetch");
    assert.equal(elements["result-filename"].textContent, "new.html");
    return;
  }

  if (scenario === "url_audit_and_preview_without_second_fetch") {
    const calls = [];
    const fetchedHtml = "<!doctype html><html><head><title>URL</title></head><body><h1>Hi</h1></body></html>";
    const { elements } = createHarness(async (url, opts) => {
      calls.push({ url, body: opts.body });
      if (url === "/api/audit-url") {
        return {
          ok: true,
          async json() {
            return {
              source: "url",
              filename: "https://example.com/final",
              final_url: "https://example.com/final",
              redirects: 2,
              passed: 2,
              missing: 1,
              total: 3,
              checks: TWO_PASSED,
              html: fetchedHtml,
            };
          },
        };
      }
      if (url === "/api/preview-fix") {
        return {
          ok: true,
          async json() {
            return {
              meta_tag: '<meta name="description" content="Sample">',
              report: { filename: "https://example.com/final", passed: 3, missing: 0, total: 3, checks: THREE_PASSED },
            };
          },
        };
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    // Switch to URL mode and verify copy + tab state.
    await elements["mode-url-btn"].dispatch("click");
    assert.equal(elements["mode-url-btn"].getAttribute("aria-selected"), "true");
    assert.equal(elements["mode-file-btn"].getAttribute("aria-selected"), "false");
    assert.equal(elements["file-panel"].hidden, true);
    assert.equal(elements["url-panel"].hidden, false);
    assert.match(
      elements["mode-description"].textContent,
      /Checks one page's HTML/
    );
    assert.match(
      elements["mode-description"].textContent,
      /JavaScript is not run/
    );

    // Run URL audit.
    elements["url-input"].value = "https://example.com/start";
    await elements["audit-form"].dispatch("submit");

    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/audit-url");
    assert.equal(elements["result-filename"].textContent, "https://example.com/final");
    assert.match(elements["result-meta"].textContent, /2 redirects/);
    assert.match(elements["result-counts"].textContent, /2 passed/);
    assert.equal(elements["preview-section"].hidden, false);
    assert.equal(elements["preview-unavailable-note"].hidden, true);
    assert.equal(elements["preview-form"].hidden, false);

    // Preview fix reuses the exact fetched HTML and does NOT fetch /api/audit-url again.
    elements["description-input"].value = "Sample";
    await elements["description-input"].dispatch("input");
    assert.equal(elements["preview-fix-btn"].disabled, false);
    await elements["preview-form"].dispatch("submit");

    assert.equal(calls.length, 2);
    assert.equal(calls[1].url, "/api/preview-fix");
    assert.equal(JSON.parse(calls[1].body).html, fetchedHtml);
    assert.equal(elements["preview-output"].hidden, false);
    assert.match(elements["preview-counts"].textContent, /3 passed/);
    assert.equal(elements["download-section"].hidden, false);
    assert.equal(elements["download-controls"].hidden, true);
    assert.equal(elements["download-unavailable-note"].hidden, false);
    assert.match(elements["download-unavailable-note"].textContent, /preview-only/i);
    assert.equal(elements["download-fixed-btn"].disabled, true);

    // Editing URL input clears old results, preview, and cached HTML immediately.
    elements["url-input"].value = "https://example.com/other";
    await elements["url-input"].dispatch("input");
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["preview-section"].hidden, true);
    assert.equal(elements["preview-output"].hidden, true);
    assert.equal(elements["preview-fix-btn"].disabled, true);
    return;
  }

  if (scenario === "url_audit_without_html_explains_preview_unavailable") {
    const { elements } = createHarness(async () => ({
      ok: true,
      async json() {
        return {
          source: "url",
          filename: "https://example.com/",
          final_url: "https://example.com/",
          redirects: 0,
          passed: 2,
          missing: 1,
          total: 3,
          checks: TWO_PASSED,
        };
      },
    }));

    await elements["mode-url-btn"].dispatch("click");
    elements["url-input"].value = "https://example.com/";
    await elements["audit-form"].dispatch("submit");

    assert.equal(elements["results-section"].hidden, false);
    assert.match(elements["result-counts"].textContent, /2 passed/);
    assert.equal(elements["preview-section"].hidden, false);
    assert.equal(elements["preview-unavailable-note"].hidden, false);
    assert.match(elements["preview-unavailable-note"].textContent, /unavailable/i);
    assert.equal(elements["preview-form"].hidden, true);
    return;
  }

  if (scenario === "mode_switch_clears_state_and_ignores_stale_url_response") {
    let resolveUrlAudit;
    let urlSignal;
    const { elements } = createHarness((url, opts) => {
      if (url === "/api/audit-url") {
        urlSignal = opts.signal;
        return new Promise((resolve) => {
          resolveUrlAudit = resolve;
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    await elements["mode-url-btn"].dispatch("click");
    elements["url-input"].value = "https://example.com/";
    const pending = elements["audit-form"].dispatch("submit");
    assert.equal(elements["run-audit-btn"].disabled, true);

    // Switch back to file mode via ArrowLeft while URL request is in flight.
    await elements["mode-url-btn"].dispatch("keydown", {
      key: "ArrowLeft",
      preventDefault() {},
    });
    assert.equal(elements["mode-file-btn"].getAttribute("aria-selected"), "true");
    assert.equal(elements["mode-file-btn"].focused, true);
    assert.equal(urlSignal.aborted, true);
    assert.equal(elements["run-audit-btn"].disabled, false);

    // Late URL response must NOT show stale URL results in file mode.
    resolveUrlAudit({
      ok: true,
      async json() {
        return {
          source: "url",
          filename: "https://example.com/",
          final_url: "https://example.com/",
          redirects: 0,
          passed: 3,
          missing: 0,
          total: 3,
          checks: THREE_PASSED,
        };
      },
    });
    await pending;
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["result-filename"].textContent, "");
    return;
  }

  if (scenario === "approval_gated_download_exact_content_and_remaining_issues") {
    const exactFixedHtml =
      '<!doctype html><html><head>\n  <meta name="description" content="Fixed summary">\n  <title>T</title>\n</head><body><p>No H1</p></body></html>';
    const twoPassedMissingH1 = [
      { code: "missing_title", label: "Title", status: "PASS", fix: null },
      { code: "missing_description", label: "Meta description", status: "PASS", fix: null },
      { code: "missing_h1", label: "H1", status: "MISSING", fix: "Add H1." },
    ];
    const { elements, createdLinks, createdBlobs, revokedUrls } = createHarness(async (url) => {
      if (url === "/api/audit") {
        return reportResponse("demo.html", 1, 2, [
          { code: "missing_title", label: "Title", status: "PASS", fix: null },
          { code: "missing_description", label: "Meta description", status: "MISSING", fix: "Add desc." },
          { code: "missing_h1", label: "H1", status: "MISSING", fix: "Add H1." },
        ]);
      }
      if (url === "/api/preview-fix") {
        return {
          ok: true,
          async json() {
            return {
              meta_tag: '<meta name="description" content="Fixed summary">',
              report: { filename: "demo.html", passed: 2, missing: 1, total: 3, checks: twoPassedMissingH1 },
              downloadable: true,
              download_filename: "demo-fixed.html",
              fixed_html: exactFixedHtml,
            };
          },
        };
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html><head><title>T</title></head><body><p>No H1</p></body></html>")];
    await elements["audit-form"].dispatch("submit");

    elements["description-input"].value = "Fixed summary";
    await elements["description-input"].dispatch("input");
    await elements["preview-form"].dispatch("submit");

    assert.equal(elements["download-section"].hidden, false);
    assert.equal(elements["download-controls"].hidden, false);
    assert.equal(elements["approval-checkbox"].checked, false);
    assert.equal(elements["download-fixed-btn"].disabled, true);
    assert.equal(elements["download-remaining-issues"].hidden, false);
    assert.match(elements["download-remaining-issues"].textContent, /H1/);

    // Cannot download before self-confirmation.
    await elements["download-fixed-btn"].dispatch("click");
    assert.equal(createdLinks.length, 0);

    // Check confirmation -> button enables and downloads exact fixed_html bytes.
    elements["approval-checkbox"].checked = true;
    await elements["approval-checkbox"].dispatch("change");
    assert.equal(elements["download-fixed-btn"].disabled, false);

    await elements["download-fixed-btn"].dispatch("click");
    assert.equal(createdLinks.length, 1);
    assert.equal(createdLinks[0].download, "demo-fixed.html");
    assert.equal(createdLinks[0].clicked, true);
    assert.equal(createdLinks[0].removed, true);
    assert.equal(revokedUrls.length, 1);
    const downloaded = new TextDecoder("utf-8", { fatal: true }).decode(createdBlobs[0].parts[0]);
    assert.equal(downloaded, exactFixedHtml);

    // Editing description clears approval and invalidates download immediately.
    elements["description-input"].value = "Changed summary";
    await elements["description-input"].dispatch("input");
    assert.equal(elements["approval-checkbox"].checked, false);
    assert.equal(elements["download-fixed-btn"].disabled, true);
    assert.equal(elements["download-section"].hidden, true);
    await elements["download-fixed-btn"].dispatch("click");
    assert.equal(createdLinks.length, 1, "no download allowed after invalidation");
    return;
  }

  if (scenario === "stale_preview_cannot_restore_approved_download") {
    const resolvers = [];
    const signals = [];
    const { elements, createdLinks } = createHarness((url, opts) => {
      if (url === "/api/audit") {
        return reportResponse("demo.html", 2, 1, TWO_PASSED);
      }
      if (url === "/api/preview-fix") {
        signals.push(opts.signal);
        return new Promise((resolve) => resolvers.push(resolve));
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html><head><title>T</title></head><body><h1>H</h1></body></html>")];
    await elements["audit-form"].dispatch("submit");

    // Start preview 1 (will succeed late).
    elements["description-input"].value = "First";
    await elements["description-input"].dispatch("input");
    const first = elements["preview-form"].dispatch("submit");

    // Edit description -> aborts/invalidates preview 1.
    elements["description-input"].value = "Second";
    await elements["description-input"].dispatch("input");
    assert.equal(signals[0].aborted, true);

    // Resolve stale preview 1 -> must NOT show download controls or enable download.
    resolvers[0]({
      ok: true,
      async json() {
        return {
          meta_tag: '<meta name="description" content="First">',
          report: { filename: "demo.html", passed: 3, missing: 0, total: 3, checks: THREE_PASSED },
          downloadable: true,
          download_filename: "demo-fixed.html",
          fixed_html: "<html>stale</html>",
        };
      },
    });
    await first;

    assert.equal(elements["preview-output"].hidden, true);
    assert.equal(elements["download-section"].hidden, true);
    assert.equal(elements["download-fixed-btn"].disabled, true);
    await elements["download-fixed-btn"].dispatch("click");
    assert.equal(createdLinks.length, 0);
    return;
  }

  if (scenario === "print_report_url_sanitizes_and_clears_stale_state") {
    let fetchCalls = 0;
    const { elements, getPrintCalls } = createHarness(async (url) => {
      fetchCalls += 1;
      if (url === "/api/audit-url") {
        return {
          ok: true,
          async json() {
            return {
              source: "url",
              filename: "https://user:pass@example.com/landing?token=secret&utm=1#section",
              final_url: "https://user:pass@example.com/landing?token=secret&utm=1#section",
              redirects: 1,
              passed: 2,
              missing: 1,
              total: 3,
              checks: TWO_PASSED,
              html: "<html><head><title>URL</title></head><body><h1>H</h1></body></html>",
            };
          },
        };
      }
      if (url === "/api/preview-fix") {
        return {
          ok: true,
          async json() {
            return {
              meta_tag: '<meta name="description" content="Client &lt;b&gt;summary&lt;/b&gt;">',
              report: { filename: "landing", passed: 3, missing: 0, total: 3, checks: THREE_PASSED },
              downloadable: false,
              download_reason: "Website URL mode is preview-only.",
            };
          },
        };
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    // Initially hidden and disabled.
    assert.equal(elements["print-report-btn"].hidden, true);
    assert.equal(elements["print-report-btn"].disabled, true);
    assert.equal(elements["print-report"].hidden, true);

    await elements["mode-url-btn"].dispatch("click");
    elements["url-input"].value = "https://example.com/start?ref=123";
    await elements["audit-form"].dispatch("submit");

    assert.equal(fetchCalls, 1);
    assert.equal(elements["print-report-btn"].hidden, false);
    assert.equal(elements["print-report-btn"].disabled, false);
    assert.equal(elements["print-report"].hidden, false);
    assert.match(elements["report-date"].textContent, /^\d{4}-\d{2}-\d{2}$/);
    assert.equal(elements["report-source"].textContent, "Website URL");
    assert.equal(elements["report-target-label"].textContent, "Final URL");
    assert.equal(elements["report-target"].textContent, "https://example.com/landing");
    assert.equal(elements["report-redirect-row"].hidden, false);
    assert.match(elements["report-redirects"].textContent, /1 redirect/);
    assert.equal(elements["report-summary"].textContent, "2 passed, 1 missing");
    assert.equal(elements["report-preview-section"].hidden, true);

    // Preview adds proposed description + before/after section (plain text, not raw HTML).
    elements["description-input"].value = "Client <b>summary</b>";
    await elements["description-input"].dispatch("input");
    await elements["preview-form"].dispatch("submit");
    assert.equal(fetchCalls, 2);
    assert.equal(elements["report-preview-section"].hidden, false);
    assert.equal(elements["report-proposed-description"].textContent, "Client <b>summary</b>");
    assert.equal(elements["report-before-summary"].textContent, "2 passed, 1 missing");
    assert.equal(elements["report-after-summary"].textContent, "3 passed, 0 missing");

    // Clicking Print / Save as PDF triggers window.print() WITHOUT fetching again.
    await elements["print-report-btn"].dispatch("click");
    assert.equal(getPrintCalls(), 1);
    assert.equal(fetchCalls, 2, "printing must not re-fetch");

    // Editing description removes stale preview from report immediately while keeping original report.
    elements["description-input"].value = "Updated";
    await elements["description-input"].dispatch("input");
    assert.equal(elements["print-report"].hidden, false);
    assert.equal(elements["report-preview-section"].hidden, true);
    assert.equal(elements["report-proposed-description"].textContent, "");

    // Switching modes hides report and disables Print / Save as PDF.
    await elements["mode-file-btn"].dispatch("click");
    assert.equal(elements["print-report"].hidden, true);
    assert.equal(elements["print-report-btn"].hidden, true);
    assert.equal(elements["print-report-btn"].disabled, true);
    return;
  }

  if (scenario === "print_report_file_strips_local_path_and_hides_on_failure") {
    let calls = 0;
    const { elements } = createHarness(async () => {
      calls += 1;
      if (calls === 1) {
        return reportResponse("/Users/alice/private/demo.html", 2, 1, TWO_PASSED);
      }
      return errorResponse(400, "File is not valid UTF-8.");
    });

    elements["html-file"].value = "demo.html";
    elements["html-file"].files = [makeFile("demo.html", "<html><head><title>T</title></head><body><h1>H</h1></body></html>")];
    await elements["audit-form"].dispatch("submit");

    assert.equal(elements["print-report"].hidden, false);
    assert.equal(elements["report-source"].textContent, "Local HTML file");
    assert.equal(elements["report-target-label"].textContent, "File");
    assert.equal(elements["report-target"].textContent, "demo.html");
    assert.equal(elements["report-redirect-row"].hidden, true);

    // Failed audit hides stale report immediately.
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["print-report"].hidden, true);
    assert.equal(elements["print-report-btn"].hidden, true);
    return;
  }

  if (scenario === "site_crawl_renders_results_and_hides_single_page_controls") {
    const calls = [];
    const { elements } = createHarness(async (url, opts) => {
      calls.push({ url, body: JSON.parse(opts.body) });
      return {
        ok: true,
        async json() {
          return {
            source: "site",
            start_url: "https://example.com/",
            max_pages: 4,
            attempts: 3,
            audited: 2,
            skipped: 2,
            failed: 1,
            queued_remaining: 1,
            crawl_delay: 1.5,
            robots_status: 200,
            skipped_reasons: [
              { reason: "external_origin", label: "external origin", count: 1 },
              { reason: "non_html_file", label: "non-HTML file", count: 1 },
            ],
            coverage_partial: true,
            coverage_message: "Partial coverage — stopped at the 4-page limit with 1 queued page(s) not visited.",
            pages: [
              {
                url: "https://example.com/",
                status: "audited",
                error: null,
                checks: THREE_PASSED,
              },
              {
                url: "https://example.com/missing",
                status: "failed",
                error: "Request failed with HTTP 404 Not Found.",
                checks: [],
              },
              {
                url: "https://example.com/about",
                status: "audited",
                error: null,
                checks: TWO_PASSED,
              },
            ],
          };
        },
      };
    });

    // Keyboard cycle across all 3 tabs: file -> url -> site -> file.
    await elements["mode-file-btn"].dispatch("keydown", { key: "ArrowRight", preventDefault() {} });
    assert.equal(elements["mode-url-btn"].getAttribute("aria-selected"), "true");
    await elements["mode-url-btn"].dispatch("keydown", { key: "ArrowRight", preventDefault() {} });
    assert.equal(elements["mode-site-btn"].getAttribute("aria-selected"), "true");
    assert.equal(elements["site-panel"].hidden, false);
    assert.equal(elements["file-panel"].hidden, true);
    assert.equal(elements["url-panel"].hidden, true);
    assert.match(elements["mode-description"].textContent, /same origin/i);
    assert.match(elements["mode-description"].textContent, /not the entire site/i);
    assert.match(elements["mode-description"].textContent, /may not stop/i);

    elements["site-url-input"].value = "https://example.com/";
    elements["site-max-pages-input"].value = "4";
    await elements["audit-form"].dispatch("submit");

    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/audit-site");
    assert.deepEqual(calls[0].body, { url: "https://example.com/", max_pages: 4 });
    assert.equal(elements["site-results-section"].hidden, false);
    assert.equal(elements["results-section"].hidden, true);
    assert.equal(elements["preview-section"].hidden, true);
    assert.equal(elements["print-report-btn"].hidden, true);
    assert.equal(elements["site-print-report-btn"].hidden, false);
    assert.equal(elements["site-print-report-btn"].disabled, false);
    assert.equal(elements["print-report"].hidden, false);
    assert.equal(elements["report-title"].textContent, "Multi-Page SEO Audit Report");
    assert.equal(elements["report-checks-section"].hidden, true);
    assert.equal(elements["report-preview-section"].hidden, true);
    assert.equal(elements["report-site-audited-section"].hidden, false);
    assert.equal(elements["report-site-failed-section"].hidden, false);
    assert.match(elements["site-result-counts"].textContent, /2 audited/);
    assert.match(elements["site-result-counts"].textContent, /2 skipped/);
    assert.match(elements["site-result-counts"].textContent, /1 failed/);
    assert.match(elements["site-result-counts"].textContent, /3\/4 attempts/);
    assert.match(elements["site-skipped-summary"].textContent, /1 external origin/);
    assert.match(elements["site-coverage-banner"].textContent, /partial coverage/i);
    assert.equal(elements["site-result-pages"].children.length, 3);
    assert.match(elements["site-result-pages"].textContent, /HTTP 404/);
    assert.match(elements["site-result-pages"].textContent, /Meta description: MISSING/);
    assert.equal(elements["crawl-status-banner"].hidden, true);

    // Editing page limit clears stale crawl results immediately.
    elements["site-max-pages-input"].value = "5";
    await elements["site-max-pages-input"].dispatch("input");
    assert.equal(elements["site-results-section"].hidden, true);
    assert.equal(elements["site-print-report-btn"].hidden, true);
    assert.equal(elements["print-report"].hidden, true);

    // Invalid limit fails before fetch.
    elements["site-max-pages-input"].value = "11";
    await elements["audit-form"].dispatch("submit");
    assert.equal(calls.length, 1);
    assert.match(elements["error-banner"].textContent, /1 and 10/);
    return;
  }

  if (scenario === "site_crawl_ignores_late_response_and_prevents_stale_display") {
    let resolveCrawl;
    let crawlSignal;
    const { elements } = createHarness((url, opts) => {
      if (url === "/api/audit-site") {
        crawlSignal = opts.signal;
        return new Promise((resolve) => {
          resolveCrawl = resolve;
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    await elements["mode-site-btn"].dispatch("click");
    elements["site-url-input"].value = "https://example.com/";
    const pending = elements["audit-form"].dispatch("submit");

    assert.equal(elements["run-audit-btn"].disabled, true);
    assert.equal(elements["run-audit-btn"].textContent, "Crawling…");
    assert.equal(elements["crawl-status-banner"].hidden, false);
    assert.match(elements["crawl-status-banner"].textContent, /may not stop/i);

    // Switch back to HTML file tab while crawl is in flight.
    await elements["mode-file-btn"].dispatch("click");
    assert.equal(crawlSignal.aborted, true);
    assert.equal(elements["crawl-status-banner"].hidden, true);
    assert.equal(elements["run-audit-btn"].disabled, false);

    // Late crawl response must NOT render in file mode.
    resolveCrawl({
      ok: true,
      async json() {
        return {
          source: "site",
          start_url: "https://example.com/",
          max_pages: 10,
          attempts: 1,
          audited: 1,
          skipped: 0,
          failed: 0,
          queued_remaining: 0,
          crawl_delay: 0,
          robots_status: 404,
          skipped_reasons: [],
          coverage_partial: false,
          coverage_message: "Limited crawl.",
          pages: [{ url: "https://example.com/", status: "audited", error: null, checks: THREE_PASSED }],
        };
      },
    });
    await pending;
    assert.equal(elements["site-results-section"].hidden, true);
    assert.equal(elements["site-result-pages"].children.length, 0);
    return;
  }

  if (scenario === "canonical_indexability_review_badges_and_url_preview_headers") {
    const calls = [];
    const fetchedHtml = '<html><head><title>T</title><link rel="canonical" href="guide"></head><body><h1>H</h1></body></html>';
    const urlChecks = [
      { code: "missing_title", label: "Title", status: "PASS", category: "core", detail: null, fix: null },
      { code: "missing_description", label: "Meta description", status: "MISSING", category: "core", detail: null, fix: "Add desc." },
      { code: "missing_h1", label: "H1", status: "PASS", category: "core", detail: null, fix: null },
      { code: "canonical_url", label: "Canonical URL", status: "PASS", category: "review", detail: "Points to this page: https://example.com/docs/guide. Target was not fetched.", fix: null },
      { code: "indexability", label: "Indexability signals", status: "REVIEW", category: "review", detail: "Explicit noindex detected (source: X-Robots-Tag).", fix: null },
    ];
    const previewChecks = [
      urlChecks[0],
      { code: "missing_description", label: "Meta description", status: "PASS", category: "core", detail: null, fix: null },
      urlChecks[2],
      urlChecks[3],
      urlChecks[4],
    ];
    const { elements } = createHarness(async (url, opts) => {
      calls.push({ url, body: JSON.parse(opts.body) });
      if (url === "/api/audit-url") {
        return {
          ok: true,
          async json() {
            return {
              source: "url",
              filename: "https://example.com/docs/guide",
              final_url: "https://example.com/docs/guide",
              redirects: 1,
              passed: 3,
              missing: 1,
              review: 1,
              total: 5,
              checks: urlChecks,
              html: fetchedHtml,
              x_robots_tags: ["noindex"],
            };
          },
        };
      }
      if (url === "/api/preview-fix") {
        return {
          ok: true,
          async json() {
            return {
              meta_tag: '<meta name="description" content="Docs summary">',
              report: {
                filename: "https://example.com/docs/guide",
                passed: 4,
                missing: 0,
                review: 1,
                total: 5,
                checks: previewChecks,
              },
              downloadable: false,
              download_reason: "Website URL mode is preview-only.",
            };
          },
        };
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    await elements["mode-url-btn"].dispatch("click");
    elements["url-input"].value = "https://example.com/old";
    await elements["audit-form"].dispatch("submit");

    assert.match(elements["result-counts"].textContent, /3 passed/);
    assert.match(elements["result-counts"].textContent, /1 missing/);
    assert.match(elements["result-counts"].textContent, /1 to review/);
    assert.equal(elements["report-summary"].textContent, "3 passed, 1 missing, 1 to review");
    assert.match(elements["result-checks"].textContent, /REVIEW/);
    assert.match(elements["result-checks"].textContent, /X-Robots-Tag/);

    elements["description-input"].value = "Docs summary";
    await elements["description-input"].dispatch("input");
    await elements["preview-form"].dispatch("submit");

    assert.equal(calls.length, 2);
    assert.equal(calls[1].url, "/api/preview-fix");
    assert.equal(calls[1].body.page_url, "https://example.com/docs/guide");
    assert.deepEqual(calls[1].body.x_robots_tags, ["noindex"]);
    assert.match(elements["preview-counts"].textContent, /4 passed/);
    assert.match(elements["preview-counts"].textContent, /0 missing/);
    assert.match(elements["preview-counts"].textContent, /1 to review/);
    assert.equal(elements["report-before-summary"].textContent, "3 passed, 1 missing, 1 to review");
    assert.equal(elements["report-after-summary"].textContent, "4 passed, 0 missing, 1 to review");
    return;
  }

  if (scenario === "visible_dashboard_masks_urls_and_errors_preserving_preview_context") {
    const calls = [];
    let failNext = false;
    const rawInputUrl = "https://example.com/start?edit_token=keep_me#input_frag";
    const rawFinalUrl = "https://user:pass@example.com/docs/guide?page_token=secret123#final_frag";
    const fetchedHtml =
      '<html><head><title>Guide</title>' +
      '<link rel="canonical" href="https://example.com/docs/guide?canon_token=other456">' +
      "</head><body><h1>Guide</h1></body></html>";
    const canonicalDetail =
      "Points to another URL variant on https://example.com/docs/guide " +
      "(query string differs; review item, not proof of an SEO error). Target was not fetched.";
    const indexDetail = "Googlebot-only noindex detected (source: X-Robots-Tag (googlebot)).";
    const checks = [
      { code: "missing_title", label: "Title", status: "PASS", category: "core", detail: null, fix: null },
      { code: "missing_description", label: "Meta description", status: "MISSING", category: "core", detail: null, fix: "Add desc." },
      { code: "missing_h1", label: "H1", status: "PASS", category: "core", detail: null, fix: null },
      { code: "canonical_url", label: "Canonical URL", status: "REVIEW", category: "review", detail: canonicalDetail, fix: null },
      { code: "indexability", label: "Indexability signals", status: "REVIEW", category: "review", detail: indexDetail, fix: null },
    ];
    const previewChecks = [
      checks[0],
      { code: "missing_description", label: "Meta description", status: "PASS", category: "core", detail: null, fix: null },
      checks[2],
      checks[3],
      checks[4],
    ];

    const { elements } = createHarness(async (url, opts) => {
      calls.push({ url, body: JSON.parse(opts.body) });
      if (url === "/api/audit-url") {
        if (failNext) {
          return errorResponse(
            400,
            "Redirect leaves allowed origin: https://user:pass@evil.example/bounce?apikey=boom#frag."
          );
        }
        return {
          ok: true,
          async json() {
            return {
              source: "url",
              filename: rawFinalUrl,
              final_url: rawFinalUrl,
              redirects: 1,
              passed: 2,
              missing: 1,
              review: 2,
              total: 5,
              checks,
              html: fetchedHtml,
              x_robots_tags: ["googlebot: noindex"],
            };
          },
        };
      }
      if (url === "/api/preview-fix") {
        return {
          ok: true,
          async json() {
            return {
              meta_tag: '<meta name="description" content="Summary">',
              report: {
                filename: rawFinalUrl,
                passed: 3,
                missing: 0,
                review: 2,
                total: 5,
                checks: previewChecks,
              },
              downloadable: false,
              download_reason: "Website URL mode is preview-only.",
            };
          },
        };
      }
      if (url === "/api/audit-site") {
        return {
          ok: true,
          async json() {
            return {
              source: "site",
              start_url: "https://user:pass@example.com/?start_secret=abc#top",
              max_pages: 4,
              attempts: 2,
              audited: 1,
              skipped: 0,
              failed: 1,
              queued_remaining: 0,
              crawl_delay: 0,
              robots_status: 404,
              skipped_reasons: [],
              coverage_partial: true,
              coverage_message: "Partial coverage for https://user:pass@example.com/list?cov=secret#c.",
              pages: [
                {
                  url: "https://user:pass@example.com/docs/page?page_secret=xyz#s1",
                  status: "audited",
                  error: null,
                  checks,
                },
                {
                  url: "https://user:pass@example.com/broken?fail_secret=999#err",
                  status: "failed",
                  error: "Redirect leaves origin: https://user:pass@other.example/path?apikey=leak#here.",
                  checks: [],
                },
              ],
            };
          },
        };
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    // 1. Single-page URL mode masks displayed final URL while preserving input, fetch URL, and preview context.
    await elements["mode-url-btn"].dispatch("click");
    elements["url-input"].value = rawInputUrl;
    await elements["audit-form"].dispatch("submit");

    assert.equal(calls[0].url, "/api/audit-url");
    assert.equal(calls[0].body.url, rawInputUrl, "actual fetch URL must stay untouched");
    assert.equal(elements["url-input"].value, rawInputUrl, "editable input must stay untouched");
    assert.equal(elements["result-filename"].textContent, "https://example.com/docs/guide");
    assert.doesNotMatch(elements["result-filename"].textContent, /user:pass|page_token|secret123|final_frag/);
    assert.match(elements["result-checks"].textContent, /REVIEW/);
    assert.match(elements["result-checks"].textContent, /Googlebot-only noindex/);

    // Preview receives exact unmasked page_url and x_robots_tags.
    elements["description-input"].value = "Summary";
    await elements["description-input"].dispatch("input");
    await elements["preview-form"].dispatch("submit");
    assert.equal(calls[1].url, "/api/preview-fix");
    assert.equal(calls[1].body.page_url, rawFinalUrl);
    assert.deepEqual(calls[1].body.x_robots_tags, ["googlebot: noindex"]);

    // Error banner masks credentials, query strings, and fragments in URLs.
    failNext = true;
    await elements["audit-form"].dispatch("submit");
    assert.equal(
      elements["error-banner"].textContent,
      "Redirect leaves allowed origin: https://evil.example/bounce."
    );
    assert.doesNotMatch(elements["error-banner"].textContent, /user:pass|apikey=|boom|#frag/);

    // 2. Crawl mode masks start URL, audited URL, failed URL, coverage message, and error URLs.
    const siteInputUrl = "https://example.com/?crawl_edit=keep#input";
    await elements["mode-site-btn"].dispatch("click");
    elements["site-url-input"].value = siteInputUrl;
    await elements["audit-form"].dispatch("submit");

    assert.equal(calls[3].url, "/api/audit-site");
    assert.equal(calls[3].body.url, siteInputUrl, "actual crawl start URL must stay untouched");
    assert.equal(elements["site-url-input"].value, siteInputUrl, "editable crawl input must stay untouched");
    assert.equal(elements["site-result-url"].textContent, "https://example.com/");
    assert.equal(elements["site-coverage-banner"].textContent, "Partial coverage for https://example.com/list.");
    assert.doesNotMatch(
      elements["site-result-pages"].textContent,
      /user:pass|page_secret|fail_secret|apikey=|leak|#s1|#err|#here|start_secret|#top/
    );
    assert.match(elements["site-result-pages"].textContent, /https:\/\/example\.com\/docs\/page/);
    assert.match(elements["site-result-pages"].textContent, /https:\/\/example\.com\/broken/);
    assert.match(elements["site-result-pages"].textContent, /https:\/\/other\.example\/path\./);
    return;
  }

  if (scenario === "broken_internal_links_dashboard_and_pdf_masking") {
    let calls = 0;
    const { elements } = createHarness(async () => {
      calls += 1;
      if (calls === 1) {
        return {
          ok: true,
          async json() {
            return {
              source: "site",
              start_url: "https://example.com/",
              max_pages: 5,
              attempts: 4,
              audited: 2,
              skipped: 0,
              failed: 2,
              queued_remaining: 0,
              crawl_delay: 0,
              robots_status: 404,
              skipped_reasons: [],
              coverage_partial: true,
              coverage_message: "Partial coverage — limited crawl.",
              broken_links_count: 1,
              link_tracking_truncated: true,
              broken_links: [
                {
                  url: "https://user:pass@example.com/old?token=secret#a",
                  status_code: 404,
                  final_url: "https://user:pass@example.com/gone?dest=secret#b",
                  source_pages: [
                    "https://user:pass@example.com/?src1=secret#top",
                    "https://example.com/about?src2=secret#nav",
                  ],
                  source_count: 3,
                  sources_truncated: true,
                },
              ],
              pages: [
                { url: "https://example.com/", status: "audited", error: null, checks: THREE_PASSED },
                { url: "https://example.com/about", status: "audited", error: null, checks: THREE_PASSED },
                { url: "https://example.com/old?token=secret#a", status: "failed", error: "Request failed with HTTP 404 Not Found.", checks: [] },
                { url: "https://example.com/timeout", status: "failed", error: "Request timed out.", checks: [] },
              ],
            };
          },
        };
      }
      return {
        ok: true,
        async json() {
          return {
            source: "site",
            start_url: "https://example.com/",
            max_pages: 5,
            attempts: 1,
            audited: 1,
            skipped: 0,
            failed: 0,
            queued_remaining: 0,
            crawl_delay: 0,
            robots_status: 404,
            skipped_reasons: [],
            coverage_partial: false,
            coverage_message: "Limited crawl checked 1 page.",
            broken_links_count: 0,
            link_tracking_truncated: false,
            broken_links: [],
            pages: [{ url: "https://example.com/", status: "audited", error: null, checks: THREE_PASSED }],
          };
        },
      };
    });

    await elements["mode-site-btn"].dispatch("click");
    elements["site-url-input"].value = "https://example.com/";
    await elements["audit-form"].dispatch("submit");

    // Screen broken links section.
    assert.equal(elements["site-broken-links-section"].hidden, false);
    assert.equal(elements["site-broken-links-count"].textContent, "1 distinct target");
    assert.equal(elements["site-broken-links-empty"].hidden, true);
    assert.equal(elements["site-broken-links-note"].hidden, false);
    assert.match(elements["site-broken-links-list"].textContent, /https:\/\/example\.com\/old → https:\/\/example\.com\/gone/);
    assert.match(elements["site-broken-links-list"].textContent, /HTTP 404/);
    assert.match(elements["site-broken-links-list"].textContent, /Linked from \(3; showing first 2\):/);
    assert.doesNotMatch(elements["site-broken-links-list"].textContent, /user:pass|token=|dest=|src1=|src2=|#a|#b|#top|#nav/);

    // PDF broken links section.
    assert.equal(elements["report-site-broken-section"].hidden, false);
    assert.equal(elements["report-site-broken-heading"].textContent, "Broken internal links (1 distinct target)");
    assert.match(elements["report-site-broken-list"].textContent, /https:\/\/example\.com\/old → https:\/\/example\.com\/gone/);
    assert.match(elements["report-site-broken-list"].textContent, /HTTP 404/);
    assert.doesNotMatch(elements["report-site-broken-list"].textContent, /user:pass|token=|dest=|src1=|src2=|#a|#b|#top|#nav/);
    assert.equal(elements["report-site-failed-section"].hidden, false);
    assert.equal(elements["report-site-failed-list"].children.length, 2);

    // Zero broken links shows honest scoped message (never implies full site).
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["site-broken-links-count"].textContent, "0 distinct targets");
    assert.equal(elements["site-broken-links-empty"].hidden, false);
    assert.equal(
      elements["site-broken-links-empty"].textContent,
      "No broken internal links detected in checked pages."
    );
    assert.equal(
      elements["report-site-broken-empty"].textContent,
      "No broken internal links detected in checked pages."
    );

    // Switching mode clears stale broken links from both screen and print report.
    await elements["mode-file-btn"].dispatch("click");
    assert.equal(elements["site-broken-links-section"].hidden, true);
    assert.equal(elements["site-broken-links-list"].children.length, 0);
    assert.equal(elements["report-site-broken-section"].hidden, true);
    assert.equal(elements["report-site-broken-list"].children.length, 0);
    return;
  }

  if (scenario === "site_print_report_sanitizes_separates_failures_and_clears") {
    let fetchCalls = 0;
    const { elements, getPrintCalls } = createHarness(async () => {
      fetchCalls += 1;
      if (fetchCalls === 1) {
        return {
          ok: true,
          async json() {
            return {
              source: "site",
              start_url: "https://user:pass@example.com/start?token=secret#frag",
              max_pages: 10,
              attempts: 3,
              audited: 2,
              skipped: 2,
              failed: 1,
              queued_remaining: 0,
              crawl_delay: 1.5,
              robots_status: 200,
              skipped_reasons: [
                { reason: "robots_txt", label: "disallowed by robots.txt", count: 1 },
                { reason: "external_origin", label: "external origin", count: 1 },
              ],
              coverage_partial: true,
              coverage_message: "Partial coverage — limited crawl (max 10 pages); not all linked pages were audited.",
              pages: [
                {
                  url: "https://user:pass@example.com/start?token=secret#top",
                  status: "audited",
                  error: null,
                  checks: THREE_PASSED,
                },
                {
                  url: "https://example.com/broken?session=abc#err",
                  status: "failed",
                  error: "Redirect leaves origin: https://user:pass@other.example/path?apikey=xyz#here.",
                  checks: [],
                },
                {
                  url: "https://example.com/about?ref=1",
                  status: "audited",
                  error: null,
                  checks: TWO_PASSED,
                },
              ],
            };
          },
        };
      }
      return errorResponse(400, "Could not safely check robots.txt.");
    });

    await elements["mode-site-btn"].dispatch("click");
    elements["site-url-input"].value = "https://example.com/start?token=secret";
    elements["site-max-pages-input"].value = "10";
    await elements["audit-form"].dispatch("submit");

    assert.equal(fetchCalls, 1);
    assert.equal(elements["site-print-report-btn"].hidden, false);
    assert.equal(elements["site-print-report-btn"].disabled, false);
    assert.equal(elements["print-report"].hidden, false);

    assert.equal(elements["report-source"].textContent, "Website crawl (limited)");
    assert.equal(elements["report-target-label"].textContent, "Starting URL");
    assert.equal(elements["report-target"].textContent, "https://example.com/start");
    assert.equal(elements["report-limit"].textContent, "10 pages");
    assert.equal(elements["report-attempts"].textContent, "3 of 10");
    assert.equal(elements["report-delay"].textContent, "1.5s");
    assert.equal(elements["report-summary"].textContent, "2 audited, 2 skipped, 1 failed");
    assert.match(elements["report-skipped"].textContent, /1 disallowed by robots.txt/);
    assert.match(elements["report-site-coverage"].textContent, /partial coverage/i);
    assert.match(elements["report-scope"].textContent, /not a full-site audit/i);

    assert.equal(elements["report-site-audited-section"].hidden, false);
    assert.equal(elements["report-site-audited-heading"].textContent, "Audited pages (2)");
    assert.equal(elements["report-site-audited-list"].children.length, 2);
    assert.doesNotMatch(elements["report-site-audited-list"].textContent, /token=|user:pass|#top|\?ref=/);

    assert.equal(elements["report-site-failed-section"].hidden, false);
    assert.equal(elements["report-site-failed-heading"].textContent, "Failed pages (1)");
    assert.equal(elements["report-site-failed-list"].children.length, 1);
    assert.match(elements["report-site-failed-list"].textContent, /https:\/\/other\.example\/path\./);
    assert.doesNotMatch(elements["report-site-failed-list"].textContent, /apikey=|session=|user:pass|#err|#here/);

    // Print triggers window.print() with zero extra network calls.
    await elements["site-print-report-btn"].dispatch("click");
    assert.equal(getPrintCalls(), 1);
    assert.equal(fetchCalls, 1, "printing must not re-fetch");

    // Failed retry clears stale print report and hides button.
    await elements["audit-form"].dispatch("submit");
    assert.equal(elements["print-report"].hidden, true);
    assert.equal(elements["site-print-report-btn"].hidden, true);
    assert.equal(elements["site-print-report-btn"].disabled, true);
    assert.equal(elements["report-site-audited-list"].children.length, 0);
    assert.equal(elements["report-site-failed-list"].children.length, 0);
    return;
  }

  throw new Error(`Unknown scenario: ${scenario}`);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""


class TestFrontendAuditFlow(unittest.TestCase):
    def _run_scenario(self, scenario: str) -> None:
        result = subprocess.run(
            ["node", "-e", NODE_HARNESS, str(APP_JS), scenario],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"Scenario '{scenario}' failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )

    def test_changed_file_read_error_clears_state_and_allows_retry(self) -> None:
        self._run_scenario("changed_file_read_error_and_retry")

    def test_generic_file_read_error_shows_read_message(self) -> None:
        self._run_scenario("generic_file_read_error")

    def test_network_failure_clears_stale_results_and_preview(self) -> None:
        self._run_scenario("network_failure_clears_stale_results")

    def test_api_error_clears_stale_results(self) -> None:
        self._run_scenario("api_error_clears_stale_results")

    def test_stale_audit_response_cannot_overwrite_newer_result(self) -> None:
        self._run_scenario("stale_audit_response_ignored")

    def test_stale_file_read_does_not_fetch(self) -> None:
        self._run_scenario("stale_file_read_never_fetches")

    def test_url_audit_and_preview_without_second_fetch(self) -> None:
        self._run_scenario("url_audit_and_preview_without_second_fetch")

    def test_url_audit_without_html_explains_preview_unavailable(self) -> None:
        self._run_scenario("url_audit_without_html_explains_preview_unavailable")

    def test_mode_switch_clears_state_and_ignores_stale_url_response(self) -> None:
        self._run_scenario("mode_switch_clears_state_and_ignores_stale_url_response")

    def test_approval_gated_download_exact_content_and_remaining_issues(self) -> None:
        self._run_scenario("approval_gated_download_exact_content_and_remaining_issues")

    def test_stale_preview_cannot_restore_approved_download(self) -> None:
        self._run_scenario("stale_preview_cannot_restore_approved_download")

    def test_print_report_url_sanitizes_and_clears_stale_state(self) -> None:
        self._run_scenario("print_report_url_sanitizes_and_clears_stale_state")

    def test_print_report_file_strips_local_path_and_hides_on_failure(self) -> None:
        self._run_scenario("print_report_file_strips_local_path_and_hides_on_failure")

    def test_site_crawl_renders_results_and_hides_single_page_controls(self) -> None:
        self._run_scenario("site_crawl_renders_results_and_hides_single_page_controls")

    def test_site_crawl_ignores_late_response_and_prevents_stale_display(self) -> None:
        self._run_scenario("site_crawl_ignores_late_response_and_prevents_stale_display")

    def test_canonical_indexability_review_badges_and_url_preview_headers(self) -> None:
        self._run_scenario("canonical_indexability_review_badges_and_url_preview_headers")

    def test_visible_dashboard_masks_urls_and_errors_preserving_preview_context(self) -> None:
        self._run_scenario("visible_dashboard_masks_urls_and_errors_preserving_preview_context")

    def test_broken_internal_links_dashboard_and_pdf_masking(self) -> None:
        self._run_scenario("broken_internal_links_dashboard_and_pdf_masking")

    def test_site_print_report_sanitizes_separates_failures_and_clears(self) -> None:
        self._run_scenario("site_print_report_sanitizes_separates_failures_and_clears")


if __name__ == "__main__":
    unittest.main()
