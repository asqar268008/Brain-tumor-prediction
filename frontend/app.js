/**
 * NeuroScan AI - Clinical MRI Diagnostic Suite
 * Frontend Application Controller:
 *  - Auto-predict on valid MRI image upload
 *  - Rich class classification & clinical details view
 *  - Dedicated /report preview & download center (PDF / Print / JSON)
 */

const API_BASE_URL = window.location.origin;
const REPORT_STORAGE_KEY = 'neuroscan_active_report';
const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
const SUPPORTED_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp']);

const CLASS_ORDER = ['glioma', 'meningioma', 'pituitary', 'notumor'];
const CLASS_LABELS = {
  glioma: 'Glioma (Intra-axial Tumor)',
  meningioma: 'Meningioma (Extra-axial Tumor)',
  pituitary: 'Pituitary Adenoma (Sellar Tumor)',
  notumor: 'Normal Tissue (No Tumor Detected)'
};

// Views & Navigation
const brandHomeLink = document.getElementById('brandHomeLink');
const workspaceView = document.getElementById('workspaceView');
const reportPageView = document.getElementById('reportPageView');

// Upload & Preview Elements
const dropzone = document.getElementById('dropzone');
const fileInput = document.getElementById('fileInput');
const previewContainer = document.getElementById('previewContainer');
const previewImage = document.getElementById('previewImage');
const previewDimensions = document.getElementById('previewDimensions');
const previewSize = document.getElementById('previewSize');
const removeImageBtn = document.getElementById('removeImageBtn');
const scanCard = document.getElementById('scanCard');
const analyzingBanner = document.getElementById('analyzingBanner');
const errorAlert = document.getElementById('errorAlert');
const errorMessage = document.getElementById('errorMessage');

// Workspace Result Elements
const placeholderState = document.getElementById('placeholderState');
const resultHeaderActions = document.getElementById('resultHeaderActions');
const resultDetailView = document.getElementById('resultDetailView');
const newScanBtn = document.getElementById('newScanBtn');
const goToReportBtn = document.getElementById('goToReportBtn');
const openReportPageBtn = document.getElementById('openReportPageBtn');

const resultBanner = document.getElementById('resultBanner');
const resultTitle = document.getElementById('resultTitle');
const resultCategory = document.getElementById('resultCategory');
const resultUrgency = document.getElementById('resultUrgency');
const resultStatusBadge = document.getElementById('resultStatusBadge');
const metricClass = document.getElementById('metricClass');
const metricConfidence = document.getElementById('metricConfidence');
const metricSeverity = document.getElementById('metricSeverity');
const metricLatency = document.getElementById('metricLatency');
const resultProbList = document.getElementById('resultProbList');
const resultDescription = document.getElementById('resultDescription');
const resultRecommendation = document.getElementById('resultRecommendation');
const resultConsiderations = document.getElementById('resultConsiderations');
const resultReportMeta = document.getElementById('resultReportMeta');

// Dedicated Report Page Elements
const backToAnalysisBtn = document.getElementById('backToAnalysisBtn');
const emptyGoHomeBtn = document.getElementById('emptyGoHomeBtn');
const toolbarReportId = document.getElementById('toolbarReportId');
const toolbarReportStatus = document.getElementById('toolbarReportStatus');
const reportToolbarActions = document.getElementById('reportToolbarActions');
const reportStatusBanner = document.getElementById('reportStatusBanner');
const reportEmptyState = document.getElementById('reportEmptyState');
const reportCanvas = document.getElementById('reportCanvas');
const predictionReportDoc = document.getElementById('predictionReportDoc');
const printReportBtn = document.getElementById('printReportBtn');
const downloadJsonBtn = document.getElementById('downloadJsonBtn');
const downloadPdfBtn = document.getElementById('downloadPdfBtn');

