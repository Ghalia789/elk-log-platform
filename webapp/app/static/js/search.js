const form = document.getElementById('searchForm');
const queryInput = document.getElementById('searchQuery');
const levelInput = document.getElementById('searchLevel');
const serviceInput = document.getElementById('searchService');
const fromInput = document.getElementById('searchFrom');
const toInput = document.getElementById('searchTo');
const resultsBody = document.getElementById('searchResults');
const resultCount = document.getElementById('resultCount');
const resultTiming = document.getElementById('resultTiming');
const pageSummary = document.getElementById('pageSummary');
const errorBox = document.getElementById('searchError');
const resultsPanel = document.querySelector('.search-results');
const resultLoading = document.getElementById('resultsLoading');
const noResults = document.getElementById('noResults');
const modal = new bootstrap.Modal(document.getElementById('logDetailsModal'));
const perPage = 50;
const knownFields = [
  ['timestamp', 'Date / Time'], ['level', 'Level'], ['service', 'Service'],
  ['endpoint', 'Endpoint'], ['status_code', 'Status'], ['response_time_ms', 'Response time']
];

function display(value) {
  return value === null || value === undefined || value === '' ? '—' : String(value);
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function readParams() {
  const params = new URLSearchParams(window.location.search);
  return {
    q: params.get('q') || '', level: params.get('level') || '', service: params.get('service') || '',
    from: params.get('from') || '', to: params.get('to') || '',
    page: params.get('page') || '1', sort: params.get('sort') || 'timestamp', order: params.get('order') || 'desc'
  };
}

function applyParams(params) {
  queryInput.value = params.q;
  levelInput.value = params.level;
  serviceInput.value = params.service;
  fromInput.value = params.from.slice(0, 10);
  toInput.value = params.to.slice(0, 10);
}

function paramsFromForm() {
  const current = readParams();
  const params = new URLSearchParams();
  const values = {
    q: queryInput.value.trim(), level: levelInput.value, service: serviceInput.value,
    from: fromInput.value ? `${fromInput.value}T00:00:00Z` : '',
    to: toInput.value ? `${toInput.value}T23:59:59.999Z` : '',
    page: '1', per_page: String(perPage), sort: current.sort, order: current.order
  };
  for (const [key, value] of Object.entries(values)) if (value) params.set(key, value);
  return params;
}

function setError(message) {
  errorBox.textContent = message;
  errorBox.hidden = !message;
}

function emptyRow(message) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.className = 'search-empty';
  cell.colSpan = 5;
  cell.textContent = message;
  row.append(cell);
  return row;
}

function renderRows(items) {
  const rows = items.map((item) => {
    const row = document.createElement('tr');
    const dateCell = document.createElement('td');
    dateCell.className = 'timestamp-cell';
    dateCell.textContent = formatDate(item.timestamp);

    const levelCell = document.createElement('td');
    const badge = document.createElement('span');
    const level = display(item.level);
    const levelClass = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'].includes(level) ? level.toLowerCase() : '';
    badge.className = `level-badge${levelClass ? ` level-${levelClass}` : ''}`;
    badge.textContent = level;
    levelCell.append(badge);

    const serviceCell = document.createElement('td');
    serviceCell.textContent = display(item.service);

    const messageCell = document.createElement('td');
    messageCell.className = 'search-message-cell';
    messageCell.textContent = display(item.message);
    messageCell.title = display(item.message);

    const actionCell = document.createElement('td');
    const detailsButton = document.createElement('button');
    detailsButton.className = 'details-button';
    detailsButton.type = 'button';
    detailsButton.dataset.logId = display(item.id);
    detailsButton.textContent = 'Details';
    detailsButton.disabled = item.id === null || item.id === undefined;
    actionCell.append(detailsButton);
    row.append(dateCell, levelCell, serviceCell, messageCell, actionCell);
    return row;
  });
  resultsBody.replaceChildren(...(rows.length ? rows : [emptyRow('No events on this page.') ]));
}

function updateSortIndicators(params) {
  document.querySelectorAll('.table-sort').forEach((button) => {
    const active = button.dataset.sort === params.sort;
    button.classList.toggle('is-sorted', active);
    button.querySelector('span').textContent = active ? (params.order === 'asc' ? '↑' : '↓') : '';
    button.setAttribute('aria-sort', active ? (params.order === 'asc' ? 'ascending' : 'descending') : 'none');
  });
}

