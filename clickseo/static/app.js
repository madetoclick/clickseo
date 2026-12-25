(() => {
  const MAX_BYTES = 2 * 1024 * 1024;

  const auditForm = document.getElementById("audit-form");
  const fileInput = document.getElementById("html-file");
  const selectedFileLabel = document.getElementById("selected-file-label");
  const runAuditBtn = document.getElementById("run-audit-btn");
  const errorBanner = document.getElementById("error-banner");

  const resultsSection = document.getElementById("results-section");
  const resultFilename = document.getElementById("result-filename");
  const resultCounts = document.getElementById("result-counts");
  const resultChecks = document.getElementById("result-checks");

  const previewSection = document.getElementById("preview-section");
  const previewForm = document.getElementById("preview-form");
  const descriptionInput = document.getElementById("description-input");
  const descriptionLength = document.getElementById("description-length");
  const previewFixBtn = document.getElementById("preview-fix-btn");
  const previewErrorBanner = document.getElementById("preview-error-banner");
  const previewOutput = document.getElementById("preview-output");
  const previewCounts = document.getElementById("preview-counts");
  const previewMetaTag = document.getElementById("preview-meta-tag");
  const previewChecks = document.getElementById("preview-checks");

  let lastAuditedHtml = null;
  let lastAuditedFilename = null;
  let previewRequestId = 0;
  let previewAbortController = null;
  let isPreviewLoading = false;

  function showError(target, message) {
    target.textContent = message;
    target.hidden = false;
  }

  function clearError(target) {
    target.textContent = "";
    target.hidden = true;
  }

  function hasDescriptionText() {
    return descriptionInput.value.trim().length > 0;
  }

  function updatePreviewButtonState() {
    previewFixBtn.disabled =
      isPreviewLoading ||
      lastAuditedHtml === null ||
      lastAuditedFilename === null ||
      !hasDescriptionText();
  }

  function clearPreviewOutput() {
    previewRequestId += 1;
    if (previewAbortController) {
      previewAbortController.abort();
      previewAbortController = null;
    }
    isPreviewLoading = false;
    previewOutput.hidden = true;
    previewMetaTag.textContent = "";
    previewCounts.textContent = "";
    previewChecks.textContent = "";
    clearError(previewErrorBanner);
    previewFixBtn.textContent = "Preview fix";
    updatePreviewButtonState();
  }

  function renderCounts(container, report) {
    container.textContent = "";

    const passBadge = document.createElement("span");
    passBadge.className = "count-badge count-pass";
    passBadge.textContent = `${report.passed} passed`;

    const missBadge = document.createElement("span");
    missBadge.className = "count-badge count-miss";
    missBadge.textContent = `${report.missing} missing`;

    container.append(passBadge, missBadge);
  }

  function renderChecks(container, checks) {
    container.textContent = "";
    for (const check of checks) {
      const item = document.createElement("li");
      item.className = "check-item";

      const head = document.createElement("div");
      head.className = "check-item-head";

      const label = document.createElement("span");
      label.className = "check-label";
      label.textContent = check.label;

      const status = document.createElement("span");
      const isPass = check.status === "PASS";
      status.className = isPass ? "status-badge status-pass" : "status-badge status-missing";
      status.textContent = check.status;

      head.append(label, status);
      item.append(head);

      if (check.fix) {
        const fix = document.createElement("p");
        fix.className = "check-fix";
        fix.textContent = `Fix: ${check.fix}`;
        item.append(fix);
      }

      container.append(item);
    }
  }

  function updateCharCount() {
    const count = descriptionInput.value.trim().length;
    descriptionLength.textContent = count === 1 ? "1 character" : `${count} characters`;
  }

  fileInput.addEventListener("change", () => {
    clearError(errorBanner);
    clearPreviewOutput();
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      selectedFileLabel.textContent = "No file selected";
      return;
    }
    selectedFileLabel.textContent = file.name;
  });

  descriptionInput.addEventListener("input", () => {
    clearPreviewOutput();
    updateCharCount();
  });

  auditForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError(errorBanner);
    clearPreviewOutput();

    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      showError(errorBanner, "Please choose a local UTF-8 HTML file first.");
      return;
    }

    if (file.size === 0) {
      showError(errorBanner, "The selected file is empty.");
      return;
    }

    if (file.size > MAX_BYTES) {
      showError(errorBanner, "File exceeds the 2 MiB size limit.");
      return;
    }

    runAuditBtn.disabled = true;
    runAuditBtn.textContent = "Auditing…";

    try {
      const buffer = await file.arrayBuffer();
      const response = await fetch("/api/audit", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: buffer,
      });

      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        resultsSection.hidden = true;
        previewSection.hidden = true;
        lastAuditedHtml = null;
        lastAuditedFilename = null;
        clearPreviewOutput();
        showError(errorBanner, payload.error || "Audit failed. Please check the file and try again.");
        return;
      }

      // Decode only after the server has validated UTF-8 and size.
      const decoder = new TextDecoder("utf-8", { fatal: true });
      lastAuditedHtml = decoder.decode(buffer);
      lastAuditedFilename = payload.filename;

      resultFilename.textContent = payload.filename;
      renderCounts(resultCounts, payload);
      renderChecks(resultChecks, payload.checks);
      resultsSection.hidden = false;

      const missingDescription = payload.checks.some(
        (check) => check.code === "missing_description" && check.status === "MISSING"
      );
      previewSection.hidden = !missingDescription;
      descriptionInput.value = "";
      updateCharCount();
      clearPreviewOutput();
    } catch (_err) {
      showError(errorBanner, "Could not reach the local ClickSEO server.");
    } finally {
      runAuditBtn.disabled = false;
      runAuditBtn.textContent = "Run audit";
    }
  });

  previewForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError(previewErrorBanner);

    if (lastAuditedHtml === null || lastAuditedFilename === null) {
      showError(previewErrorBanner, "Run an audit on a local HTML file first.");
      return;
    }

    if (!hasDescriptionText()) {
      clearPreviewOutput();
      return;
    }

    const requestId = ++previewRequestId;
    if (previewAbortController) {
      previewAbortController.abort();
    }
    const controller = new AbortController();
    previewAbortController = controller;
    isPreviewLoading = true;
    updatePreviewButtonState();
    previewFixBtn.textContent = "Previewing…";

    try {
      const response = await fetch("/api/preview-fix", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename: lastAuditedFilename,
          html: lastAuditedHtml,
          description: descriptionInput.value,
        }),
        signal: controller.signal,
      });

      const payload = await response.json().catch(() => ({}));
      if (requestId !== previewRequestId) {
        return;
      }
      if (!response.ok) {
        previewOutput.hidden = true;
        showError(previewErrorBanner, payload.error || "Preview failed.");
        return;
      }

      previewMetaTag.textContent = payload.meta_tag;
      renderCounts(previewCounts, payload.report);
      renderChecks(previewChecks, payload.report.checks);
      previewOutput.hidden = false;
    } catch (err) {
      if (requestId !== previewRequestId || (err && err.name === "AbortError")) {
        return;
      }
      showError(previewErrorBanner, "Could not reach the local ClickSEO server.");
    } finally {
      if (requestId === previewRequestId) {
        isPreviewLoading = false;
        previewAbortController = null;
        previewFixBtn.textContent = "Preview fix";
        updatePreviewButtonState();
      }
    }
  });

  updateCharCount();
  updatePreviewButtonState();
})();