// Report Document Fields
const reportIdVal = document.getElementById('reportIdVal');
const reportTimestampVal = document.getElementById('reportTimestampVal');
const reportFileNameVal = document.getElementById('reportFileNameVal');
const reportImageMetaVal = document.getElementById('reportImageMetaVal');
const reportModelInfoVal = document.getElementById('reportModelInfoVal');
const diagnosisBanner = document.getElementById('diagnosisBanner');
const diagnosisTitle = document.getElementById('diagnosisTitle');
const reportCategory = document.getElementById('reportCategory');
const reportUrgency = document.getElementById('reportUrgency');
const tumorBadge = document.getElementById('tumorBadge');
const findingClassVal = document.getElementById('findingClassVal');
const findingConfidenceVal = document.getElementById('findingConfidenceVal');
const findingTumorStatusVal = document.getElementById('findingTumorStatusVal');
const findingSeverityVal = document.getElementById('findingSeverityVal');
const reportScanThumb = document.getElementById('reportScanThumb');
const reportTableBody = document.getElementById('reportTableBody');
const clinicalDescription = document.getElementById('clinicalDescription');
const clinicalRecommendation = document.getElementById('clinicalRecommendation');
const reportConsiderations = document.getElementById('reportConsiderations');
const reportFooterEngine = document.getElementById('reportFooterEngine');

let predictionRequestId = 0;
let activeReport = loadStoredReport();

// ==========================================
// 1. Storage & Routing Helpers
// ==========================================
function loadStoredReport() {
  try {
    const raw = sessionStorage.getItem(REPORT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.prediction || !parsed.reportId) return null;
    return parsed;
  } catch {
    return null;
  }
}

function saveStoredReport(report) {
  activeReport = report;
  try {
    sessionStorage.setItem(REPORT_STORAGE_KEY, JSON.stringify(report));
  } catch {
    // Image data URL may exceed sessionStorage quota on very large files;
    // keep the full report in memory so navigating to /report in-session still works.
  }
}

function clearStoredReport() {
  activeReport = null;
  try {
    sessionStorage.removeItem(REPORT_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

function navigateTo(path) {
  if (window.location.pathname !== path) {
    window.history.pushState({}, '', path);
  }
  syncRoute();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function syncRoute() {
  const isReportRoute = window.location.pathname === '/report';
  workspaceView.hidden = isReportRoute;
  reportPageView.hidden = !isReportRoute;

  if (isReportRoute) {
    document.title = activeReport
      ? `Report ${activeReport.reportId} — NeuroScan AI`
      : 'Report Center — NeuroScan AI';
    renderReportPage(activeReport);
  } else {
    document.title = 'NeuroScan AI — Brain MRI Analysis & Report';
  }
}

window.addEventListener('popstate', syncRoute);
brandHomeLink.addEventListener('click', (event) => {
  event.preventDefault();
  navigateTo('/');
});
backToAnalysisBtn.addEventListener('click', () => navigateTo('/'));
emptyGoHomeBtn.addEventListener('click', () => navigateTo('/'));
goToReportBtn.addEventListener('click', () => navigateTo('/report'));
openReportPageBtn.addEventListener('click', () => navigateTo('/report'));

window.addEventListener('neuroscan:signed-out', () => {
  resetAll({ clearReport: true });
  if (window.location.pathname === '/report') {
    window.history.replaceState({}, '', '/');
  }
  syncRoute();
});

// ==========================================
// 2. File Selection & Drag-and-Drop
// ==========================================
dropzone.addEventListener('click', () => fileInput.click());
dropzone.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    fileInput.click();
  }
});

['dragenter', 'dragover'].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    event.stopPropagation();
    dropzone.classList.add('drag-active');
  });
});

['dragleave', 'drop'].forEach((eventName) => {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    event.stopPropagation();
    dropzone.classList.remove('drag-active');
  });
});

dropzone.addEventListener('drop', (event) => {
  if (event.dataTransfer?.files?.length) {
    handleSelectedFile(event.dataTransfer.files[0]);
  }
});

fileInput.addEventListener('change', (event) => {
  if (event.target.files?.length) {
    handleSelectedFile(event.target.files[0]);
  }
});

removeImageBtn.addEventListener('click', () => resetAll({ clearReport: true }));
newScanBtn.addEventListener('click', () => {
  resetAll({ clearReport: true });
  fileInput.click();
});

