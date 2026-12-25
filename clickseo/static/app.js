(() => {
  const MAX_BYTES = 2 * 1024 * 1024;

  const modeFileBtn = document.getElementById("mode-file-btn");
  const modeUrlBtn = document.getElementById("mode-url-btn");
  const modeDescription = document.getElementById("mode-description");
  const filePanel = document.getElementById("file-panel");
  const urlPanel = document.getElementById("url-panel");

  const auditForm = document.getElementById("audit-form");
  const fileInput = document.getElementById("html-file");
  const urlInput = document.getElementById("url-input");
  const selectedFileLabel = document.getElementById("selected-file-label");
  const runAuditBtn = document.getElementById("run-audit-btn");
  const errorBanner = document.getElementById("error-banner");

  const resultsSection = document.getElementById("results-section");
  const resultFilename = document.getElementById("result-filename");
  const resultMeta = document.getElementById("result-meta");
  const resultCounts = document.getElementById("result-counts");
  const resultChecks = document.getElementById("result-checks");
  const printReportBtn = document.getElementById("print-report-btn");

  const printReport = document.getElementById("print-report");
  const reportDate = document.getElementById("report-date");
  const reportSource = document.getElementById("report-source");
  const reportTargetLabel = document.getElementById("report-target-label");
  const reportTarget = document.getElementById("report-target");
  const reportRedirectRow = document.getElementById("report-redirect-row");
  const reportRedirects = document.getElementById("report-redirects");
  const reportSummary = document.getElementById("report-summary");
  const reportChecks = document.getElementById("report-checks");
  const reportPreviewSection = document.getElementById("report-preview-section");
  const reportProposedDescription = document.getElementById("report-proposed-description");
  const reportBeforeSummary = document.getElementById("report-before-summary");
  const reportBeforeChecks = document.getElementById("report-before-checks");
  const reportAfterSummary = document.getElementById("report-after-summary");
  const reportAfterChecks = document.getElementById("report-after-checks");

  const previewSection = document.getElementById("preview-section");
  const previewUnavailableNote = document.getElementById("preview-unavailable-note");
  const previewForm = document.getElementById("preview-form");
  const descriptionInput = document.getElementById("description-input");
  const descriptionLength = document.getElementById("description-length");
  const previewFixBtn = document.getElementById("preview-fix-btn");
  const previewErrorBanner = document.getElementById("preview-error-banner");
  const previewOutput = document.getElementById("preview-output");
  const previewCounts = document.getElementById("preview-counts");
  const previewMetaTag = document.getElementById("preview-meta-tag");
  const previewChecks = document.getElementById("preview-checks");

  const downloadSection = document.getElementById("download-section");
  const downloadUnavailableNote = document.getElementById("download-unavailable-note");
  const downloadControls = document.getElementById("download-controls");
  const downloadRemainingIssues = document.getElementById("download-remaining-issues");
  const approvalCheckbox = document.getElementById("approval-checkbox");
  const downloadFixedBtn = document.getElementById("download-fixed-btn");

  const FILE_MODE_DESCRIPTION =
    "Choose a local UTF-8 HTML file (up to 2 MiB) to check its title, meta description, and H1. Uploaded HTML is inspected as text only—never executed, rendered, or saved.";
  const URL_MODE_DESCRIPTION = "Checks one page's HTML. JavaScript is not run.";

  const FILE_CHANGED_MESSAGE =
    "This file may have changed. Choose it again, then run the audit.";
  const FILE_READ_ERROR_MESSAGE =
    "Could not read this file. Choose it again, then run the audit.";
  const NETWORK_ERROR_MESSAGE = "Could not reach the local ClickSEO server.";
  const PREVIEW_UNAVAILABLE_MESSAGE =
    "Meta description preview is unavailable for this audit because the fetched HTML was not returned. Audit results are unaffected.";
  const URL_DOWNLOAD_UNAVAILABLE_MESSAGE =
    "Website URL mode is preview-only. Download is available only for uploaded HTML files.";

  let activeMode = "file";
  let lastAuditedHtml = null;
  let lastAuditedFilename = null;
  let auditRequestId = 0;
  let auditAbortController = null;
  let isAuditLoading = false;
  let previewRequestId = 0;
  let previewAbortController = null;
  let isPreviewLoading = false;
  let approvedDownloadHtml = null;
  let approvedDownloadFilename = null;
  let currentReportData = null;
  let currentPreviewReportData = null;

  function stripControlChars(value) {
    return String(value || "").replace(/[\x00-\x1f\x7f]/g, "");
  }

  function sanitizeReportFilename(rawName) {
    const cleaned = stripControlChars(rawName).replace(/\\/g, "/");
    const base = cleaned.split("/").pop().trim();
    return base || "uploaded.html";
  }

  function sanitizeReportUrl(rawUrl) {
    const cleaned = stripControlChars(rawUrl).trim();
    try {
      const parsed = new URL(cleaned);
      parsed.search = "";
      parsed.hash = "";
      parsed.username = "";
      parsed.password = "";
      return parsed.toString();
    } catch (_err) {
      return cleaned.split(/[?#]/, 1)[0];
    }
  }

  function formatAuditDate(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function renderCompactReportChecks(container, checks) {
    container.textContent = "";
    for (const check of checks) {
      const item = document.createElement("li");
      item.className = "print-compact-item";

      const label = document.createElement("span");
      label.textContent = stripControlChars(check.label);

      const status = document.createElement("span");
      const isPass = check.status === "PASS";
      status.className = isPass ? "print-status print-status-pass" : "print-status print-status-missing";
      status.textContent = check.status;

      item.append(label, status);
      container.append(item);
    }
  }

  function renderPrintReport() {
    if (!currentReportData) {
      printReport.hidden = true;
      reportChecks.textContent = "";
      reportBeforeChecks.textContent = "";
      reportAfterChecks.textContent = "";
      reportPreviewSection.hidden = true;
      printReportBtn.hidden = true;
      printReportBtn.disabled = true;
      return;
    }

    reportDate.textContent = currentReportData.date;
    const isUrl = currentReportData.source === "url";
    reportSource.textContent = isUrl ? "Website URL" : "Local HTML file";
    reportTargetLabel.textContent = isUrl ? "Final URL" : "File";
    reportTarget.textContent = isUrl
      ? sanitizeReportUrl(currentReportData.target)
      : sanitizeReportFilename(currentReportData.target);

    if (isUrl && currentReportData.redirects > 0) {
      reportRedirects.textContent =
        `${currentReportData.redirects} redirect${currentReportData.redirects === 1 ? "" : "s"} followed`;
      reportRedirectRow.hidden = false;
    } else {
      reportRedirects.textContent = "";
      reportRedirectRow.hidden = true;
    }

    const originalSummary = `${currentReportData.passed} passed, ${currentReportData.missing} missing`;
    reportSummary.textContent = originalSummary;

    reportChecks.textContent = "";
    for (const check of currentReportData.checks) {
      const item = document.createElement("li");
      item.className = "print-check-item";

      const head = document.createElement("div");
      head.className = "print-check-head";

      const label = document.createElement("span");
      label.className = "print-check-label";
      label.textContent = stripControlChars(check.label);

      const status = document.createElement("span");
      const isPass = check.status === "PASS";
      status.className = isPass ? "print-status print-status-pass" : "print-status print-status-missing";
      status.textContent = check.status;

      head.append(label, status);
      item.append(head);

      if (check.fix) {
        const fix = document.createElement("p");
        fix.className = "print-check-fix";
        fix.textContent = `Suggested fix: ${stripControlChars(check.fix)}`;
        item.append(fix);
      }

      reportChecks.append(item);
    }

    if (currentPreviewReportData) {
      reportProposedDescription.textContent = stripControlChars(
        currentPreviewReportData.description
      ).trim();
      reportBeforeSummary.textContent = originalSummary;
      renderCompactReportChecks(reportBeforeChecks, currentReportData.checks);
      reportAfterSummary.textContent =
        `${currentPreviewReportData.passed} passed, ${currentPreviewReportData.missing} missing`;
      renderCompactReportChecks(reportAfterChecks, currentPreviewReportData.checks);
      reportPreviewSection.hidden = false;
    } else {
      reportProposedDescription.textContent = "";
      reportBeforeSummary.textContent = "";
      reportBeforeChecks.textContent = "";
      reportAfterSummary.textContent = "";
      reportAfterChecks.textContent = "";
      reportPreviewSection.hidden = true;
    }

    printReport.hidden = false;
    printReportBtn.hidden = false;
    printReportBtn.disabled = false;
  }

  function clearReportState() {
    currentReportData = null;
    currentPreviewReportData = null;
    renderPrintReport();
  }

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

  function updateDownloadButtonState() {
    downloadFixedBtn.disabled =
      activeMode !== "file" ||
      !approvalCheckbox.checked ||
      approvedDownloadHtml === null ||
      approvedDownloadFilename === null;
  }

  function clearDownloadState() {
    approvedDownloadHtml = null;
    approvedDownloadFilename = null;
    approvalCheckbox.checked = false;
    downloadSection.hidden = true;
    downloadControls.hidden = true;
    downloadUnavailableNote.textContent = "";
    downloadUnavailableNote.hidden = true;
    downloadRemainingIssues.textContent = "";
    downloadRemainingIssues.hidden = true;
    updateDownloadButtonState();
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
    currentPreviewReportData = null;
    previewOutput.hidden = true;
    previewMetaTag.textContent = "";
    previewCounts.textContent = "";
    previewChecks.textContent = "";
    clearDownloadState();
    clearError(previewErrorBanner);
    previewFixBtn.textContent = "Preview fix";
    updatePreviewButtonState();
    renderPrintReport();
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
    clearReportState();

    resultsSection.hidden = true;
    resultFilename.textContent = "";
    resultMeta.textContent = "";
    resultMeta.hidden = true;
    resultCounts.textContent = "";
    resultChecks.textContent = "";

    previewSection.hidden = true;
    previewUnavailableNote.textContent = "";
    previewUnavailableNote.hidden = true;
    previewForm.hidden = false;
    descriptionInput.value = "";
    updateCharCount();
    clearPreviewOutput();
  }

  function setMode(nextMode, moveFocus = false) {
    if (nextMode !== "file" && nextMode !== "url") {
      return;
    }
    const modeChanged = activeMode !== nextMode;
    activeMode = nextMode;

    const isFile = activeMode === "file";
    modeFileBtn.setAttribute("aria-selected", isFile ? "true" : "false");
    modeFileBtn.tabIndex = isFile ? 0 : -1;
    modeFileBtn.className = isFile ? "mode-tab is-active" : "mode-tab";

    modeUrlBtn.setAttribute("aria-selected", isFile ? "false" : "true");
    modeUrlBtn.tabIndex = isFile ? -1 : 0;
    modeUrlBtn.className = isFile ? "mode-tab" : "mode-tab is-active";

    filePanel.hidden = !isFile;
    urlPanel.hidden = isFile;
    modeDescription.textContent = isFile ? FILE_MODE_DESCRIPTION : URL_MODE_DESCRIPTION;

    if (modeChanged) {
      clearError(errorBanner);
      clearAuditState();
    }

    if (moveFocus) {
      const target = isFile ? modeFileBtn : modeUrlBtn;
      if (target && typeof target.focus === "function") {
        target.focus();
      }
    }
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

  function handleTabKeydown(event) {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      setMode(activeMode === "file" ? "url" : "file", true);
    } else if (event.key === "Home") {
      event.preventDefault();
      setMode("file", true);
    } else if (event.key === "End") {
      event.preventDefault();
      setMode("url", true);
    }
  }

  function renderAuditSuccess(displayTarget, payload, cachedHtml, metaText, source, redirects = 0) {
    resultFilename.textContent = displayTarget;
    if (metaText) {
      resultMeta.textContent = metaText;
      resultMeta.hidden = false;
    } else {
      resultMeta.textContent = "";
      resultMeta.hidden = true;
    }
    renderCounts(resultCounts, payload);
    renderChecks(resultChecks, payload.checks);
    resultsSection.hidden = false;

    currentReportData = {
      date: formatAuditDate(),
      source,
      target: displayTarget,
      redirects,
      passed: payload.passed,
      missing: payload.missing,
      checks: payload.checks.map((check) => ({
        code: check.code,
        label: check.label,
        status: check.status,
        fix: check.fix || null,
      })),
    };
    currentPreviewReportData = null;

    const missingDescription = payload.checks.some(
      (check) => check.code === "missing_description" && check.status === "MISSING"
    );
    descriptionInput.value = "";
    updateCharCount();

    if (missingDescription) {
      previewSection.hidden = false;
      if (typeof cachedHtml === "string") {
        lastAuditedHtml = cachedHtml;
        lastAuditedFilename = displayTarget;
        previewUnavailableNote.textContent = "";
        previewUnavailableNote.hidden = true;
        previewForm.hidden = false;
      } else {
        lastAuditedHtml = null;
        lastAuditedFilename = null;
        previewUnavailableNote.textContent = PREVIEW_UNAVAILABLE_MESSAGE;
        previewUnavailableNote.hidden = false;
        previewForm.hidden = true;
      }
    } else {
      lastAuditedHtml = typeof cachedHtml === "string" ? cachedHtml : null;
      lastAuditedFilename = lastAuditedHtml !== null ? displayTarget : null;
      previewSection.hidden = true;
      previewUnavailableNote.textContent = "";
      previewUnavailableNote.hidden = true;
      previewForm.hidden = false;
    }

    clearPreviewOutput();
  }

  async function runFileAudit() {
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

    renderAuditSuccess(payload.filename, payload, decodedHtml, "", "file", 0);

    if (requestId === auditRequestId) {
      isAuditLoading = false;
      auditAbortController = null;
      runAuditBtn.disabled = false;
      runAuditBtn.textContent = "Run audit";
      updatePreviewButtonState();
    }
  }

  async function runUrlAudit() {
    const rawUrl = urlInput.value.trim();
    if (!rawUrl) {
      showError(errorBanner, "Please enter a public HTTP(S) URL.");
      return;
    }

    const requestId = ++auditRequestId;
    const controller = new AbortController();
    auditAbortController = controller;
    isAuditLoading = true;
    runAuditBtn.disabled = true;
    runAuditBtn.textContent = "Auditing…";
    updatePreviewButtonState();

    let response;
    try {
      response = await fetch("/api/audit-url", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: rawUrl }),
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
        payload.error || "URL audit failed. Please check the URL and try again."
      );
      return;
    }

    if (!payload || !Array.isArray(payload.checks)) {
      clearAuditState();
      showError(errorBanner, "Received an invalid response from the local ClickSEO server.");
      return;
    }

    const finalUrl = payload.final_url || payload.filename || rawUrl;
    const redirects = typeof payload.redirects === "number" ? payload.redirects : 0;
    const metaText =
      redirects > 0
        ? `Final URL after ${redirects} redirect${redirects === 1 ? "" : "s"}`
        : "Final audited URL";
    const cachedHtml = typeof payload.html === "string" ? payload.html : null;

    renderAuditSuccess(finalUrl, payload, cachedHtml, metaText, "url", redirects);

    if (requestId === auditRequestId) {
      isAuditLoading = false;
      auditAbortController = null;
      runAuditBtn.disabled = false;
      runAuditBtn.textContent = "Run audit";
      updatePreviewButtonState();
    }
  }

  modeFileBtn.addEventListener("click", () => setMode("file"));
  modeUrlBtn.addEventListener("click", () => setMode("url"));
  modeFileBtn.addEventListener("keydown", handleTabKeydown);
  modeUrlBtn.addEventListener("keydown", handleTabKeydown);

  fileInput.addEventListener("change", () => {
    clearError(errorBanner);
    clearAuditState();
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      selectedFileLabel.textContent = "No file selected";
      return;
    }
    selectedFileLabel.textContent = file.name;
  });

  urlInput.addEventListener("input", () => {
    clearError(errorBanner);
    clearAuditState();
  });

  descriptionInput.addEventListener("input", () => {
    clearPreviewOutput();
    updateCharCount();
  });

  auditForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError(errorBanner);
    clearAuditState();

    if (activeMode === "url") {
      await runUrlAudit();
    } else {
      await runFileAudit();
    }
  });

  previewForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearPreviewOutput();

    if (lastAuditedHtml === null || lastAuditedFilename === null) {
      showError(previewErrorBanner, "Run an audit first.");
      return;
    }

    if (!hasDescriptionText()) {
      return;
    }

    const requestMode = activeMode;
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
          source: requestMode,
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
        clearDownloadState();
        previewOutput.hidden = true;
        showError(previewErrorBanner, payload.error || "Preview failed.");
        return;
      }

      previewMetaTag.textContent = payload.meta_tag;
      renderCounts(previewCounts, payload.report);
      renderChecks(previewChecks, payload.report.checks);
      previewOutput.hidden = false;

      currentPreviewReportData = {
        description: descriptionInput.value,
        passed: payload.report.passed,
        missing: payload.report.missing,
        checks: payload.report.checks.map((check) => ({
          code: check.code,
          label: check.label,
          status: check.status,
        })),
      };
      renderPrintReport();

      clearDownloadState();
      downloadSection.hidden = false;

      if (requestMode !== "file") {
        downloadUnavailableNote.textContent = URL_DOWNLOAD_UNAVAILABLE_MESSAGE;
        downloadUnavailableNote.hidden = false;
      } else if (
        payload.downloadable === true &&
        typeof payload.fixed_html === "string" &&
        typeof payload.download_filename === "string"
      ) {
        approvedDownloadHtml = payload.fixed_html;
        approvedDownloadFilename = payload.download_filename;
        downloadControls.hidden = false;

        const remaining = Array.isArray(payload.report.checks)
          ? payload.report.checks
              .filter((check) => check.status === "MISSING")
              .map((check) => check.label)
          : [];
        if (remaining.length > 0) {
          downloadRemainingIssues.textContent =
            `Remaining issues in the fixed copy: ${remaining.join(", ")}. Only the missing meta description was added.`;
          downloadRemainingIssues.hidden = false;
        }
        updateDownloadButtonState();
      } else {
        downloadUnavailableNote.textContent =
          payload.download_reason || "Download is unavailable for this preview.";
        downloadUnavailableNote.hidden = false;
      }
    } catch (err) {
      if (requestId !== previewRequestId || (err && err.name === "AbortError")) {
        return;
      }
      clearDownloadState();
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

  approvalCheckbox.addEventListener("change", () => {
    updateDownloadButtonState();
  });

  downloadFixedBtn.addEventListener("click", () => {
    if (
      activeMode !== "file" ||
      !approvalCheckbox.checked ||
      approvedDownloadHtml === null ||
      approvedDownloadFilename === null
    ) {
      return;
    }

    const bytes = new TextEncoder().encode(approvedDownloadHtml);
    const blob = new Blob([bytes], { type: "text/html;charset=utf-8" });
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = approvedDownloadFilename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  });

  printReportBtn.addEventListener("click", () => {
    if (!currentReportData) {
      return;
    }
    renderPrintReport();
    if (typeof window !== "undefined" && typeof window.print === "function") {
      window.print();
    }
  });

  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("beforeprint", () => {
      renderPrintReport();
    });
  }

  updateCharCount();
  updatePreviewButtonState();
  updateDownloadButtonState();
  renderPrintReport();
})();
