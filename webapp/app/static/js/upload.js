const MAX_FILE_BYTES = 100 * 1024 * 1024;
const SUPPORTED_FORMATS = new Set(['csv', 'json', 'txt']);
const numberFormat = new Intl.NumberFormat();
const elements = {
  dropzone: document.getElementById('uploadDropzone'),
  fileInput: document.getElementById('logFile'),
  browseButton: document.getElementById('browseFiles'),
  selectedFile: document.getElementById('selectedFile'),
  uploadButton: document.getElementById('uploadSubmit'),
  message: document.getElementById('uploadMessage'),
  preview: document.getElementById('filePreview'),
  previewHead: document.getElementById('previewHead'),
  previewBody: document.getElementById('previewBody'),
  progress: document.getElementById('uploadProgress'),
  progressTrack: document.querySelector('.upload-progress-track'),
  progressFill: document.getElementById('progressFill'),
  progressPercent: document.getElementById('progressPercent'),
  result: document.getElementById('uploadResult'),
  recentBody: document.getElementById('recentUploadsBody')
};

let selectedFormat = '';
let selectedFile = null;
let previewRequestId = 0;
let previewIsValid = false;
let uploadInProgress = false;

function formatFromFilename(filename) {
  const match = filename.toLowerCase().match(/\.([^.]+)$/);
  return match ? match[1] : '';
}