function formatFileSize(bytes) {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function handleSelectedFile(file) {
  hideError();
  predictionRequestId += 1;
  const requestId = predictionRequestId;

  clearStoredReport();
  setAnalyzingState(false);
  previewContainer.style.display = 'none';
  previewImage.src = '';
  placeholderState.hidden = false;
  resultDetailView.hidden = true;
  resultHeaderActions.hidden = true;

  if (!SUPPORTED_IMAGE_TYPES.has(file.type)) {
    fileInput.value = '';
    showError('Unsupported file format. Upload a PNG, JPEG, or WEBP MRI image.');
    return;
  }
  if (file.size === 0) {
    fileInput.value = '';
    showError('The selected file is empty. Choose a valid MRI image.');
    return;
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    fileInput.value = '';
    showError('This image is larger than 20 MB. Choose a smaller MRI image and try again.');
    return;
  }

  const sizeFormatted = formatFileSize(file.size);
  previewSize.textContent = sizeFormatted;

  const reader = new FileReader();
  reader.onload = (event) => {
    if (requestId !== predictionRequestId) return;
    const dataUrl = String(event.target?.result || '');
    const img = new Image();
    // Attach handlers before assigning src so cached/sync decodes never miss onload.
    img.onload = () => {
      if (requestId !== predictionRequestId) return;
      previewImage.src = dataUrl;
      previewContainer.style.display = 'block';
      previewDimensions.textContent = `${img.naturalWidth} × ${img.naturalHeight} px`;
      executePrediction(file, dataUrl, sizeFormatted, requestId);
    };
    img.onerror = () => {
      if (requestId !== predictionRequestId) return;
      fileInput.value = '';
      showError('The selected image could not be decoded. Choose a valid PNG, JPEG, or WEBP image.');
    };
    img.src = dataUrl;
  };
  reader.onerror = () => {
    if (requestId !== predictionRequestId) return;
    fileInput.value = '';
    showError('The selected image could not be read. Choose another image and try again.');
  };
  reader.readAsDataURL(file);
}

function resetAll({ clearReport = false } = {}) {
  predictionRequestId += 1;
  fileInput.value = '';
  previewContainer.style.display = 'none';
  previewImage.src = '';
  previewDimensions.textContent = '-- × --';
  previewSize.textContent = '-- KB';
  placeholderState.hidden = false;
  resultDetailView.hidden = true;
  resultHeaderActions.hidden = true;
  hideError();
  setAnalyzingState(false);
  if (clearReport) {
    clearStoredReport();
  }
}

// ==========================================
// 3. Automatic Prediction Request
// ==========================================
async function executePrediction(file, imageDataUrl, sizeFormatted, requestId) {
  hideError();
  setAnalyzingState(true);

  const formData = new FormData();
  formData.append('file', file);

  try {
    const response = await fetch(`${API_BASE_URL}/predict`, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin'
    });

    if (response.status === 401) {
      const errJson = await response.json().catch(() => ({}));
      const message = errJson.detail || 'Your session has expired. Sign in again.';
      clearStoredReport();
      window.dispatchEvent(new CustomEvent('neuroscan:unauthorized', { detail: { message } }));
      return;
    }

    if (!response.ok) {
      const errJson = await response.json().catch(() => ({}));
      const detail = errJson.detail || `Request failed (HTTP ${response.status}).`;
      const hint = response.status >= 500 ? ' Please try again in a moment.' : '';
      throw new Error(`${detail}${hint}`);
    }

    const result = await response.json();
    if (requestId !== predictionRequestId) return;

    const now = new Date();
    const report = buildReportRecord(result, file, imageDataUrl, sizeFormatted, now);
    saveStoredReport(report);
    renderWorkspaceResults(report);
  } catch (error) {
    if (requestId !== predictionRequestId) return;
    const message = error instanceof TypeError
      ? 'Could not reach the server. Verify the application is running and try again.'
      : error.message;
    showError(message);
    placeholderState.hidden = false;
    resultDetailView.hidden = true;
    resultHeaderActions.hidden = true;
  } finally {
    if (requestId === predictionRequestId) {
      setAnalyzingState(false);
    }
  }
}

function buildReportRecord(data, file, imageDataUrl, sizeFormatted, now) {
  const datePart = now.toISOString().slice(0, 10).replace(/-/g, '');
  const randomBytes = new Uint8Array(2);
  window.crypto.getRandomValues(randomBytes);
  const suffix = Array.from(randomBytes, (b) => b.toString(16).padStart(2, '0')).join('').toUpperCase();
  const reportId = `NS-${datePart}-${suffix}`;

  return {
    reportId,
    generatedAtIso: now.toISOString(),
    generatedAtDisplay: now.toLocaleString(),
    fileName: file.name || 'brain_mri.png',
    fileSize: sizeFormatted,
    imageDataUrl,
    ...data
  };
}

