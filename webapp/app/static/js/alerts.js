const errorBox = document.getElementById('alertsError');
const rulesBody = document.getElementById('alertRulesRows');
const eventsBody = document.getElementById('alertEventsRows');
const modalElement = document.getElementById('alertRuleModal');
const modal = modalElement ? bootstrap.Modal.getOrCreateInstance(modalElement) : null;
const form = document.getElementById('alertRuleForm');
const formError = document.getElementById('alertRuleFormError');
const deleteDialog = document.getElementById('alertDeleteDialog');
const deleteDescription = document.getElementById('alertDeleteDescription');
const cancelDeleteButton = document.getElementById('cancelDeleteAlert');
const confirmDeleteButton = document.getElementById('confirmDeleteAlert');
let editingRuleId = null;
let pendingDeleteRule = null;

const PENCIL_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12.5 20H21M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></svg>';
const TRASH_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V3h8v3M19 6l-1 15H6L5 6M10 10v7M14 10v7"/></svg>';
const SPINNER = '<span class="alert-control-spinner" aria-hidden="true"></span>';

function display(value) {
  return value === null || value === undefined || value === '' ? '—' : String(value);
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...(options.headers || {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || 'The alert rule request failed.');
  return payload;
}

async function fetchJson(url) {
  const response = await fetch(url, { headers: { Accept: 'application/json' } });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || 'Alerts could not be loaded.');
  return payload;
}

function renderRules(rules) {
  if (!rules.length) {
    rulesBody.innerHTML = '<tr><td class="search-empty" colspan="6">No alert rules configured.</td></tr>';
    return;
  }
  rulesBody.replaceChildren(...rules.map((rule) => {
    const row = document.createElement('tr');
    const condition = [rule.level, rule.service, rule.query].filter(Boolean).join(' · ') || 'All matching logs';
    const values = [
      rule.name,
      `${display(condition)} · threshold ${display(rule.threshold)}`,
      `${display(rule.window_minutes)} min`,
      rule.notification_channels?.length ? rule.notification_channels.join(', ') : 'None',
    ];
    values.forEach((value) => {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    });

    const statusCell = document.createElement('td');
    const statusControl = document.createElement('label');
    statusControl.className = 'alert-toggle';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = Boolean(rule.enabled);
    checkbox.setAttribute('aria-label', `${rule.enabled ? 'Disable' : 'Enable'} ${rule.name}`);
    const track = document.createElement('span');
    track.className = 'alert-toggle-track';
    track.setAttribute('aria-hidden', 'true');
    const label = document.createElement('span');
    label.className = 'alert-toggle-label';
    label.textContent = rule.enabled ? 'Enabled' : 'Disabled';
    statusControl.append(checkbox, track, label);
    checkbox.addEventListener('change', () => toggleRule(rule, checkbox, track, label));
    statusCell.append(statusControl);
    row.append(statusCell);

    const triggeredCell = document.createElement('td');
    triggeredCell.textContent = formatDate(rule.last_triggered_at);
    row.append(triggeredCell);

    const actionsCell = document.createElement('td');
    const actions = document.createElement('div');
    actions.className = 'alert-actions';

    const editButton = document.createElement('button');
    editButton.type = 'button';
    editButton.className = 'alert-icon-button';
    editButton.title = `Edit ${rule.name}`;
    editButton.setAttribute('aria-label', `Edit ${rule.name}`);
    editButton.innerHTML = PENCIL_ICON;
    editButton.addEventListener('click', () => openRuleModal(rule));

    const deleteButton = document.createElement('button');
    deleteButton.type = 'button';
    deleteButton.className = 'alert-icon-button alert-icon-delete';
    deleteButton.title = `Delete ${rule.name}`;
    deleteButton.setAttribute('aria-label', `Delete ${rule.name}`);
    deleteButton.innerHTML = TRASH_ICON;
    deleteButton.addEventListener('click', () => openDeleteDialog(rule));

    actions.append(editButton, deleteButton);
    actionsCell.append(actions);
    row.append(actionsCell);
    return row;
  }));
}

function renderEvents(events) {
  if (!events.length) {
    eventsBody.innerHTML = '<tr><td class="search-empty" colspan="5">No alerts have fired yet.</td></tr>';
    return;
  }
  eventsBody.replaceChildren(...events.map((event) => {
    const row = document.createElement('tr');
    const notificationText = event.notifications?.length
      ? event.notifications.map((item) => `${item.channel}: ${item.status}`).join(', ')
      : 'None';
    [event.rule_name, event.count, event.threshold, notificationText, formatDate(event.fired_at)].forEach((value) => {
      const cell = document.createElement('td');
      cell.textContent = display(value);
      row.append(cell);
    });
    return row;
  }));
}

