const tableBody = document.getElementById('historyRows');
const errorBox = document.getElementById('historyError');
const historyPanel = document.querySelector('.history-panel');

function display(value) {
  return value === null || value === undefined || value === '' ? '—' : String(value);
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function filtersText(filters = {}) {
  return Object.entries(filters)
    .filter(([key, value]) => !['page', 'per_page', 'sort', 'order'].includes(key) && value !== null && value !== undefined && value !== '')
    .map(([key, value]) => `${key}: ${value}`)
    .join(' · ') || '—';
}

function runAgain(record) {
  const params = new URLSearchParams();
  if (record.query) params.set('q', record.query);
  for (const [key, value] of Object.entries(record.filters || {})) {
    if (value !== null && value !== undefined && value !== '') params.set(key, String(value));
  }
  window.location.assign(`/search/ui?${params.toString()}`);
}

function renderRecords(records) {
  const rows = records.map((record) => {
    const row = document.createElement('tr');
    const queryCell = document.createElement('td');
    queryCell.className = 'history-query';
    queryCell.textContent = display(record.query);
    const filtersCell = document.createElement('td');
    filtersCell.className = 'history-filters';
    filtersCell.textContent = filtersText(record.filters);
    const resultCell = document.createElement('td');
    resultCell.textContent = display(record.result_count);
    const dateCell = document.createElement('td');
    dateCell.className = 'timestamp-cell';
    dateCell.textContent = formatDate(record.executed_at);
    const actionCell = document.createElement('td');
    const button = document.createElement('button');
    button.className = 'details-button';
    button.type = 'button';
    button.textContent = 'Run again';
    button.addEventListener('click', () => runAgain(record));
    actionCell.append(button);
    row.append(queryCell, filtersCell, resultCell, dateCell, actionCell);
    return row;
  });
  tableBody.replaceChildren(...rows);
}

async function loadHistory() {
  errorBox.hidden = true;
  try {
    const response = await fetch('/search/history', { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Search history could not be loaded.');
    const records = Array.isArray(payload.items) ? payload.items : [];
    if (!records.length) {
      historyPanel.classList.add('is-empty');
      document.getElementById('historyEmpty').hidden = false;
      tableBody.replaceChildren();
      return;
    }
    renderRecords(records);
  } catch (error) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 5;
    cell.className = 'search-empty';
    cell.textContent = error.message || 'Search history could not be loaded.';
    row.append(cell);
    tableBody.replaceChildren(row);
    errorBox.textContent = error.message || 'Search history could not be loaded.';
    errorBox.hidden = false;
  } finally {
    historyPanel.setAttribute('aria-busy', 'false');
  }
}

void loadHistory();