function setAnalyzingState(isAnalyzing) {
  if (isAnalyzing) {
    scanCard.classList.add('scanning');
    analyzingBanner.style.display = 'flex';
  } else {
    scanCard.classList.remove('scanning');
    analyzingBanner.style.display = 'none';
  }
}

// ==========================================
// 4. Shared Safe DOM Helpers
// ==========================================
function createStatusBadgeContent(target, isTumor) {
  target.textContent = '';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('aria-hidden', 'true');
  svg.style.width = '16px';
  svg.style.height = '16px';
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('stroke-linecap', 'round');
  path.setAttribute('stroke-linejoin', 'round');
  path.setAttribute('stroke-width', '2');
  path.setAttribute(
    'd',
    isTumor
      ? 'M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z'
      : 'M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z'
  );
  svg.appendChild(path);
  target.appendChild(svg);
  target.appendChild(document.createTextNode(isTumor ? ' Tumor Detected' : ' No Tumor Detected'));
  target.className = `diagnosis-badge ${isTumor ? 'badge-tumor' : 'badge-clear'}`;
}

function getSortedProbabilities(report) {
  const probabilities = report.probabilities || { [report.prediction]: report.confidence };
  return CLASS_ORDER.map((key) => ({
    key,
    label: CLASS_LABELS[key] || key,
    value: Number(probabilities[key] ?? 0)
  })).sort((a, b) => b.value - a.value);
}

function populateConsiderations(listEl, items) {
  listEl.textContent = '';
  const values = Array.isArray(items) ? items : [];
  values.forEach((text) => {
    const li = document.createElement('li');
    li.textContent = text;
    listEl.appendChild(li);
  });
}

// ==========================================
// 5. Workspace Classification Results Rendering
// ==========================================
function renderWorkspaceResults(report) {
  const profile = report.clinical_profile || {};
  const isTumor = Boolean(report.is_tumor);
  const severity = profile.severity || (isTumor ? 'high' : 'normal');
  const confidencePct = (Number(report.confidence || 0) * 100).toFixed(2);
  const inferenceMs = report.model_info?.inference_ms ?? '--';

  placeholderState.hidden = true;
  resultDetailView.hidden = false;
  resultHeaderActions.hidden = false;

  resultBanner.className = `diagnosis-banner severity-${severity}`;
  resultTitle.textContent = profile.title || CLASS_LABELS[report.prediction] || report.prediction;
  resultCategory.textContent = profile.category || 'Brain MRI Classification';
  resultUrgency.textContent = profile.urgency || 'Clinician review required';
  createStatusBadgeContent(resultStatusBadge, isTumor);

  metricClass.textContent = (report.class_label || report.prediction).toUpperCase();
  metricConfidence.textContent = `${confidencePct}%`;
  metricSeverity.textContent = severity.toUpperCase();
  metricSeverity.className = `metric-value severity-text-${severity}`;
  metricLatency.textContent = `${inferenceMs} ms`;

  // Sorted probability cards
  resultProbList.textContent = '';
  getSortedProbabilities(report).forEach(({ key, label, value }) => {
    const pct = (value * 100).toFixed(2);
    const isTop = key === report.prediction;
    const isClassTumor = key !== 'notumor';

    const row = document.createElement('div');
    row.className = `prob-item${isTop ? ` is-top ${isClassTumor ? 'is-tumor' : 'is-normal'}` : ''}`;

    const meta = document.createElement('div');
    meta.className = 'prob-item-meta';

    const nameWrap = document.createElement('span');
    nameWrap.className = 'prob-item-label';
    nameWrap.textContent = label;
    if (isTop) {
      const tag = document.createElement('span');
      tag.className = 'top-finding-pill';
      tag.textContent = 'TOP FINDING';
      nameWrap.appendChild(tag);
    }

    const pctEl = document.createElement('strong');
    pctEl.className = 'prob-item-pct';
    pctEl.textContent = `${pct}%`;

    meta.appendChild(nameWrap);
    meta.appendChild(pctEl);

    const track = document.createElement('div');
    track.className = 'table-prob-bar-track';
    const fill = document.createElement('div');
    fill.className = 'table-prob-bar-fill';
    fill.style.width = `${pct}%`;
    track.appendChild(fill);

    row.appendChild(meta);
    row.appendChild(track);
    resultProbList.appendChild(row);
  });

  resultDescription.textContent = profile.description || 'Neural pathology evaluation completed.';
  resultRecommendation.textContent = profile.recommendation || 'Consult a licensed neurologist or neurosurgeon.';
  populateConsiderations(resultConsiderations, profile.key_considerations);
  resultReportMeta.textContent = `Report ID: ${report.reportId} · ${report.fileName} (${report.fileSize})`;
}

