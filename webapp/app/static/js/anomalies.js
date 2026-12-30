const runButton = document.getElementById('runDetection');
const messageBox = document.getElementById('anomalyMessage');
const rows = document.getElementById('anomalyRows');
const chartCanvas = document.getElementById('anomalyChart');
const severityFilter = document.getElementById('severityFilter');
const pageSummary = document.getElementById('anomalyPageSummary');
const previousPageButton = document.getElementById('anomalyPreviousPage');
const nextPageButton = document.getElementById('anomalyNextPage');
const PAGE_SIZE = 20;
const SEVERITIES = ['High', 'Medium', 'Low'];
const SEVERITY_COLORS = { High: '#C8553D', Medium: '#E9A23B', Low: '#2A9D8F' };
let currentPage = 1;
let lastRunAt = initialLastRunAt;
let chart;

function showMessage(message, isError = false) {
  messageBox.textContent = message;
  messageBox.hidden = !message;
  messageBox.classList.toggle('anomaly-success', Boolean(message) && !isError);
  messageBox.classList.toggle('anomaly-error', isError);
}

function formatTimestamp(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function newestFirst(anomalies) {
  return [...anomalies].sort((first, second) => Date.parse(second.timestamp) - Date.parse(first.timestamp));
}

function filteredAnomalies(anomalies) {
  const selectedSeverity = severityFilter.value;
  return newestFirst(anomalies).filter((item) => !selectedSeverity || item.severity === selectedSeverity);
}

function searchUrl(timestamp) {
  const start = new Date(timestamp);
  const end = new Date(start.getTime() + 5 * 60 * 1000 - 1);
  const params = new URLSearchParams({
    from: start.toISOString(),
    to: end.toISOString(),
    per_page: '50',
    sort: 'timestamp',
    order: 'desc',
  });
  return `/search/ui?${params}`;
}

function updateSummary(anomalies) {
  document.getElementById('anomalyCount').textContent = String(anomalies.length);
  document.getElementById('highAnomalyCount').textContent = String(
    anomalies.filter((item) => item.severity === 'High').length
  );
  const lastRun = document.getElementById('lastRunTime');
  lastRun.textContent = lastRunAt ? formatTimestamp(lastRunAt) : 'Not run yet';
  lastRun.setAttribute('datetime', lastRunAt || '');
}

function renderTable(anomalies) {
  const filtered = filteredAnomalies(anomalies);
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  currentPage = Math.min(currentPage, pageCount);
  const pageItems = filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);

  if (!pageItems.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.className = 'search-empty';
    cell.colSpan = 5;
    cell.textContent = severityFilter.value
      ? 'No anomalies match this severity.'
      : 'No anomalous buckets were detected.';
    row.append(cell);
    rows.replaceChildren(row);
  } else {
    rows.replaceChildren(...pageItems.map((item) => {
      const row = document.createElement('tr');

      const timeCell = document.createElement('td');
      const timeLink = document.createElement('a');
      timeLink.href = searchUrl(item.timestamp);
      timeLink.textContent = formatTimestamp(item.timestamp);
      timeLink.className = 'anomaly-time-link';
      timeCell.append(timeLink);

      const severityCell = document.createElement('td');
      const badge = document.createElement('span');
      badge.className = `anomaly-severity anomaly-severity-${String(item.severity).toLowerCase()}`;
      badge.textContent = item.severity;
      severityCell.append(badge);

      const reasonCell = document.createElement('td');
      reasonCell.textContent = item.reason;
      const countCell = document.createElement('td');
      countCell.textContent = String(item.count);
      const errorRateCell = document.createElement('td');
      errorRateCell.textContent = `${(item.error_rate * 100).toFixed(2)}%`;

      row.append(timeCell, severityCell, reasonCell, countCell, errorRateCell);
      return row;
    }));
  }

  pageSummary.textContent = `Page ${currentPage} of ${pageCount} · ${filtered.length} anomalies`;
  previousPageButton.disabled = currentPage <= 1;
  nextPageButton.disabled = currentPage >= pageCount;
}

function renderChart(anomalies) {
  chart?.destroy();
  chart = new Chart(chartCanvas, {
    type: 'line',
    data: {
      datasets: SEVERITIES.map((severity) => ({
        label: severity,
        data: anomalies
          .filter((item) => item.severity === severity)
          .map((item) => ({
            x: Date.parse(item.timestamp),
            y: item.error_rate,
            timestamp: item.timestamp,
            reason: item.reason,
          })),
        borderColor: SEVERITY_COLORS[severity],
        backgroundColor: SEVERITY_COLORS[severity],
        pointRadius: 5,
        pointHoverRadius: 7,
        showLine: false,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      parsing: false,
      plugins: {
        legend: { position: 'bottom' },
        tooltip: {
          callbacks: {
            title: (items) => formatTimestamp(items[0].raw.timestamp),
            label: (context) => {
              const point = context.raw;
              return `${context.dataset.label} · ${(point.y * 100).toFixed(2)}% errors · ${point.reason}`;
            },
          },
        },
      },
      scales: {
        x: {
          type: 'linear',
          title: { display: true, text: 'Time' },
          ticks: {
            maxTicksLimit: 8,
            callback: (value) => new Date(Number(value)).toLocaleString(),
          },
        },
        y: {
          min: 0,
          max: 1,
          title: { display: true, text: 'Error rate' },
          ticks: { callback: (value) => `${(value * 100).toFixed(0)}%` },
        },
      },
    },
  });
}

function renderAnomalies(anomalies) {
  const sorted = newestFirst(anomalies);
  updateSummary(sorted);
  renderTable(sorted);
  renderChart(sorted);
}

severityFilter.addEventListener('change', () => {
  currentPage = 1;
  renderTable(initialAnomalies);
});
previousPageButton.addEventListener('click', () => {
  currentPage -= 1;
  renderTable(initialAnomalies);
});
nextPageButton.addEventListener('click', () => {
  currentPage += 1;
  renderTable(initialAnomalies);
});

runButton.addEventListener('click', async () => {
  runButton.disabled = true;
  showMessage('Running anomaly detection…');
  try {
    const headers = { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' };
    if (anomalyCsrfToken) headers['X-CSRFToken'] = anomalyCsrfToken;
    const response = await fetch('/anomalies/detect', {
      method: 'POST',
      credentials: 'same-origin',
      headers,
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Anomaly detection failed.');
    lastRunAt = payload.last_run_at;
    initialAnomalies.splice(0, initialAnomalies.length, ...payload.anomalies);
    currentPage = 1;
    renderAnomalies(payload.anomalies);
    showMessage(payload.message);
  } catch (error) {
    showMessage(error.message || 'Anomaly detection failed.', true);
  } finally {
    runButton.disabled = false;
  }
});

renderAnomalies(initialAnomalies);
