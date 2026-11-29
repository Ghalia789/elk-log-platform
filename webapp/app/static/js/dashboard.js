const numberFormat = new Intl.NumberFormat();
const levelColors = {
  DEBUG: '#7B8794',
  INFO: '#3677B8',
  WARNING: '#E9A23B',
  ERROR: '#C8553D',
  CRITICAL: '#8D2E26'
};
let timeChart;
let levelChart;

function displayValue(value) {
  return value === null || value === undefined ? '—' : numberFormat.format(value);
}

function setStats(stats) {
  document.querySelectorAll('[data-stat]').forEach((element) => {
    element.textContent = displayValue(stats[element.dataset.stat]);
  });
}

function formatTimestamp(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function renderLogs(items) {
  const tableBody = document.getElementById('latestLogs');
  const rows = [];
  (items || []).slice(0, 10).forEach((item) => {
    const row = document.createElement('tr');
    const levelCell = document.createElement('td');
    const badge = document.createElement('span');
    const level = item.level || '—';
    badge.className = `level-badge level-${String(level).toLowerCase()}`;
    badge.textContent = level;
    levelCell.append(badge);

    const timestampCell = document.createElement('td');
    timestampCell.className = 'timestamp-cell';
    timestampCell.textContent = formatTimestamp(item.timestamp);

    const messageCell = document.createElement('td');
    messageCell.className = 'message-cell';
    messageCell.textContent = item.message ?? '—';

    row.append(levelCell, timestampCell, messageCell);
    rows.push(row);
  });
  if (!rows.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 3;
    cell.className = 'empty-state';
    cell.textContent = 'No logs found yet.';
    row.append(cell);
    rows.push(row);
  }
  tableBody.replaceChildren(...rows);
}

function renderCharts(stats) {
  const hourly = Array.isArray(stats.logs_per_hour) ? stats.logs_per_hour : [];
  const labels = hourly.map((entry) => {
    if (!entry.hour) return '—';
    const date = new Date(entry.hour);
    return Number.isNaN(date.getTime()) ? String(entry.hour) : date.toLocaleTimeString([], { hour: '2-digit' });
  });
  const timeData = hourly.map((entry) => entry.count ?? 0);
  const levels = stats.logs_by_level || {};
  const levelNames = Object.keys(levels);
  const colors = levelNames.map((name) => levelColors[name.toUpperCase()] || '#2A9D8F');

  if (timeChart) timeChart.destroy();
  timeChart = new Chart(document.getElementById('logsOverTime'), {
    type: 'line',
    data: { labels, datasets: [{ data: timeData, borderColor: '#2A9D8F', backgroundColor: 'rgba(42, 157, 143, .12)', borderWidth: 2, pointRadius: 2, pointHoverRadius: 4, fill: true, tension: .32 }] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { displayColors: false } },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8, color: '#5B6573', maxRotation: 0 } },
        y: { beginAtZero: true, grid: { color: '#E8EDF3' }, ticks: { precision: 0, color: '#5B6573' } }
      }
    }
  });

  if (levelChart) levelChart.destroy();
  levelChart = new Chart(document.getElementById('logsByLevel'), {
    type: 'doughnut',
    data: { labels: levelNames, datasets: [{ data: levelNames.map((name) => levels[name] ?? 0), backgroundColor: colors, borderColor: '#FFFFFF', borderWidth: 3, hoverOffset: 4 }] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '68%',
      plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, pointStyle: 'circle', boxWidth: 8, padding: 18, color: '#5B6573', font: { family: 'Inter' } } } }
    }
  });
}

async function refreshDashboard() {
  const errorMessage = document.getElementById('dashboardError');
  const kpis = document.querySelector('.kpi-grid');
  try {
    const [statsResponse, logsResponse] = await Promise.all([
      fetch('/api/v1/stats', { headers: { Accept: 'application/json' } }),
      fetch('/api/v1/logs?per_page=10', { headers: { Accept: 'application/json' } })
    ]);
    if (!statsResponse.ok || !logsResponse.ok) throw new Error('Dashboard data is temporarily unavailable. Please try again shortly.');
    const [stats, logs] = await Promise.all([statsResponse.json(), logsResponse.json()]);
    setStats(stats);
    renderCharts(stats);
    renderLogs(logs.items);
    errorMessage.hidden = true;
    kpis.setAttribute('aria-busy', 'false');
  } catch (error) {
    errorMessage.textContent = error.message || 'Dashboard data is temporarily unavailable. Please try again shortly.';
    errorMessage.hidden = false;
    kpis.setAttribute('aria-busy', 'false');
    document.querySelectorAll('[data-stat]').forEach((element) => { element.textContent = '—'; });
    renderLogs([]);
  }
}

await refreshDashboard();
window.setInterval(() => { void refreshDashboard(); }, 30000);