// ==========================================
// 6. Dedicated Report Download Page (/report)
// ==========================================
function setReportStatus(message = '', tone = 'info') {
  if (!message) {
    reportStatusBanner.hidden = true;
    reportStatusBanner.textContent = '';
    return;
  }
  reportStatusBanner.hidden = false;
  reportStatusBanner.className = `report-status-banner status-${tone}`;
  reportStatusBanner.textContent = message;
}

function renderReportPage(report) {
  setReportStatus('');
  if (!report) {
    toolbarReportId.textContent = 'Report Center';
    toolbarReportStatus.textContent = 'No active MRI prediction report found';
    reportToolbarActions.hidden = true;
    reportEmptyState.hidden = false;
    reportCanvas.hidden = true;
    return;
  }

  const profile = report.clinical_profile || {};
  const isTumor = Boolean(report.is_tumor);
  const severity = profile.severity || (isTumor ? 'high' : 'normal');
  const confidencePct = (Number(report.confidence || 0) * 100).toFixed(2);
  const imgMeta = report.image_metadata || {};
  const modelInfo = report.model_info || {};

  reportToolbarActions.hidden = false;
  reportEmptyState.hidden = true;
  reportCanvas.hidden = false;

  toolbarReportId.textContent = `Report ${report.reportId}`;
  toolbarReportStatus.textContent = `Generated ${report.generatedAtDisplay} · Ready to download`;

  reportIdVal.textContent = report.reportId;
  reportTimestampVal.textContent = report.generatedAtDisplay;
  reportFileNameVal.textContent = report.fileName;
  reportImageMetaVal.textContent = imgMeta.width
    ? `${imgMeta.format || 'IMAGE'} · ${imgMeta.width}×${imgMeta.height} px · ${report.fileSize}`
    : report.fileSize;
  reportModelInfoVal.textContent = `${modelInfo.architecture || 'PyTorch CNN'} v${modelInfo.version || '3.0.0'}`;
  reportFooterEngine.textContent = `NeuroScan Neural Inference Core v${modelInfo.version || '3.0.0'}`;

  diagnosisBanner.className = `diagnosis-banner severity-${severity}`;
  diagnosisTitle.textContent = profile.title || CLASS_LABELS[report.prediction] || report.prediction;
  reportCategory.textContent = profile.category || 'Brain MRI Classification';
  reportUrgency.textContent = profile.urgency || 'Clinician review required';
  createStatusBadgeContent(tumorBadge, isTumor);

  findingClassVal.textContent = (report.class_label || report.prediction).toUpperCase();
  findingConfidenceVal.textContent = `${confidencePct}%`;
  findingTumorStatusVal.textContent = isTumor ? 'POSITIVE' : 'NEGATIVE';
  findingTumorStatusVal.style.color = isTumor ? 'var(--rose-600)' : 'var(--emerald-600)';
  findingSeverityVal.textContent = severity.toUpperCase();
  reportScanThumb.src = report.imageDataUrl || '';

  // Safe DOM construction for table rows
  reportTableBody.textContent = '';
  getSortedProbabilities(report).forEach(({ key, label, value }) => {
    const pct = (value * 100).toFixed(2);
    const isTop = key === report.prediction;
    const isClassTumor = key !== 'notumor';

    const tr = document.createElement('tr');
    if (isTop) {
      tr.className = `top-row ${isClassTumor ? 'tumor' : 'normal'}`;
    }

    const labelTd = document.createElement('td');
    const strongLabel = document.createElement('strong');
    strongLabel.textContent = label;
    labelTd.appendChild(strongLabel);
    if (isTop) {
      const pill = document.createElement('span');
      pill.className = 'top-finding-pill';
      pill.textContent = 'TOP FINDING';
      labelTd.appendChild(pill);
    }

    const pctTd = document.createElement('td');
    const strongPct = document.createElement('strong');
    strongPct.textContent = `${pct}%`;
    pctTd.appendChild(strongPct);

    const barTd = document.createElement('td');
    const track = document.createElement('div');
    track.className = 'table-prob-bar-track';
    const fill = document.createElement('div');
    fill.className = 'table-prob-bar-fill';
    fill.style.width = `${pct}%`;
    track.appendChild(fill);
    barTd.appendChild(track);

    tr.appendChild(labelTd);
    tr.appendChild(pctTd);
    tr.appendChild(barTd);
    reportTableBody.appendChild(tr);
  });

  clinicalDescription.textContent = profile.description || 'Neural pathology evaluation completed.';
  clinicalRecommendation.textContent = profile.recommendation || 'Consultation with a licensed clinician advised.';
  populateConsiderations(reportConsiderations, profile.key_considerations);
}

