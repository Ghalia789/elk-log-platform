const errorBox = document.getElementById('alertsError');
const rulesBody = document.getElementById('alertRulesRows');
const eventsBody = document.getElementById('alertEventsRows');

function display(value) {
  return value === null || value === undefined || value === '' ? '—' : String(value);
}

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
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
      rule.enabled ? 'Enabled' : 'Disabled',
      formatDate(rule.last_triggered_at),
    ];
    values.forEach((value, index) => {
      const cell = document.createElement('td');
      if (index === 4) {
        cell.innerHTML = `<span class="alert-status ${rule.enabled ? 'is-enabled' : 'is-disabled'}">${value}</span>`;
      } else {
        cell.textContent = value;
      }
      row.append(cell);
    });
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
