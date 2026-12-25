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
  const el = {
    id,
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    className: "",
    tabIndex: 0,
    files: [],
    children: [],
    focused: false,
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
    async dispatch(type, event = { preventDefault() {} }) {
      const fn = listeners.get(type);
      if (fn) {
        await fn(event);
      }
    },
    append(...nodes) {
      this.children.push(...nodes);
      this.textContent = this.children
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
    "mode-description",
    "file-panel",
    "url-panel",
    "audit-form",
    "html-file",
    "url-input",
    "selected-file-label",
    "run-audit-btn",
    "error-banner",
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
  ];
  const elements = Object.fromEntries(ids.map((id) => [id, makeElement(id)]));
  elements["file-panel"].hidden = false;
  elements["url-panel"].hidden = true;
  elements["results-section"].hidden = true;
  elements["result-meta"].hidden = true;
  elements["preview-section"].hidden = true;
  elements["preview-unavailable-note"].hidden = true;
  elements["preview-form"].hidden = false;
  elements["preview-output"].hidden = true;
  elements["error-banner"].hidden = true;
  elements["preview-error-banner"].hidden = true;

  const context = {
    document: {
      getElementById(id) {
        return elements[id];
      },
      createElement(tag) {
        return makeElement(tag);
      },
    },
    fetch: fetchImpl,
    AbortController,
    TextDecoder,
    encodeURIComponent,
    DOMException,
    Uint8Array,
    setTimeout,
  };
  vm.createContext(context);
  vm.runInContext(appCode, context);
  return { elements };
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
    assert.equal(
      elements["mode-description"].textContent,
      "Checks one page's HTML. JavaScript is not run."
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


if __name__ == "__main__":
    unittest.main()
