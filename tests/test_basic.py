"""Small service-free tests for validation and Elasticsearch query helpers."""

import sys
from unittest.mock import patch
from pathlib import Path

import pytest
from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webapp"))

from app.services.search_query import build_query, pagination_offset
from app.services.validation import EXPECTED_COLUMNS, ValidationError, validate_csv, validate_json, validate_upload
from app.routes import main
from app.routes.search import search
from app.routes.alerts import alerts
from app.models.alerts import validate_rule
from app import _kibana_dashboard_urls

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alert-worker"))
from worker import notification_payload, send_webhook_notification


def create_search_test_app():
	template_folder = Path(__file__).resolve().parents[1] / "webapp" / "app" / "templates"
	app = Flask(__name__, template_folder=str(template_folder))
	app.register_blueprint(main)
	app.register_blueprint(search)
	app.register_blueprint(alerts)
	@app.context_processor
	def inject_dashboard_embed():
		return {
			"kibana_dashboard_id": "dashboard-id",
			"kibana_dashboard_embed_url": "http://localhost:5601/embed/dashboard-id",
		}
	return app


def test_valid_csv_passes_validation():
	header = ",".join(EXPECTED_COLUMNS)
	row = "2026-11-25T10:00:00Z,INFO,api,/health,GET,200,12.5,192.0.2.1,u1,t1,ok"
	validate_csv(f"{header}\n{row}\n".encode())


def test_csv_with_wrong_column_count_fails():
	header = ",".join(EXPECTED_COLUMNS)
	content = f"{header}\nonly,two\n".encode()
	with pytest.raises(ValidationError):
		validate_csv(content)


def test_invalid_json_line_fails():
	with pytest.raises(ValidationError):
		validate_json(b'{"message": broken}\n')


def test_wrong_extension_fails():
	with pytest.raises(ValidationError):
		validate_upload("logs.exe", b"", 1024)


def test_build_query_text_only():
	assert build_query({"q": "error timeout"}) == {
		"bool": {
			"must": [{"simple_query_string": {"query": "error timeout", "fields": ["message"]}}],
			"filter": [],
		}
	}


def test_build_query_level_filter():
	assert build_query({"level": "ERROR"}) == {
		"bool": {"must": [], "filter": [{"term": {"level": "ERROR"}}]}
	}


def test_build_query_date_range():
	assert build_query({"from": "2026-11-25T00:00:00+00:00", "to": "2026-11-25T23:59:59+00:00"}) == {
		"bool": {
			"must": [],
			"filter": [{"range": {"@timestamp": {
				"gte": "2026-11-25T00:00:00+00:00",
				"lte": "2026-11-25T23:59:59+00:00",
			}}}],
		}
	}


def test_pagination_offset():
	assert pagination_offset({"page": 3, "per_page": 50}) == 100


def test_kibana_dashboard_urls_use_configured_id_and_browser_base_url():
	dashboard_url, embed_url = _kibana_dashboard_urls(
		"https://logs.example.test/", "loglens-saas-monitoring-dashboard"
	)

	assert dashboard_url == "https://logs.example.test/app/dashboards#/view/loglens-saas-monitoring-dashboard"
	assert embed_url == (
		f"{dashboard_url}?embed=true&_a=(viewMode:view)&_g="
		"(refreshInterval:(pause:!f,value:30000),time:(from:now-90d,to:now))"
	)


def test_kibana_dashboard_urls_fall_back_when_id_is_missing():
	assert _kibana_dashboard_urls("http://localhost:5601/", "") == ("http://localhost:5601", "")


def test_search_pages_render_from_base_layout():
	client = create_search_test_app().test_client()

	assert client.get("/search/ui").status_code == 200
	assert client.get("/history").status_code == 200


def test_dashboard_renders_embed_without_direct_kibana_links():
	response = create_search_test_app().test_client().get("/")

	assert response.status_code == 200
	assert b'<iframe' in response.data
	assert b'src="http://localhost:5601/embed/dashboard-id"' in response.data
	assert b'href="http://localhost:5601' not in response.data
	assert b'Open Kibana' not in response.data


def test_alert_rule_validation_rejects_invalid_values():
	with pytest.raises(ValueError):
		validate_rule({"name": "", "threshold": 0, "window_minutes": 5})

	with pytest.raises(ValueError):
		validate_rule({"name": "High error rate", "threshold": 10, "window_minutes": 0})


def test_alert_rule_create_endpoint_validates_payload():
	client = create_search_test_app().test_client()

	response = client.post("/alerts/rules", json={"name": "", "threshold": 0, "window_minutes": 5})

	assert response.status_code == 400
	assert b'name must be a non-empty string' in response.data


def test_alert_rule_missing_endpoint_returns_404():
	client = create_search_test_app().test_client()

	with patch("app.routes.alerts.get_rule", return_value=None):
		response = client.get("/alerts/rules/not-an-object-id")

	assert response.status_code == 404
	assert b'Alert rule not found' in response.data


def test_alert_notification_payload():
	payload = notification_payload({
		"name": "High error rate",
		"threshold": 5,
		"window_minutes": 10,
		"level": "ERROR",
		"service": "api",
		"query": "status_code >= 500",
	}, 8)

	assert payload["alert"] == "High error rate"
	assert payload["count"] == 8
	assert payload["threshold"] == 5
	assert payload["fired_at"]


def test_alert_webhook_returns_skipped_when_unconfigured():
	with patch("worker.ALERT_WEBHOOK_URL", ""):
		result = send_webhook_notification({"name": "Test"}, 2)

	assert result == {"channel": "webhook", "status": "skipped", "reason": "Webhook URL is not configured"}


def test_alert_history_endpoint():
	client = create_search_test_app().test_client()
	payload = {
		"items": [{
			"id": "a1", "rule_id": "r1", "rule_name": "High error rate",
			"count": 8, "threshold": 5, "window_minutes": 10,
			"notifications": [{"channel": "webhook", "status": "sent"}],
			"fired_at": "2026-12-29T16:00:00+00:00",
		}],
		"total": 1,
	}

	with patch("app.routes.alerts.list_alert_history", return_value=payload):
		response = client.get("/alerts/history")

	assert response.status_code == 200
	assert response.get_json()["total"] == 1
	assert response.get_json()["items"][0]["rule_name"] == "High error rate"


def test_alert_dashboard_page_renders():
	response = create_search_test_app().test_client().get("/alerts/ui")

	assert response.status_code == 200
	assert b'Alert rules' in response.data
	assert b'Recent alerts' in response.data


def test_csv_export_escapes_values_and_uses_attachment_headers():
	client = create_search_test_app().test_client()
	es_response = {
		"hits": {"hits": [{"_id": "evt-1", "_source": {
			"@timestamp": "2026-12-01T10:00:00Z", "level": "ERROR", "service": "api",
			"endpoint": "/search", "status_code": 500, "response_time_ms": 4.2,
			"message": 'failure, said "retry"',
		}}]},
		"took": 1,
	}
	with patch("app.routes.search.get_es") as get_es_mock:
		get_es_mock.return_value.search.return_value = es_response
		response = client.get("/search/export.csv?q=error")

	assert response.status_code == 200
	assert response.mimetype == "text/csv"
	assert response.headers["Content-Disposition"].startswith("attachment;")
	assert b'"failure, said ""retry"""' in response.data
	get_es_mock.return_value.search.assert_called_once()
	assert get_es_mock.return_value.search.call_args.kwargs["size"] == 10000