function formatSize(bytes) {
  if (bytes === null || bytes === undefined) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function setMessage(message, type = 'error') {
  elements.message.textContent = message;
  elements.message.className = `upload-message upload-message-${type}`;
  elements.message.hidden = false;
}

function clearMessage() {
  elements.message.textContent = '';
  elements.message.hidden = true;
}

function setFormat(format) {
  selectedFormat = format;
  elements.fileInput.accept = format ? `.${format}` : '.csv,.json,.txt';
  document.querySelectorAll('.file-type-option').forEach((button) => {
    const isSelected = button.dataset.format === format;
    button.setAttribute('aria-checked', String(isSelected));
    button.tabIndex = isSelected ? 0 : -1;
    button.classList.toggle('selected', isSelected);
  });
}

function validateFile(file) {
  if (!file) return 'Choose a file to continue.';
  const extension = formatFromFilename(file.name);
  if (!SUPPORTED_FORMATS.has(extension)) return 'Choose a CSV, JSON, or TXT file.';
  if (file.size > MAX_FILE_BYTES) return 'File is larger than the 100 MB maximum.';
  if (selectedFormat !== extension) {
    return `The selected type is ${selectedFormat.toUpperCase()}, but this file is .${extension}. Select ${extension.toUpperCase()} to continue.`;
  }
  return '';
}

function setControlsDisabled(disabled) {
  elements.browseButton.disabled = disabled;
  document.querySelectorAll('.file-type-option').forEach((button) => { button.disabled = disabled; });
  elements.fileInput.disabled = disabled;
  elements.dropzone.classList.toggle('is-disabled', disabled);
}

function clearPreview() {
  previewIsValid = false;
  elements.preview.hidden = true;
  elements.previewHead.replaceChildren();
  elements.previewBody.replaceChildren();
  elements.uploadButton.disabled = true;
}

function renderPreview(lines) {
  const records = Array.isArray(lines) ? lines.slice(0, 10) : [];
  const isObjectRows = records.length > 0 && records.some((record) => record && typeof record === 'object' && !Array.isArray(record));
  const columns = isObjectRows
    ? [...new Set(records.flatMap((record) => record && typeof record === 'object' ? Object.keys(record) : []))]
    : ['Line'];
  const headerRow = document.createElement('tr');
  columns.forEach((column) => {
    const heading = document.createElement('th');
    heading.scope = 'col';
    heading.textContent = column;
    headerRow.append(heading);
  });
  elements.previewHead.replaceChildren(headerRow);

  const rows = records.map((record) => {
    const row = document.createElement('tr');
    columns.forEach((column) => {
      const cell = document.createElement('td');
      const value = isObjectRows && record && typeof record === 'object' ? record[column] : record;
      cell.textContent = value === null || value === undefined ? '—' : String(value);
      row.append(cell);
    });
    return row;
  });
  if (!rows.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = Math.max(columns.length, 1);
    cell.className = 'empty-state';
    cell.textContent = 'No preview lines found.';
    row.append(cell);
    rows.push(row);
  }
  elements.previewBody.replaceChildren(...rows);
  elements.preview.hidden = false;
}

function responseJson(response) {
  return response.json();
}

async function previewFile(file) {
  const requestId = ++previewRequestId;
  const validationMessage = validateFile(file);
  clearPreview();
  if (validationMessage) {
    setMessage(validationMessage);
    return;
  }

  clearMessage();
  elements.preview.hidden = false;
  elements.previewHead.replaceChildren();
  const loadingRow = document.createElement('tr');
  const loadingCell = document.createElement('td');
  loadingCell.colSpan = 1;
  loadingCell.className = 'empty-state';
  loadingCell.textContent = 'Preparing file preview...';
  loadingRow.append(loadingCell);
  elements.previewBody.replaceChildren(loadingRow);

  const formData = new FormData();
  formData.append('file', file);
  try {
    const response = await fetch('/upload/preview', { method: 'POST', body: formData });
    const data = await responseJson(response);
    if (requestId !== previewRequestId || file !== selectedFile) return;
    if (!response.ok) {
      elements.preview.hidden = true;
      setMessage(data.details || data.error || `Preview failed (${response.status}).`);
      return;
    }
    renderPreview(data.lines);
    previewIsValid = true;
    elements.uploadButton.disabled = false;
  } catch (error) {
    if (requestId !== previewRequestId) return;
    elements.preview.hidden = true;
    setMessage('Could not preview this file. Check your connection and try again.');
  }
}

async function handleFileSelection() {
  const file = elements.fileInput.files[0] || null;
  selectedFile = file;
  clearMessage();
  elements.result.hidden = true;
  elements.result.textContent = '';
  elements.progress.hidden = true;
  clearPreview();
  if (!file) {
    selectedFormat = '';
    setFormat('');
    elements.selectedFile.textContent = 'No file selected';
    return;
  }

  const extension = formatFromFilename(file.name);
  setFormat(SUPPORTED_FORMATS.has(extension) ? extension : '');
  elements.selectedFile.textContent = `${file.name} · ${formatSize(file.size)}`;
  await previewFile(file);
}

function setProgress(percent) {
  const value = Math.max(0, Math.min(100, Math.round(percent)));
  elements.progressFill.style.width = `${value}%`;
  elements.progressPercent.textContent = `${value}%`;
  elements.progressTrack.setAttribute('aria-valuenow', String(value));
}

function setStep(stepName, state) {
  const steps = [...document.querySelectorAll('.upload-step')];
  const currentIndex = steps.findIndex((step) => step.dataset.step === stepName);
  steps.forEach((step, index) => {
    step.classList.toggle('is-complete', index < currentIndex || (index === currentIndex && state === 'complete'));
    step.classList.toggle('is-active', index === currentIndex && state === 'active');
    step.classList.toggle('is-failed', index === currentIndex && state === 'failed');
  });
}

function xhrUpload(file) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);
    request.open('POST', '/upload');
    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable) setProgress((event.loaded / event.total) * 100);
    });
    request.addEventListener('load', () => {
      let data = {};
      try {
        data = JSON.parse(request.responseText);
      } catch (error) {
        reject(new Error('The server returned an unreadable upload response.'));
        return;
      }
      if (request.status < 200 || request.status >= 300) {
        reject(new Error(data.details || data.error || `Upload failed (${request.status}).`));
        return;
      }
      resolve(data);
    });
    request.addEventListener('error', () => reject(new Error('Upload could not be completed. Check your connection and try again.')));
    request.addEventListener('abort', () => reject(new Error('Upload was cancelled.')));
    request.send(formData);
  });
}

function wait(milliseconds) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

async function pollUploadStatus(uploadId) {
  const startedAt = Date.now();
  while (Date.now() - startedAt < 60000) {
    await wait(2000);
    const response = await fetch(`/upload/${encodeURIComponent(uploadId)}/status`, { headers: { Accept: 'application/json' } });
    const data = await responseJson(response);
    if (!response.ok) throw new Error(data.error || 'Could not retrieve indexing status.');
    if (data.status === 'indexed') return data;
    if (data.status === 'failed') throw new Error('The file could not be indexed. Check the file contents and try again.');
  }
  throw new Error('Indexing is taking longer than 60 seconds. Check Recent uploads for its latest status.');
}