function openRuleModal(rule = null) {
  editingRuleId = rule?.id || null;
  form.reset();
  formError.hidden = true;
  document.getElementById('alertRuleModalTitle').textContent = rule ? 'Edit alert rule' : 'Create alert rule';
  document.getElementById('saveAlertRule').textContent = rule ? 'Save changes' : 'Create rule';
  if (rule) {
    form.elements.name.value = rule.name || '';
    form.elements.query.value = rule.query || '';
    form.elements.level.value = rule.level || '';
    form.elements.service.value = rule.service || '';
    form.elements.threshold.value = rule.threshold;
    form.elements.window_minutes.value = rule.window_minutes;
    form.elements.cooldown_minutes.value = rule.cooldown_minutes;
    form.elements.enabled.value = String(Boolean(rule.enabled));
    form.querySelectorAll('[name="notification_channels"]').forEach((checkbox) => {
      checkbox.checked = (rule.notification_channels || []).includes(checkbox.value);
    });
  }
  modal?.show();
}

async function toggleRule(rule, checkbox, track, label) {
  const previous = rule.enabled;
  checkbox.disabled = true;
  track.classList.add('is-loading');
  track.innerHTML = SPINNER;
  try {
    await requestJson(`/alerts/rules/${rule.id}`, { method: 'PUT', body: JSON.stringify({ enabled: !previous }) });
    await loadAlerts();
  } catch (error) {
    checkbox.checked = previous;
    checkbox.disabled = false;
    track.classList.remove('is-loading');
    track.innerHTML = '';
    label.textContent = previous ? 'Enabled' : 'Disabled';
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
}

function openDeleteDialog(rule) {
  pendingDeleteRule = rule;
  deleteDescription.textContent = `Delete “${rule.name}”? This action cannot be undone.`;
  if (typeof deleteDialog.showModal === 'function') deleteDialog.showModal();
}

cancelDeleteButton?.addEventListener('click', () => {
  pendingDeleteRule = null;
  deleteDialog.close();
});

confirmDeleteButton?.addEventListener('click', async () => {
  if (!pendingDeleteRule) return;
  const rule = pendingDeleteRule;
  confirmDeleteButton.disabled = true;
  confirmDeleteButton.innerHTML = `${SPINNER} Deleting`;
  try {
    await requestJson(`/alerts/rules/${rule.id}`, { method: 'DELETE' });
    deleteDialog.close();
    pendingDeleteRule = null;
    await loadAlerts();
  } catch (error) {
    confirmDeleteButton.disabled = false;
    confirmDeleteButton.textContent = 'Delete rule';
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
});

deleteDialog?.addEventListener('close', () => {
  pendingDeleteRule = null;
  confirmDeleteButton.disabled = false;
  confirmDeleteButton.textContent = 'Delete rule';
});

form?.addEventListener('submit', async (event) => {
  event.preventDefault();
  formError.hidden = true;
  const payload = {
    name: form.elements.name.value.trim(),
    query: form.elements.query.value.trim(),
    level: form.elements.level.value || null,
    service: form.elements.service.value.trim() || null,
    threshold: Number(form.elements.threshold.value),
    window_minutes: Number(form.elements.window_minutes.value),
    cooldown_minutes: Number(form.elements.cooldown_minutes.value),
    enabled: form.elements.enabled.value === 'true',
    notification_channels: [...form.querySelectorAll('[name="notification_channels"]:checked')].map((checkbox) => checkbox.value),
  };
  try {
    await requestJson(editingRuleId ? `/alerts/rules/${editingRuleId}` : '/alerts/rules', {
      method: editingRuleId ? 'PUT' : 'POST',
      body: JSON.stringify(payload),
    });
    modal?.hide();
    await loadAlerts();
  } catch (error) {
    formError.textContent = error.message;
    formError.hidden = false;
  }
});

document.getElementById('createAlertRule')?.addEventListener('click', () => openRuleModal());

async function loadAlerts() {
  errorBox.hidden = true;
  try {
    const [rulePayload, historyPayload] = await Promise.all([
      fetchJson('/alerts/rules'),
      fetchJson('/alerts/history'),
    ]);
    const rules = rulePayload.items || [];
    const events = historyPayload.items || [];
    document.getElementById('enabledRulesCount').textContent = rules.filter((rule) => rule.enabled).length;
    document.getElementById('totalRulesCount').textContent = rules.length;
    document.getElementById('recentAlertsCount').textContent = events.length;
    renderRules(rules);
    renderEvents(events);
  } catch (error) {
    errorBox.textContent = error.message || 'Alerts could not be loaded.';
    errorBox.hidden = false;
  }
}

void loadAlerts();
