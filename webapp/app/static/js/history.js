const tableBody = document.getElementById('historyRows');
const errorBox = document.getElementById('historyError');
const historyPanel = document.querySelector('.history-panel');

function display(value) {
  return value === null || value === undefined || value === '' ? '—' : String(value);
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return {
    date: date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }),
    time: date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }),
  };
}

function formatFilterValue(key, value) {
  if (key === 'from' || key === 'to') {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
    }
  }
  return String(value);
}

function renderFilters(filters = {}) {
  const labels = { level: 'Level', service: 'Service', from: 'From', to: 'To' };
  const entries = Object.entries(labels)
    .filter(([key]) => filters[key] !== null && filters[key] !== undefined && filters[key] !== '')
    .map(([key, label]) => [label, formatFilterValue(key, filters[key])]);
  if (filters.sort && (filters.sort !== 'timestamp' || filters.order !== 'desc')) {
    entries.push(['Sort', `${filters.sort} (${filters.order || 'desc'})`]);
  }

  if (!entries.length) {
    const empty = document.createElement('span');
    empty.className = 'history-no-filters';
    empty.textContent = 'No additional filters';
    return empty;
  }

  const list = document.createElement('div');
  list.className = 'history-filter-list';
  for (const [label, value] of entries) {
    const item = document.createElement('span');
    item.className = 'history-filter-item';
    const name = document.createElement('strong');
    name.textContent = label;
    const content = document.createElement('span');
    content.textContent = value;
    item.append(name, content);
    list.append(item);
  }
  return list;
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
    queryCell.textContent = record.query ? String(record.query) : 'All log messages';
    if (record.query) queryCell.title = String(record.query);
    const filtersCell = document.createElement('td');
    filtersCell.className = 'history-filters';
    filtersCell.append(renderFilters(record.filters));
    const resultCell = document.createElement('td');
    resultCell.className = 'history-result-count';
    const count = document.createElement('strong');
    count.textContent = display(record.result_count);
    const resultLabel = document.createElement('span');
    resultLabel.textContent = 'logs';
    resultCell.append(count, resultLabel);
    const dateCell = document.createElement('td');
    dateCell.className = 'timestamp-cell';
    const executedAt = formatDate(record.executed_at);
    if (typeof executedAt === 'string') {
      dateCell.textContent = executedAt;
    } else {
      const date = document.createElement('span');
      date.className = 'history-date';
      date.textContent = executedAt.date;
      const time = document.createElement('span');
      time.className = 'history-time';
      time.textContent = executedAt.time;
      dateCell.append(date, time);
    }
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