async function loadResults() {
  const params = readParams();
  applyParams(params);
  setError('');
  noResults.hidden = true;
  resultLoading.hidden = false;
  resultsPanel.setAttribute('aria-busy', 'true');
  try {
    const requestParams = new URLSearchParams(window.location.search);
    if (!requestParams.has('per_page')) requestParams.set('per_page', String(perPage));
    const response = await fetch(`/search?${requestParams}`, { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Search is temporarily unavailable.');
    const items = Array.isArray(payload.items) ? payload.items : [];
    resultCount.textContent = `${Number(payload.total) || 0} ${Number(payload.total) === 1 ? 'result' : 'results'}`;
    resultTiming.textContent = `${Number(payload.took_ms) || 0} ms`;
    pageSummary.textContent = `Page ${payload.page || 1} of ${Math.max(1, Math.ceil((payload.total || 0) / (payload.per_page || perPage)))}`;
    document.getElementById('previousPage').disabled = (payload.page || 1) <= 1;
    document.getElementById('nextPage').disabled = (payload.page || 1) * (payload.per_page || perPage) >= (payload.total || 0);
    renderRows(items);
    noResults.hidden = payload.total !== 0;
    updateSortIndicators(params);
  } catch (error) {
    resultsBody.replaceChildren(emptyRow('Search results could not be loaded.'));
    setError(error.message || 'Search is temporarily unavailable.');
  } finally {
    resultLoading.hidden = true;
    resultsPanel.setAttribute('aria-busy', 'false');
  }
}

function navigateToSearch(params) {
  const query = params.toString();
  const nextUrl = `${window.location.pathname}${query ? `?${query}` : ''}`;
  window.history.pushState({}, '', nextUrl);
  void loadResults();
}

function renderRecentSearches(items) {
  const chips = document.getElementById('recentSearches');
  const recent = items.slice(0, 8);
  const buttons = recent.map((record) => {
    const button = document.createElement('button');
    button.className = 'search-chip';
    button.type = 'button';
    button.textContent = record.query || filterLabel(record.filters) || 'All events';
    button.addEventListener('click', () => {
      const params = new URLSearchParams();
      if (record.query) params.set('q', record.query);
      for (const [key, value] of Object.entries(record.filters || {})) {
        if (value !== null && value !== undefined && value !== '') params.set(key, String(value));
      }
      params.set('per_page', String(perPage));
      navigateToSearch(params);
    });
    return button;
  });
  chips.replaceChildren(...buttons);
  document.getElementById('recentEmpty').hidden = recent.length > 0;
}

function filterLabel(filters = {}) {
  return Object.entries(filters).filter(([key, value]) => !['page', 'per_page', 'sort', 'order'].includes(key) && value !== null && value !== '' && value !== undefined)
    .map(([key, value]) => `${key} ${value}`).join(' · ');
}

async function loadRecentSearches() {
  const section = document.querySelector('.recent-searches');
  try {
    const response = await fetch('/search/history', { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Recent searches could not be loaded.');
    renderRecentSearches(Array.isArray(payload.items) ? payload.items : []);
  } catch (error) {
    document.getElementById('recentSearches').replaceChildren();
    const empty = document.getElementById('recentEmpty');
    empty.textContent = error.message || 'Recent searches could not be loaded.';
    empty.hidden = false;
  } finally {
    section.setAttribute('aria-busy', 'false');
    document.getElementById('recentLoading').hidden = true;
  }
}

async function showDetails(logId) {
  const loading = document.getElementById('detailLoading');
  const fields = document.getElementById('detailFields');
  const message = document.getElementById('detailMessage');
  fields.replaceChildren();
  message.textContent = '—';
  loading.hidden = false;
  modal.show();
  try {
    const response = await fetch(`/api/v1/logs/${encodeURIComponent(logId)}`, { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || 'Event details could not be loaded.');
    const rows = knownFields.map(([key, label]) => {
      const row = document.createElement('div');
      row.className = 'detail-row';
      const name = document.createElement('dt');
      name.textContent = label;
      const value = document.createElement('dd');
      value.textContent = key === 'timestamp' ? formatDate(payload[key]) : display(payload[key]);
      row.append(name, value);
      return row;
    });
    fields.replaceChildren(...rows);
    message.textContent = display(payload.message);
  } catch (error) {
    const row = document.createElement('p');
    row.className = 'detail-error';
    row.setAttribute('role', 'alert');
    row.textContent = error.message || 'Event details could not be loaded.';
    fields.replaceChildren(row);
  } finally {
    loading.hidden = true;
  }
}

async function exportCsv() {
  const params = new URLSearchParams(window.location.search);
  params.delete('page');
  params.set('per_page', String(perPage));
  try {
    const response = await fetch(`/search/export.csv?${params}`, { headers: { Accept: 'text/csv, application/json' } });
    if (!response.ok) {
      const payload = await response.json();
      throw new Error(payload.error || 'CSV export could not be created.');
    }
    const blob = await response.blob();
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'log-search-results.csv';
    link.click();
    URL.revokeObjectURL(link.href);
  } catch (error) {
    setError(error.message || 'CSV export could not be created.');
  }
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  navigateToSearch(paramsFromForm());
});

document.getElementById('resetSearch').addEventListener('click', () => {
  form.reset();
  navigateToSearch(new URLSearchParams({ per_page: String(perPage) }));
});

document.querySelectorAll('.table-sort').forEach((button) => {
  button.addEventListener('click', () => {
    const current = readParams();
    const order = current.sort === button.dataset.sort && current.order === 'asc' ? 'desc' : 'asc';
    const params = new URLSearchParams(window.location.search);
    params.set('sort', button.dataset.sort);
    params.set('order', order);
    params.set('page', '1');
    params.set('per_page', String(perPage));
    navigateToSearch(params);
  });
});

for (const [buttonId, delta] of [['previousPage', -1], ['nextPage', 1]]) {
  document.getElementById(buttonId).addEventListener('click', () => {
    const params = new URLSearchParams(window.location.search);
    params.set('page', String(Math.max(1, Number(params.get('page') || 1) + delta)));
    params.set('per_page', String(perPage));
    navigateToSearch(params);
  });
}

resultsBody.addEventListener('click', (event) => {
  const button = event.target.closest('[data-log-id]');
  if (button && button.dataset.logId !== '—') void showDetails(button.dataset.logId);
});

document.getElementById('exportCsv').addEventListener('click', () => { void exportCsv(); });
window.addEventListener('popstate', () => { void loadResults(); });

applyParams(readParams());
void Promise.all([loadResults(), loadRecentSearches()]);