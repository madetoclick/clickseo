(() => {
  const MAX_BYTES = 2 * 1024 * 1024;

  const modeFileBtn = document.getElementById("mode-file-btn");
  const modeUrlBtn = document.getElementById("mode-url-btn");
  const modeSiteBtn = document.getElementById("mode-site-btn");
  const modeDescription = document.getElementById("mode-description");
  const filePanel = document.getElementById("file-panel");
  const urlPanel = document.getElementById("url-panel");
  const sitePanel = document.getElementById("site-panel");

  const auditForm = document.getElementById("audit-form");
  const fileInput = document.getElementById("html-file");
  const urlInput = document.getElementById("url-input");
  const siteUrlInput = document.getElementById("site-url-input");
  const siteMaxPagesInput = document.getElementById("site-max-pages-input");
  const selectedFileLabel = document.getElementById("selected-file-label");
  const runAuditBtn = document.getElementById("run-audit-btn");
  const crawlStatusBanner = document.getElementById("crawl-status-banner");
  const errorBanner = document.getElementById("error-banner");

  const siteResultsSection = document.getElementById("site-results-section");
  const siteResultUrl = document.getElementById("site-result-url");
  const siteResultMeta = document.getElementById("site-result-meta");
  const siteResultCounts = document.getElementById("site-result-counts");
  const siteSkippedSummary = document.getElementById("site-skipped-summary");
  const siteCoverageBanner = document.getElementById("site-coverage-banner");
  const siteBrokenLinksSection = document.getElementById("site-broken-links-section");
  const siteBrokenLinksCount = document.getElementById("site-broken-links-count");
  const siteBrokenLinksEmpty = document.getElementById("site-broken-links-empty");
  const siteBrokenLinksNote = document.getElementById("site-broken-links-note");
  const siteBrokenLinksList = document.getElementById("site-broken-links-list");
  const siteResultPages = document.getElementById("site-result-pages");
  const sitePrintReportBtn = document.getElementById("site-print-report-btn");

  const resultsSection = document.getElementById("results-section");
  const resultFilename = document.getElementById("result-filename");
  const resultMeta = document.getElementById("result-meta");
  const resultCounts = document.getElementById("result-counts");
  const resultChecks = document.getElementById("result-checks");
  const printReportBtn = document.getElementById("print-report-btn");

  const printReport = document.getElementById("print-report");
  const reportTitle = document.getElementById("report-title");
  const reportScope = document.getElementById("report-scope");
  const reportDate = document.getElementById("report-date");
  const reportSource = document.getElementById("report-source");
  const reportTargetLabel = document.getElementById("report-target-label");
  const reportTarget = document.getElementById("report-target");
  const reportRedirectRow = document.getElementById("report-redirect-row");
  const reportRedirects = document.getElementById("report-redirects");
  const reportLimitRow = document.getElementById("report-limit-row");
  const reportLimit = document.getElementById("report-limit");
  const reportAttemptsRow = document.getElementById("report-attempts-row");
  const reportAttempts = document.getElementById("report-attempts");
  const reportDelayRow = document.getElementById("report-delay-row");
  const reportDelay = document.getElementById("report-delay");
  const reportSummary = document.getElementById("report-summary");
  const reportSkippedRow = document.getElementById("report-skipped-row");
  const reportSkipped = document.getElementById("report-skipped");
  const reportSiteCoverage = document.getElementById("report-site-coverage");
  const reportChecksSection = document.getElementById("report-checks-section");
  const reportChecks = document.getElementById("report-checks");
  const reportSiteBrokenSection = document.getElementById("report-site-broken-section");
  const reportSiteBrokenHeading = document.getElementById("report-site-broken-heading");
  const reportSiteBrokenEmpty = document.getElementById("report-site-broken-empty");
  const reportSiteBrokenNote = document.getElementById("report-site-broken-note");
  const reportSiteBrokenList = document.getElementById("report-site-broken-list");
  const reportSiteAuditedSection = document.getElementById("report-site-audited-section");
  const reportSiteAuditedHeading = document.getElementById("report-site-audited-heading");
  const reportSiteAuditedList = document.getElementById("report-site-audited-list");
  const reportSiteFailedSection = document.getElementById("report-site-failed-section");
  const reportSiteFailedHeading = document.getElementById("report-site-failed-heading");
  const reportSiteFailedList = document.getElementById("report-site-failed-list");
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
    "Choose a local UTF-8 HTML file (up to 2 MiB) to check its title, meta description, H1, canonical URL, and indexability signals. Uploaded HTML is inspected as text only—never executed, rendered, or saved.";
  const URL_MODE_DESCRIPTION =
    "Checks one page's HTML and X-Robots-Tag headers. JavaScript is not run. Canonical targets are not fetched.";
  const SITE_MODE_DESCRIPTION =
    "Checks linked pages on the same origin only (1–10 pages), not the entire site. Respects robots.txt and crawl delays. Checks HTML and X-Robots-Tag headers without running JavaScript or fetching canonical targets. Leaving this tab may not stop a crawl already running on the server.";

  const MODE_ORDER = ["file", "url", "site"];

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
  let lastAuditedPageUrl = null;
  let lastAuditedXRobotsTags = null;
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
  let currentSiteReportData = null;

  const SINGLE_REPORT_SCOPE =
    "Read-only check of Title, Meta description, H1, Canonical URL, and Indexability signals. JavaScript is not executed. Canonical targets are not fetched and indexing is not inferred from robots.txt.";
  const SITE_REPORT_SCOPE =
    "Limited same-origin crawl (not a full-site audit). Checks server-returned HTML and X-Robots-Tag headers for Title, Meta description, H1, Canonical URL, and Indexability signals. JavaScript is not executed, canonical targets are not fetched, and indexing is not inferred from robots.txt.";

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
      return cleaned.split(/[?#]/, 1)[0].replace(/(:\/\/)[^/?#@\s]+@/, "$1");
    }
  }

  function sanitizeReportError(rawError) {
    const cleaned = stripControlChars(rawError).trim();
    return cleaned.replace(/https?:\/\/[^\s<>'"]+/gi, (match) => {
      const trailing = match.match(/[.,;:!?)]+$/);
      const suffix = trailing ? trailing[0] : "";
      const urlPart = suffix ? match.slice(0, -suffix.length) : match;
      return `${sanitizeReportUrl(urlPart)}${suffix}`;
    });
  }

  function formatAuditDate(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function statusClass(status, isPrint = false) {
    if (status === "PASS") {
      return isPrint ? "print-status print-status-pass" : "status-badge status-pass";
    }
    if (status === "REVIEW") {
      return isPrint ? "print-status print-status-review" : "status-badge status-review";
    }
    return isPrint ? "print-status print-status-missing" : "status-badge status-missing";
  }

  function formatReportSummary(report) {
    const parts = [`${report.passed} passed`, `${report.missing} missing`];
    if (typeof report.review === "number" && report.review > 0) {
      parts.push(`${report.review} to review`);
    } else if (typeof report.review === "number") {
      parts.push("0 to review");
    }
    return parts.join(", ");
  }

  function renderCompactReportChecks(container, checks) {
    container.textContent = "";
    for (const check of checks) {
      const item = document.createElement("li");
      item.className = "print-compact-item";

      const label = document.createElement("span");
      label.textContent = stripControlChars(check.label);

      const status = document.createElement("span");
      status.className = statusClass(check.status, true);
      status.textContent = check.status;

      item.append(label, status);
      container.append(item);
    }
  }

  function resetPrintMetaRows() {
    reportRedirectRow.hidden = true;
    reportRedirects.textContent = "";
    reportLimitRow.hidden = true;
    reportLimit.textContent = "";
    reportAttemptsRow.hidden = true;
    reportAttempts.textContent = "";
    reportDelayRow.hidden = true;
    reportDelay.textContent = "";
    reportSkippedRow.hidden = true;
    reportSkipped.textContent = "";
    reportSiteCoverage.hidden = true;
    reportSiteCoverage.textContent = "";
    reportSiteCoverage.className = "print-coverage-note";
  }

  const NO_BROKEN_LINKS_MESSAGE =
    "No broken internal links detected in checked pages.";
  const LINK_TRACKING_TRUNCATED_MESSAGE =
    "Link source tracking reached its safety limit; some targets or source pages may be omitted.";

  function formatBrokenTargetLabel(broken) {
    const shownUrl = sanitizeReportUrl(broken.url || "");
    if (broken.final_url) {
      return `${shownUrl} → ${sanitizeReportUrl(broken.final_url)}`;
    }
    return shownUrl;
  }

  function formatBrokenSourcesText(broken) {
    const sources = Array.isArray(broken.source_pages)
      ? broken.source_pages.map((source) => sanitizeReportUrl(source))
      : [];
    const total = typeof broken.source_count === "number" ? broken.source_count : sources.length;
    if (broken.sources_truncated) {
      return `Linked from (${total}; showing first ${sources.length}): ${sources.join(", ")}`;
    }
    return `Linked from (${total}): ${sources.join(", ")}`;
  }

  function renderSitePrintReport() {
    const data = currentSiteReportData;
    reportTitle.textContent = "Multi-Page SEO Audit Report";
    reportScope.textContent = SITE_REPORT_SCOPE;
    reportDate.textContent = data.date;
    reportSource.textContent = "Website crawl (limited)";
    reportTargetLabel.textContent = "Starting URL";
    reportTarget.textContent = sanitizeReportUrl(data.start_url);

    resetPrintMetaRows();
    reportLimit.textContent = `${data.max_pages} page${data.max_pages === 1 ? "" : "s"}`;
    reportLimitRow.hidden = false;
    reportAttempts.textContent = `${data.attempts} of ${data.max_pages}`;
    reportAttemptsRow.hidden = false;
    if (typeof data.crawl_delay === "number" && data.crawl_delay > 0) {
      reportDelay.textContent = `${data.crawl_delay}s`;
      reportDelayRow.hidden = false;
    }

    reportSummary.textContent = `${data.audited} audited, ${data.skipped} skipped, ${data.failed} failed`;
    if (Array.isArray(data.skipped_reasons) && data.skipped_reasons.length > 0) {
      const parts = data.skipped_reasons.map(
        (entry) => `${entry.count} ${stripControlChars(entry.label || entry.reason)}`
      );
      reportSkipped.textContent = parts.join(", ");
      reportSkippedRow.hidden = false;
    }

    if (data.coverage_message) {
      reportSiteCoverage.textContent = sanitizeReportError(data.coverage_message);
      reportSiteCoverage.className = data.coverage_partial
        ? "print-coverage-note"
        : "print-coverage-note is-info";
      reportSiteCoverage.hidden = false;
    }

    // Hide single-page report sections and fix preview.
    reportChecksSection.hidden = true;
    reportChecks.textContent = "";
    reportPreviewSection.hidden = true;
    reportProposedDescription.textContent = "";
    reportBeforeSummary.textContent = "";
    reportBeforeChecks.textContent = "";
    reportAfterSummary.textContent = "";
    reportAfterChecks.textContent = "";

    const auditedPages = data.pages.filter((page) => page.status !== "failed");
    const failedPages = data.pages.filter((page) => page.status === "failed");
    const brokenLinks = Array.isArray(data.broken_links) ? data.broken_links : [];

    reportSiteBrokenList.textContent = "";
    reportSiteBrokenEmpty.textContent = "";
    reportSiteBrokenEmpty.hidden = true;
    reportSiteBrokenNote.textContent = "";
    reportSiteBrokenNote.hidden = true;
    if (brokenLinks.length > 0) {
      const targetWord = brokenLinks.length === 1 ? "target" : "targets";
      reportSiteBrokenHeading.textContent =
        `Broken internal links (${brokenLinks.length} distinct ${targetWord})`;
      for (const broken of brokenLinks) {
        const card = document.createElement("li");
        card.className = "print-site-page-card print-site-failed-card";

        const head = document.createElement("div");
        head.className = "print-check-head";

        const urlEl = document.createElement("span");
        urlEl.className = "print-site-page-url print-wrap";
        urlEl.textContent = formatBrokenTargetLabel(broken);

        const badge = document.createElement("span");
        badge.className = "print-status print-status-missing";
        badge.textContent = `HTTP ${broken.status_code}`;

        head.append(urlEl, badge);
        card.append(head);

        const sources = document.createElement("p");
        sources.className = "print-broken-sources print-wrap";
        sources.textContent = formatBrokenSourcesText(broken);
        card.append(sources);

        reportSiteBrokenList.append(card);
      }
    } else {
      reportSiteBrokenHeading.textContent = "Broken internal links (0 distinct targets)";
      reportSiteBrokenEmpty.textContent = NO_BROKEN_LINKS_MESSAGE;
      reportSiteBrokenEmpty.hidden = false;
    }
    if (data.link_tracking_truncated) {
      reportSiteBrokenNote.textContent = LINK_TRACKING_TRUNCATED_MESSAGE;
      reportSiteBrokenNote.hidden = false;
    }
    reportSiteBrokenSection.hidden = false;

    reportSiteAuditedList.textContent = "";
    if (auditedPages.length > 0) {
      reportSiteAuditedHeading.textContent = `Audited pages (${auditedPages.length})`;
      for (const page of auditedPages) {
        const card = document.createElement("li");
        card.className = "print-site-page-card";

        const head = document.createElement("div");
        head.className = "print-check-head";

        const urlEl = document.createElement("span");
        urlEl.className = "print-site-page-url print-wrap";
        urlEl.textContent = sanitizeReportUrl(page.url);

        const badge = document.createElement("span");
        badge.className = "print-status print-status-pass";
        badge.textContent = "AUDITED";

        head.append(urlEl, badge);
        card.append(head);

        if (Array.isArray(page.checks)) {
          const badgesRow = document.createElement("div");
          badgesRow.className = "print-site-check-badges";
          const fixes = [];
          const details = [];
          for (const check of page.checks) {
            const statusEl = document.createElement("span");
            statusEl.className = statusClass(check.status, true);
            statusEl.textContent = `${stripControlChars(check.label)}: ${stripControlChars(check.status)}`;
            badgesRow.append(statusEl);
            if (check.status === "MISSING" && check.fix) {
              fixes.push(`${stripControlChars(check.label)}: ${stripControlChars(check.fix)}`);
            } else if (check.status === "REVIEW" && check.detail) {
              details.push(`${stripControlChars(check.label)}: ${sanitizeReportError(check.detail)}`);
            }
          }
          card.append(badgesRow);

          if (fixes.length > 0) {
            const fixList = document.createElement("ul");
            fixList.className = "print-site-fixes";
            for (const fixText of fixes) {
              const li = document.createElement("li");
              li.textContent = fixText;
              fixList.append(li);
            }
            card.append(fixList);
          }

          if (details.length > 0) {
            const detailList = document.createElement("ul");
            detailList.className = "print-site-details";
            for (const detailText of details) {
              const li = document.createElement("li");
              li.textContent = detailText;
              detailList.append(li);
            }
            card.append(detailList);
          }
        }

        reportSiteAuditedList.append(card);
      }
      reportSiteAuditedSection.hidden = false;
    } else {
      reportSiteAuditedSection.hidden = true;
    }

    reportSiteFailedList.textContent = "";
    if (failedPages.length > 0) {
      reportSiteFailedHeading.textContent = `Failed pages (${failedPages.length})`;
      for (const page of failedPages) {
        const card = document.createElement("li");
        card.className = "print-site-page-card print-site-failed-card";

        const head = document.createElement("div");
        head.className = "print-check-head";

        const urlEl = document.createElement("span");
        urlEl.className = "print-site-page-url print-wrap";
        urlEl.textContent = sanitizeReportUrl(page.url);

        const badge = document.createElement("span");
        badge.className = "print-status print-status-missing";
        badge.textContent = "FAILED";

        head.append(urlEl, badge);
        card.append(head);

        const reason = document.createElement("p");
        reason.className = "print-check-fix print-wrap";
        reason.textContent = `Error: ${sanitizeReportError(page.error || "Request failed.")}`;
        card.append(reason);

        reportSiteFailedList.append(card);
      }
      reportSiteFailedSection.hidden = false;
    } else {
      reportSiteFailedSection.hidden = true;
    }

    printReport.hidden = false;
    printReportBtn.hidden = true;
    printReportBtn.disabled = true;
    sitePrintReportBtn.hidden = false;
    sitePrintReportBtn.disabled = false;
  }

  function renderPrintReport() {
    if (currentSiteReportData) {
      renderSitePrintReport();
      return;
    }

    sitePrintReportBtn.hidden = true;
    sitePrintReportBtn.disabled = true;
    reportSiteBrokenSection.hidden = true;
    reportSiteBrokenList.textContent = "";
    reportSiteBrokenEmpty.textContent = "";
    reportSiteBrokenEmpty.hidden = true;
    reportSiteBrokenNote.textContent = "";
    reportSiteBrokenNote.hidden = true;
    reportSiteAuditedSection.hidden = true;
    reportSiteAuditedList.textContent = "";
    reportSiteFailedSection.hidden = true;
    reportSiteFailedList.textContent = "";

    if (!currentReportData) {
      printReport.hidden = true;
      resetPrintMetaRows();
      reportChecks.textContent = "";
      reportBeforeChecks.textContent = "";
      reportAfterChecks.textContent = "";
      reportPreviewSection.hidden = true;
      printReportBtn.hidden = true;
      printReportBtn.disabled = true;
      return;
    }

    reportTitle.textContent = "SEO Audit Report";
    reportScope.textContent = SINGLE_REPORT_SCOPE;
    reportChecksSection.hidden = false;
    resetPrintMetaRows();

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
    }

    const originalSummary = formatReportSummary(currentReportData);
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
      status.className = statusClass(check.status, true);
      status.textContent = check.status;

      head.append(label, status);
      item.append(head);

      if (check.detail) {
        const detail = document.createElement("p");
        detail.className = "print-check-detail print-wrap";
        detail.textContent = sanitizeReportError(check.detail);
        item.append(detail);
      }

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
      reportAfterSummary.textContent = formatReportSummary(currentPreviewReportData);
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
    currentSiteReportData = null;
    renderPrintReport();
  }

  function showError(target, message) {
    target.textContent = sanitizeReportError(message);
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

  function clearCrawlStatus() {
    crawlStatusBanner.textContent = "";
    crawlStatusBanner.hidden = true;
  }

  function clearSiteResults() {
    siteResultsSection.hidden = true;
    siteResultUrl.textContent = "";
    siteResultMeta.textContent = "";
    siteResultMeta.hidden = true;
    siteResultCounts.textContent = "";
    siteSkippedSummary.textContent = "";
    siteSkippedSummary.hidden = true;
    siteCoverageBanner.textContent = "";
    siteCoverageBanner.hidden = true;
    siteCoverageBanner.className = "alert alert-info";
    siteBrokenLinksSection.hidden = true;
    siteBrokenLinksCount.textContent = "";
    siteBrokenLinksCount.className = "count-badge count-neutral";
    siteBrokenLinksEmpty.textContent = "";
    siteBrokenLinksEmpty.hidden = true;
    siteBrokenLinksNote.textContent = "";
    siteBrokenLinksNote.hidden = true;
    siteBrokenLinksList.textContent = "";
    siteResultPages.textContent = "";
  }

  function cancelPendingAudit() {
    auditRequestId += 1;
    if (auditAbortController) {
      auditAbortController.abort();
      auditAbortController = null;
    }
    isAuditLoading = false;
    clearCrawlStatus();
    runAuditBtn.disabled = false;
    runAuditBtn.textContent = "Run audit";
  }

  function clearAuditState() {
    cancelPendingAudit();
    lastAuditedHtml = null;
    lastAuditedFilename = null;
    lastAuditedPageUrl = null;
    lastAuditedXRobotsTags = null;
    clearReportState();
    clearSiteResults();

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
    if (!MODE_ORDER.includes(nextMode)) {
      return;
    }
    const modeChanged = activeMode !== nextMode;
    activeMode = nextMode;

    const tabMap = {
      file: modeFileBtn,
      url: modeUrlBtn,
      site: modeSiteBtn,
    };
    for (const mode of MODE_ORDER) {
      const btn = tabMap[mode];
      const active = activeMode === mode;
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.tabIndex = active ? 0 : -1;
      btn.className = active ? "mode-tab is-active" : "mode-tab";
    }

    filePanel.hidden = activeMode !== "file";
    urlPanel.hidden = activeMode !== "url";
    sitePanel.hidden = activeMode !== "site";

    if (activeMode === "file") {
      modeDescription.textContent = FILE_MODE_DESCRIPTION;
    } else if (activeMode === "url") {
      modeDescription.textContent = URL_MODE_DESCRIPTION;
    } else {
      modeDescription.textContent = SITE_MODE_DESCRIPTION;
    }

    if (modeChanged) {
      clearError(errorBanner);
      clearAuditState();
    }

    if (moveFocus) {
      const target = tabMap[activeMode];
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

    if (typeof report.review === "number") {
      const reviewBadge = document.createElement("span");
      reviewBadge.className = "count-badge count-review";
      reviewBadge.textContent = `${report.review} to review`;
      container.append(reviewBadge);
    }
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
      status.className = statusClass(check.status, false);
      status.textContent = check.status;

      head.append(label, status);
      item.append(head);

      if (check.detail) {
        const detail = document.createElement("p");
        detail.className = "check-detail";
        detail.textContent = sanitizeReportError(check.detail);
        item.append(detail);
      }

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
    const idx = MODE_ORDER.indexOf(activeMode);
    if (event.key === "ArrowRight") {
      event.preventDefault();
      setMode(MODE_ORDER[(idx + 1) % MODE_ORDER.length], true);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      setMode(MODE_ORDER[(idx - 1 + MODE_ORDER.length) % MODE_ORDER.length], true);
    } else if (event.key === "Home") {
      event.preventDefault();
      setMode(MODE_ORDER[0], true);
    } else if (event.key === "End") {
      event.preventDefault();
      setMode(MODE_ORDER[MODE_ORDER.length - 1], true);
    }
  }

  function renderAuditSuccess(
    displayTarget,
    payload,
    cachedHtml,
    metaText,
    source,
    redirects = 0,
    pageUrl = null,
    xRobotsTags = null
  ) {
    resultFilename.textContent =
      source === "url" ? sanitizeReportUrl(displayTarget) : displayTarget;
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
      review: typeof payload.review === "number" ? payload.review : undefined,
      checks: payload.checks.map((check) => ({
        code: check.code,
        label: check.label,
        status: check.status,
        detail: check.detail || null,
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
        lastAuditedPageUrl = source === "url" ? pageUrl : null;
        lastAuditedXRobotsTags =
          source === "url" && Array.isArray(xRobotsTags) ? xRobotsTags.slice() : null;
        previewUnavailableNote.textContent = "";
        previewUnavailableNote.hidden = true;
        previewForm.hidden = false;
      } else {
        lastAuditedHtml = null;
        lastAuditedFilename = null;
        lastAuditedPageUrl = null;
        lastAuditedXRobotsTags = null;
        previewUnavailableNote.textContent = PREVIEW_UNAVAILABLE_MESSAGE;
        previewUnavailableNote.hidden = false;
        previewForm.hidden = true;
      }
    } else {
      lastAuditedHtml = typeof cachedHtml === "string" ? cachedHtml : null;
      lastAuditedFilename = lastAuditedHtml !== null ? displayTarget : null;
      lastAuditedPageUrl = source === "url" && lastAuditedHtml !== null ? pageUrl : null;
      lastAuditedXRobotsTags =
        source === "url" && lastAuditedHtml !== null && Array.isArray(xRobotsTags)
          ? xRobotsTags.slice()
          : null;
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
    const xRobotsTags = Array.isArray(payload.x_robots_tags) ? payload.x_robots_tags : [];

    renderAuditSuccess(
      finalUrl,
      payload,
      cachedHtml,
      metaText,
      "url",
      redirects,
      finalUrl,
      xRobotsTags
    );

    if (requestId === auditRequestId) {
      isAuditLoading = false;
      auditAbortController = null;
      runAuditBtn.disabled = false;
      runAuditBtn.textContent = "Run audit";
      updatePreviewButtonState();
    }
  }

  function renderSiteBadge(className, text) {
    const badge = document.createElement("span");
    badge.className = className;
    badge.textContent = text;
    return badge;
  }

  function renderSiteAuditSuccess(payload) {
    siteResultUrl.textContent = sanitizeReportUrl(payload.start_url || "");
    if (typeof payload.crawl_delay === "number" && payload.crawl_delay > 0) {
      siteResultMeta.textContent = `Crawl delay respected: ${payload.crawl_delay}s`;
      siteResultMeta.hidden = false;
    } else {
      siteResultMeta.textContent = "";
      siteResultMeta.hidden = true;
    }

    siteResultCounts.textContent = "";
    siteResultCounts.append(
      renderSiteBadge("count-badge count-pass", `${payload.audited} audited`),
      renderSiteBadge("count-badge count-neutral", `${payload.skipped} skipped`),
      renderSiteBadge("count-badge count-miss", `${payload.failed} failed`),
      renderSiteBadge("count-badge count-neutral", `${payload.attempts}/${payload.max_pages} attempts`)
    );

    if (Array.isArray(payload.skipped_reasons) && payload.skipped_reasons.length > 0) {
      const parts = payload.skipped_reasons.map(
        (entry) => `${entry.count} ${stripControlChars(entry.label || entry.reason)}`
      );
      siteSkippedSummary.textContent = `Skipped breakdown: ${parts.join(", ")}`;
      siteSkippedSummary.hidden = false;
    } else {
      siteSkippedSummary.textContent = "";
      siteSkippedSummary.hidden = true;
    }

    siteCoverageBanner.textContent = sanitizeReportError(payload.coverage_message || "");
    siteCoverageBanner.className = payload.coverage_partial ? "alert alert-warn" : "alert alert-info";
    siteCoverageBanner.hidden = !siteCoverageBanner.textContent;

    const brokenLinks = Array.isArray(payload.broken_links) ? payload.broken_links : [];
    const brokenCount =
      typeof payload.broken_links_count === "number"
        ? payload.broken_links_count
        : brokenLinks.length;
    siteBrokenLinksList.textContent = "";
    siteBrokenLinksEmpty.textContent = "";
    siteBrokenLinksEmpty.hidden = true;
    siteBrokenLinksNote.textContent = "";
    siteBrokenLinksNote.hidden = true;
    const targetWord = brokenCount === 1 ? "target" : "targets";
    siteBrokenLinksCount.textContent = `${brokenCount} distinct ${targetWord}`;
    siteBrokenLinksCount.className =
      brokenCount > 0 ? "count-badge count-miss" : "count-badge count-pass";
    if (brokenLinks.length > 0) {
      for (const broken of brokenLinks) {
        const item = document.createElement("li");
        item.className = "check-item";

        const head = document.createElement("div");
        head.className = "check-item-head";

        const urlText = document.createElement("span");
        urlText.className = "site-page-url";
        urlText.textContent = formatBrokenTargetLabel(broken);

        const statusBadge = renderSiteBadge(
          "status-badge status-missing",
          `HTTP ${broken.status_code}`
        );

        head.append(urlText, statusBadge);
        item.append(head);

        const sources = document.createElement("p");
        sources.className = "site-broken-sources";
        sources.textContent = formatBrokenSourcesText(broken);
        item.append(sources);

        siteBrokenLinksList.append(item);
      }
    } else {
      siteBrokenLinksEmpty.textContent = NO_BROKEN_LINKS_MESSAGE;
      siteBrokenLinksEmpty.hidden = false;
    }
    if (payload.link_tracking_truncated) {
      siteBrokenLinksNote.textContent = LINK_TRACKING_TRUNCATED_MESSAGE;
      siteBrokenLinksNote.hidden = false;
    }
    siteBrokenLinksSection.hidden = false;

    siteResultPages.textContent = "";
    for (const page of payload.pages) {
      const item = document.createElement("li");
      item.className = "check-item";

      const head = document.createElement("div");
      head.className = "check-item-head";

      const urlText = document.createElement("span");
      urlText.className = "site-page-url";
      urlText.textContent = sanitizeReportUrl(page.url || "");

      const isFailed = page.status === "failed";
      const pageBadge = renderSiteBadge(
        isFailed ? "status-badge status-missing" : "status-badge status-pass",
        isFailed ? "FAILED" : "AUDITED"
      );

      head.append(urlText, pageBadge);
      item.append(head);

      if (isFailed) {
        const errText = document.createElement("p");
        errText.className = "check-fix";
        errText.textContent = `Error: ${sanitizeReportError(page.error || "Request failed.")}`;
        item.append(errText);
      } else if (Array.isArray(page.checks)) {
        const checksRow = document.createElement("div");
        checksRow.className = "site-page-checks";
        const fixes = [];
        const details = [];
        for (const check of page.checks) {
          checksRow.append(
            renderSiteBadge(
              statusClass(check.status, false),
              `${stripControlChars(check.label)}: ${stripControlChars(check.status)}`
            )
          );
          if (check.status === "MISSING" && check.fix) {
            fixes.push(`${stripControlChars(check.label)}: ${stripControlChars(check.fix)}`);
          } else if (check.status === "REVIEW" && check.detail) {
            details.push(`${stripControlChars(check.label)}: ${sanitizeReportError(check.detail)}`);
          }
        }
        item.append(checksRow);

        if (fixes.length > 0) {
          const fixList = document.createElement("ul");
          fixList.className = "site-page-fixes";
          for (const fixText of fixes) {
            const fixItem = document.createElement("li");
            fixItem.textContent = fixText;
            fixList.append(fixItem);
          }
          item.append(fixList);
        }

        if (details.length > 0) {
          const detailList = document.createElement("ul");
          detailList.className = "site-page-details";
          for (const detailText of details) {
            const detailItem = document.createElement("li");
            detailItem.textContent = detailText;
            detailList.append(detailItem);
          }
          item.append(detailList);
        }
      }

      siteResultPages.append(item);
    }

    // Keep single-page results, fix preview, and download controls hidden in crawl mode.
    resultsSection.hidden = true;
    previewSection.hidden = true;
    currentReportData = null;
    currentPreviewReportData = null;
    currentSiteReportData = {
      date: formatAuditDate(),
      start_url: payload.start_url || "",
      max_pages: payload.max_pages,
      attempts: payload.attempts,
      audited: payload.audited,
      skipped: payload.skipped,
      failed: payload.failed,
      crawl_delay: typeof payload.crawl_delay === "number" ? payload.crawl_delay : 0,
      skipped_reasons: Array.isArray(payload.skipped_reasons) ? payload.skipped_reasons : [],
      coverage_partial: Boolean(payload.coverage_partial),
      coverage_message: payload.coverage_message || "",
      link_tracking_truncated: Boolean(payload.link_tracking_truncated),
      broken_links: brokenLinks.map((broken) => ({
        url: broken.url || "",
        status_code: broken.status_code,
        final_url: broken.final_url || null,
        source_pages: Array.isArray(broken.source_pages) ? broken.source_pages.slice() : [],
        source_count:
          typeof broken.source_count === "number"
            ? broken.source_count
            : Array.isArray(broken.source_pages)
              ? broken.source_pages.length
              : 0,
        sources_truncated: Boolean(broken.sources_truncated),
      })),
      pages: payload.pages.map((page) => ({
        url: page.url || "",
        status: page.status,
        error: page.error || null,
        checks: Array.isArray(page.checks)
          ? page.checks.map((check) => ({
              code: check.code,
              label: check.label,
              status: check.status,
              detail: check.detail || null,
              fix: check.fix || null,
            }))
          : [],
      })),
    };
    renderPrintReport();
    siteResultsSection.hidden = false;
  }

  async function runSiteAudit() {
    const rawUrl = siteUrlInput.value.trim();
    if (!rawUrl) {
      showError(errorBanner, "Please enter a public HTTP(S) starting URL.");
      return;
    }

    const rawLimit = siteMaxPagesInput.value.trim();
    const maxPages = rawLimit === "" ? 10 : Number(rawLimit);
    if (!Number.isInteger(maxPages) || maxPages < 1 || maxPages > 10) {
      showError(errorBanner, "Page limit must be a whole number between 1 and 10.");
      return;
    }

    const requestId = ++auditRequestId;
    const controller = new AbortController();
    auditAbortController = controller;
    isAuditLoading = true;
    runAuditBtn.disabled = true;
    runAuditBtn.textContent = "Crawling…";
    crawlStatusBanner.textContent =
      `Crawling up to ${maxPages} linked same-origin page${maxPages === 1 ? "" : "s"}… ` +
      "Leaving this tab may not stop a crawl already running on the server.";
    crawlStatusBanner.hidden = false;
    updatePreviewButtonState();

    let response;
    try {
      response = await fetch("/api/audit-site", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: rawUrl, max_pages: maxPages }),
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
        payload.error || "Website crawl failed. Please check the URL and try again."
      );
      return;
    }

    if (!payload || !Array.isArray(payload.pages)) {
      clearAuditState();
      showError(errorBanner, "Received an invalid response from the local ClickSEO server.");
      return;
    }

    clearCrawlStatus();
    renderSiteAuditSuccess(payload);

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
  modeSiteBtn.addEventListener("click", () => setMode("site"));
  modeFileBtn.addEventListener("keydown", handleTabKeydown);
  modeUrlBtn.addEventListener("keydown", handleTabKeydown);
  modeSiteBtn.addEventListener("keydown", handleTabKeydown);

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

  siteUrlInput.addEventListener("input", () => {
    clearError(errorBanner);
    clearAuditState();
  });

  siteMaxPagesInput.addEventListener("input", () => {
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

    if (activeMode === "site") {
      await runSiteAudit();
    } else if (activeMode === "url") {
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
      const requestBody = {
        source: requestMode,
        filename: lastAuditedFilename,
        html: lastAuditedHtml,
        description: descriptionInput.value,
      };
      if (requestMode === "url") {
        if (typeof lastAuditedPageUrl === "string" && lastAuditedPageUrl.length > 0) {
          requestBody.page_url = lastAuditedPageUrl;
        }
        if (Array.isArray(lastAuditedXRobotsTags)) {
          requestBody.x_robots_tags = lastAuditedXRobotsTags;
        }
      }

      const response = await fetch("/api/preview-fix", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestBody),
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
        review: typeof payload.report.review === "number" ? payload.report.review : undefined,
        checks: payload.report.checks.map((check) => ({
          code: check.code,
          label: check.label,
          status: check.status,
          detail: check.detail || null,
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

        const remainingMissing = Array.isArray(payload.report.checks)
          ? payload.report.checks
              .filter((check) => check.status === "MISSING")
              .map((check) => check.label)
          : [];
        const reviewItems = Array.isArray(payload.report.checks)
          ? payload.report.checks
              .filter((check) => check.status === "REVIEW")
              .map((check) => check.label)
          : [];
        const notes = [];
        if (remainingMissing.length > 0) {
          notes.push(`Remaining missing fields in the fixed copy: ${remainingMissing.join(", ")}.`);
        }
        if (reviewItems.length > 0) {
          notes.push(`Items to review: ${reviewItems.join(", ")}.`);
        }
        if (notes.length > 0) {
          downloadRemainingIssues.textContent =
            `${notes.join(" ")} Only the missing meta description was added.`;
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

  sitePrintReportBtn.addEventListener("click", () => {
    if (!currentSiteReportData) {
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