async function startUpload() {
  if (uploadInProgress) return;
  const validationMessage = validateFile(selectedFile);
  if (validationMessage) {
    setMessage(validationMessage);
    return;
  }
  if (!previewIsValid) {
    setMessage('Wait for a successful file preview before uploading.');
    return;
  }

  uploadInProgress = true;
  setControlsDisabled(true);
  clearMessage();
  elements.result.hidden = true;
  elements.progress.hidden = false;
  setProgress(0);
  setStep('uploading', 'active');
  try {
    const result = await xhrUpload(selectedFile);
    setProgress(100);
    setStep('uploading', 'complete');
    setStep('parsing', 'active');
    await loadRecentUploads();
    const status = await pollUploadStatus(result.upload_id);
    setStep('indexed', 'complete');
    elements.result.className = 'upload-result upload-success';
    elements.result.textContent = `Indexed ${result.filename || selectedFile.name}: ${numberFormat.format(status.log_count ?? 0)} logs.`;
    elements.result.hidden = false;
    await loadRecentUploads();
    elements.fileInput.value = '';
    selectedFile = null;
    previewIsValid = false;
    elements.selectedFile.textContent = 'No file selected';
    clearPreview();
  } catch (error) {
    const currentStep = document.querySelector('.upload-step.is-active')?.dataset.step || 'uploading';
    setStep(currentStep, 'failed');
    elements.result.className = 'upload-result upload-error';
    elements.result.textContent = error.message || 'Upload or indexing failed. Please try again.';
    elements.result.hidden = false;
    await loadRecentUploads();
  } finally {
    uploadInProgress = false;
    setControlsDisabled(false);
    elements.uploadButton.disabled = !previewIsValid;
  }
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function renderRecentUploads(items) {
  const rows = (items || []).slice(0, 10).map((item) => {
    const row = document.createElement('tr');
    const nameCell = document.createElement('td');
    nameCell.className = 'upload-name-cell';
    nameCell.textContent = item.filename ?? '—';

    const dateCell = document.createElement('td');
    dateCell.className = 'upload-date-cell';
    dateCell.textContent = formatDate(item.uploaded_at);

    const sizeCell = document.createElement('td');
    sizeCell.textContent = formatSize(item.size_bytes);

    const statusCell = document.createElement('td');
    const badge = document.createElement('span');
    const status = ['pending', 'indexed', 'failed'].includes(item.status) ? item.status : 'pending';
    badge.className = `upload-status-badge status-${status}`;
    badge.textContent = status[0].toUpperCase() + status.slice(1);
    statusCell.append(badge);

    const countCell = document.createElement('td');
    countCell.className = 'log-count-cell';
    countCell.textContent = item.log_count === null || item.log_count === undefined ? '—' : numberFormat.format(item.log_count);
    row.append(nameCell, dateCell, sizeCell, statusCell, countCell);
    return row;
  });

  if (!rows.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 5;
    cell.className = 'empty-state';
    cell.textContent = 'No files uploaded yet.';
    row.append(cell);
    rows.push(row);
  }
  elements.recentBody.replaceChildren(...rows);
}

async function loadRecentUploads() {
  try {
    const response = await fetch('/api/v1/files', { headers: { Accept: 'application/json' } });
    const data = await responseJson(response);
    if (!response.ok) throw new Error(data.error || 'Could not load recent uploads.');
    renderRecentUploads(data.items);
  } catch (error) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 5;
    cell.className = 'empty-state';
    cell.textContent = 'Recent uploads are temporarily unavailable.';
    row.append(cell);
    elements.recentBody.replaceChildren(row);
  }
}

elements.browseButton.addEventListener('click', () => elements.fileInput.click());
elements.fileInput.addEventListener('change', () => { void handleFileSelection(); });
elements.uploadButton.addEventListener('click', () => { void startUpload(); });
document.querySelectorAll('.file-type-option').forEach((button) => {
  button.addEventListener('click', () => {
    if (uploadInProgress) return;
    setFormat(button.dataset.format);
    if (selectedFile) void previewFile(selectedFile);
  });
  button.addEventListener('keydown', (event) => {
    const options = [...document.querySelectorAll('.file-type-option')];
    const currentIndex = options.indexOf(button);
    const direction = event.key === 'ArrowRight' || event.key === 'ArrowDown' ? 1
      : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 0;
    if (!direction) return;
    event.preventDefault();
    const next = options[(currentIndex + direction + options.length) % options.length];
    next.focus();
    next.click();
  });
});
['dragenter', 'dragover'].forEach((eventName) => {
  elements.dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    elements.dropzone.classList.add('is-dragover');
  });
});
['dragleave', 'drop'].forEach((eventName) => {
  elements.dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    elements.dropzone.classList.remove('is-dragover');
  });
});
elements.dropzone.addEventListener('drop', (event) => {
  if (uploadInProgress || !event.dataTransfer.files.length) return;
  elements.fileInput.files = event.dataTransfer.files;
  void handleFileSelection();
});

setFormat('csv');
await loadRecentUploads();
