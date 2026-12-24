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

  function showError(target, message) {
    target.textContent = message;
    target.hidden = false;
  }

  function clearError(target) {
    target.textContent = "";
    target.hidden = true;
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
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      selectedFileLabel.textContent = "No file selected";
      return;
    }
    selectedFileLabel.textContent = file.name;
  });

  descriptionInput.addEventListener("input", () => {
    clearError(previewErrorBanner);
    updateCharCount();
  });

  auditForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError(errorBanner);
    clearError(previewErrorBanner);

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
        previewOutput.hidden = true;
        lastAuditedHtml = null;
        lastAuditedFilename = null;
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
      previewOutput.hidden = true;
      descriptionInput.value = "";
      updateCharCount();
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

    previewFixBtn.disabled = true;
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
      });

      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        previewOutput.hidden = true;
        showError(previewErrorBanner, payload.error || "Preview failed.");
        return;
      }

      previewMetaTag.textContent = payload.meta_tag;
      renderCounts(previewCounts, payload.report);
      renderChecks(previewChecks, payload.report.checks);
      previewOutput.hidden = false;
    } catch (_err) {
      showError(previewErrorBanner, "Could not reach the local ClickSEO server.");
    } finally {
      previewFixBtn.disabled = false;
      previewFixBtn.textContent = "Preview fix";
    }
  });

  updateCharCount();
})();
