const runButton = document.getElementById('runDetection');
const messageBox = document.getElementById('anomalyMessage');
const rows = document.getElementById('anomalyRows');
const chartCanvas = document.getElementById('anomalyChart');
let chart;

function showMessage(message, isError = false) {
  messageBox.textContent = message;
  messageBox.hidden = !message;
  messageBox.classList.toggle('anomaly-error', isError);
}

function formatTimestamp(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function renderAnomalies(anomalies) {
  if (!anomalies.length) {
    rows.innerHTML = '<tr><td class="search-empty" colspan="4">No anomalous buckets were detected.</td></tr>';
  } else {
    rows.replaceChildren(...anomalies.map((item) => {
      const row = document.createElement('tr');
      [
        formatTimestamp(item.timestamp),
        item.count,
        `${(item.error_rate * 100).toFixed(2)}%`,
        Number(item.score).toFixed(6),
      ].forEach((value) => {
        const cell = document.createElement('td');
        cell.textContent = String(value);
        row.append(cell);
      });
      return row;
    }));
  }

  chart?.destroy();
  chart = new Chart(chartCanvas, {
    type: 'scatter',
    data: {
      datasets: [{
        label: 'Flagged buckets',
        data: anomalies.map((item) => ({
          x: item.count,
          y: item.error_rate,
          timestamp: item.timestamp,
        })),
        backgroundColor: '#D85B5B',
        pointRadius: 5,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            label: (context) => {
              const point = context.raw;
              return `${formatTimestamp(point.timestamp)} · ${point.x} logs · ${(point.y * 100).toFixed(2)}% errors`;
            },
          },
        },
      },
      scales: {
        x: { title: { display: true, text: 'Log count' } },
        y: { title: { display: true, text: 'Error rate' }, ticks: { callback: (value) => `${(value * 100).toFixed(0)}%` } },
      },
    },
  });
}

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
    renderAnomalies(payload.anomalies);
    showMessage(payload.message);
  } catch (error) {
    showMessage(error.message || 'Anomaly detection failed.', true);
  } finally {
    runButton.disabled = false;
  }
});

renderAnomalies(initialAnomalies);
