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

  const FILE_CHANGED_MESSAGE =
    "This file may have changed. Choose it again, then run the audit.";
  const FILE_READ_ERROR_MESSAGE =
    "Could not read this file. Choose it again, then run the audit.";
  const NETWORK_ERROR_MESSAGE = "Could not reach the local ClickSEO server.";

  let lastAuditedHtml = null;
  let lastAuditedFilename = null;
  let auditRequestId = 0;
  let auditAbortController = null;
  let isAuditLoading = false;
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
      isAuditLoading ||
      lastAuditedHtml === null ||
      lastAuditedFilename === null ||
      !hasDescriptionText();
  }

  function resetFileSelection() {
    fileInput.value = "";
    selectedFileLabel.textContent = "No file selected";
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

  function cancelPendingAudit() {
    auditRequestId += 1;
    if (auditAbortController) {
      auditAbortController.abort();
      auditAbortController = null;
    }
    isAuditLoading = false;
    runAuditBtn.disabled = false;
    runAuditBtn.textContent = "Run audit";
  }

  function clearAuditState() {
    cancelPendingAudit();
    lastAuditedHtml = null;
    lastAuditedFilename = null;

    resultsSection.hidden = true;
    resultFilename.textContent = "";
    resultCounts.textContent = "";
    resultChecks.textContent = "";

    previewSection.hidden = true;
    descriptionInput.value = "";
    updateCharCount();
    clearPreviewOutput();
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
    cancelPendingAudit();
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
    clearAuditState();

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

    const requestId = ++auditRequestId;
    const controller = new AbortController();
    auditAbortController = controller;
    isAuditLoading = true;
    runAuditBtn.disabled = true;
    runAuditBtn.textContent = "Auditing…";
    updatePreviewButtonState();

    let buffer;
    try {
      buffer = await file.arrayBuffer();
    } catch (err) {
      if (requestId !== auditRequestId) {
        return;
      }
      clearAuditState();
      resetFileSelection();
      const isChangedFile =
        err && (err.name === "NotReadableError" || err.name === "NotFoundError");
      showError(errorBanner, isChangedFile ? FILE_CHANGED_MESSAGE : FILE_READ_ERROR_MESSAGE);
      return;
    }

    if (requestId !== auditRequestId) {
      return;
    }

    let response;
    try {
      response = await fetch("/api/audit", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-Filename": encodeURIComponent(file.name),
        },
        body: buffer,
        signal: controller.signal,
      });
    } catch (err) {
      if (requestId !== auditRequestId || (err && err.name === "AbortError")) {
        return;
      }
      clearAuditState();
      showError(errorBanner, NETWORK_ERROR_MESSAGE);
      return;
    }

    const payload = await response.json().catch(() => ({}));
    if (requestId !== auditRequestId) {
      return;
    }

    if (!response.ok) {
      clearAuditState();
      showError(
        errorBanner,
        payload.error || "Audit failed. Please check the file and try again."
      );
      return;
    }

    if (!payload || !Array.isArray(payload.checks)) {
      clearAuditState();
      showError(errorBanner, "Received an invalid response from the local ClickSEO server.");
      return;
    }

    let decodedHtml;
    try {
      // Decode only after the server has validated UTF-8 and size.
      const decoder = new TextDecoder("utf-8", { fatal: true });
      decodedHtml = decoder.decode(buffer);
    } catch (_err) {
      clearAuditState();
      showError(errorBanner, "File is not valid UTF-8.");
      return;
    }

    lastAuditedHtml = decodedHtml;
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

    if (requestId === auditRequestId) {
      isAuditLoading = false;
      auditAbortController = null;
      runAuditBtn.disabled = false;
      runAuditBtn.textContent = "Run audit";
      updatePreviewButtonState();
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
      previewOutput.hidden = true;
      showError(previewErrorBanner, NETWORK_ERROR_MESSAGE);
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