printReportBtn.addEventListener('click', () => {
  if (!activeReport) return;
  window.print();
});

downloadJsonBtn.addEventListener('click', () => {
  if (!activeReport) return;
  const exportPayload = {
    report_id: activeReport.reportId,
    generated_at: activeReport.generatedAtIso,
    source_file: activeReport.fileName,
    file_size: activeReport.fileSize,
    prediction: activeReport.prediction,
    class_label: activeReport.class_label,
    confidence: activeReport.confidence,
    confidence_percentage: activeReport.confidence_percentage,
    is_tumor: activeReport.is_tumor,
    probabilities: activeReport.probabilities,
    clinical_profile: activeReport.clinical_profile,
    image_metadata: activeReport.image_metadata,
    model_info: activeReport.model_info,
    disclaimer: 'AI-generated decision support only; not a medical diagnosis.'
  };
  const blob = new Blob([JSON.stringify(exportPayload, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `NeuroScan_Report_${activeReport.reportId}.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  setReportStatus(`Exported structured JSON report (${activeReport.reportId}).`, 'success');
});

downloadPdfBtn.addEventListener('click', downloadPredictionPdf);

async function downloadPredictionPdf() {
  if (!activeReport) {
    setReportStatus('No active prediction report to export.', 'error');
    return;
  }

  const originalNodes = Array.from(downloadPdfBtn.childNodes);
  downloadPdfBtn.disabled = true;
  downloadPdfBtn.textContent = 'Generating PDF…';
  setReportStatus('Preparing high-resolution A4 PDF report…', 'info');

  try {
    if (typeof html2pdf === 'undefined') {
      throw new Error('The PDF export library did not load. Refresh the page and try again.');
    }

    const opt = {
      margin: [8, 8, 8, 8],
      filename: `NeuroScan_MRI_Report_${activeReport.reportId}.pdf`,
      image: { type: 'jpeg', quality: 0.98 },
      html2canvas: { scale: 2, useCORS: true, logging: false },
      jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' }
    };

    await html2pdf().set(opt).from(predictionReportDoc).save();
    setReportStatus(`PDF report downloaded (${opt.filename}).`, 'success');
  } catch (error) {
    setReportStatus(`PDF generation failed: ${error.message}`, 'error');
  } finally {
    downloadPdfBtn.disabled = false;
    downloadPdfBtn.textContent = '';
    originalNodes.forEach((node) => downloadPdfBtn.appendChild(node));
  }
}

// ==========================================
// 7. Error Helpers & Initial Hydration
// ==========================================
function showError(msg) {
  errorMessage.textContent = msg;
  errorAlert.style.display = 'flex';
}

function hideError() {
  errorAlert.style.display = 'none';
}

if (activeReport) {
  if (activeReport.imageDataUrl) {
    previewImage.src = activeReport.imageDataUrl;
    previewContainer.style.display = 'block';
    previewSize.textContent = activeReport.fileSize || '-- KB';
    if (activeReport.image_metadata?.width) {
      previewDimensions.textContent = `${activeReport.image_metadata.width} × ${activeReport.image_metadata.height} px`;
    }
  }
  renderWorkspaceResults(activeReport);
}
syncRoute();
