"""Focused mock-backed tests for advanced LogLens modules."""

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from flask import Flask
from io import BytesIO

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webapp"))

from app import _kibana_dashboard_urls
from app import clients
from app.models import alerts as alert_models
from app.models import files as file_models
from app.routes.alerts import alerts
from app.routes.api import api
from app.routes.search import search
from app.routes.upload import upload
from app.services import cache
from app.services.anomaly_detection import detect_anomalies
from app.services.search_query import parse_search_params
from app.services.validation import (
	ValidationError,
	get_format,
	preview_content,
	validate_csv,
	validate_json,
	validate_txt,
	validate_upload,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alert-worker"))
import worker


def app_with(*blueprints):
	app = Flask(__name__)
	for blueprint in blueprints:
		app.register_blueprint(blueprint)
	return app


@pytest.mark.parametrize("filename,expected", [
	("logs.csv", "csv"),
	("LOGS.JSON", "json"),
	("logs.txt", "txt"),
])
def test_validation_format_normalization(filename, expected):
	assert get_format(filename) == expected


def test_validation_rejects_empty_and_malformed_formats():
	with pytest.raises(ValidationError):
		validate_csv(b"")
	with pytest.raises(ValidationError):
		validate_csv(b"\xff")
	with pytest.raises(ValidationError):
		validate_json(b'[1]')
	with pytest.raises(ValidationError):
		validate_txt(b"  ")
	with pytest.raises(ValidationError):
		validate_upload("logs.exe", b"data", 1024)


def test_validation_accepts_json_arrays_and_previews():
	content = b'[{"message":"one"},{"message":"two"}]'
	validate_json(content)
	assert preview_content(content, "json") == [{"message": "one"}, {"message": "two"}]
	assert preview_content(b"first\nsecond\n", "txt") == ["first", "second"]


def test_validation_rejects_too_large_and_invalid_json_line():
	with pytest.raises(ValidationError) as exc:
		validate_upload("logs.txt", b"data", 1)
	assert exc.value.status_code == 413
	with pytest.raises(ValidationError):
		validate_json(b'{"message": 1}\nnot-json\n')


def test_search_params_validation_edges():
	with pytest.raises(ValueError):
		parse_search_params({"page": "bad"})
	with pytest.raises(ValueError):
		parse_search_params({"per_page": "201"})
	with pytest.raises(ValueError):
		parse_search_params({"sort": "message"})
	with pytest.raises(ValueError):
		parse_search_params({"order": "sideways"})
	with pytest.raises(ValueError):
		parse_search_params({"from": "bad"})
	with pytest.raises(ValueError):
		parse_search_params({"from": "2026-12-02", "to": "2026-12-01"})


def test_kibana_fallback_and_urls():
	assert _kibana_dashboard_urls("http://localhost:5601/", "") == ("http://localhost:5601", "")
	dashboard, embed = _kibana_dashboard_urls("http://localhost:5601/", "dashboard/id")
	assert "/view/dashboard%2Fid" in dashboard
	assert embed.startswith(dashboard + "?embed=true")


@pytest.mark.parametrize("operation,status", [
	(lambda: None, "up"),
	(lambda: (_ for _ in ()).throw(RuntimeError("offline")), "down"),
])
def test_dependency_check(operation, status):
	result = clients._check(operation)
	assert result["status"] == status
	assert result["error"] is None if status == "up" else result["error"] == "offline"


def test_check_all_and_index_creation_with_mocks():
	with patch("app.clients.check_es", return_value={"status": "up"}), \
	     patch("app.clients.check_mongo", return_value={"status": "up"}), \
	     patch("app.clients.check_redis", return_value={"status": "up"}):
		assert set(clients.check_all()) == {"elasticsearch", "mongodb", "redis"}

	database = MagicMock()
	with patch("app.clients.get_mongo_db", return_value=database):
		clients._create_mongo_indexes()
	assert database.files.create_index.call_count == 1
	assert database.alerts.create_index.call_count == 1


def test_startup_checks_retry_and_skip_indexes():
	up = {"status": "up", "latency_ms": 1, "error": None}
	down = {"status": "down", "latency_ms": 1, "error": "offline"}
	with patch("app.clients.check_es", side_effect=[down, up]), \
	     patch("app.clients.check_mongo", return_value=down), \
	     patch("app.clients.check_redis", return_value=up), \
	     patch("app.clients.time.sleep") as sleep:
		results = clients.startup_checks(retries=2)
	assert results["elasticsearch"]["status"] == "up"
	assert results["mongodb"]["status"] == "down"
	assert sleep.call_count == 2


def test_cache_helpers_use_redis_and_degrade_safely():
	redis = MagicMock()
	redis.get.side_effect = ['{"ok": true}', None]
	with patch("app.services.cache.get_redis", return_value=redis):
		assert cache.get_search({"q": "error"}) == {"ok": True}
		cache.set_search({"q": "error"}, {"ok": True})
		assert cache.get_stats() is None
		cache.set_stats({"total_logs": 1})
		cache.invalidate_searches()
	assert redis.set.call_count >= 2


def test_cache_helpers_handle_redis_errors():
	with patch("app.services.cache.get_redis", side_effect=RuntimeError("offline")):
		assert cache.get_search({"q": "error"}) is None
		assert cache.get_stats() is None
		cache.set_search({"q": "error"}, {})
		cache.set_stats({})
		cache.invalidate_searches()


def test_alert_model_validation_and_serialization():
	now = datetime(2026, 12, 30, tzinfo=timezone.utc)
	document = {
		"_id": "507f1f77bcf86cd799439011",
		"name": "High errors",
		"threshold": 5,
		"window_minutes": 10,
		"enabled": True,
		"notification_channels": ["webhook"],
		"cooldown_minutes": 15,
		"created_at": now,
		"updated_at": now,
		"last_triggered_at": None,
	}
	serialized = alert_models.serialize_rule(document)
	assert serialized["name"] == "High errors"
	assert serialized["created_at"].startswith("2026-12-30")
	with pytest.raises(ValueError):
		alert_models.validate_rule({"name": "bad", "threshold": True, "window_minutes": 5})
	with pytest.raises(ValueError):
		alert_models.validate_rule({"name": "bad", "threshold": 5, "window_minutes": 5, "extra": True})


def test_alert_model_crud_and_history_mocked():
	database = MagicMock()
	now = datetime(2026, 12, 30, tzinfo=timezone.utc)
	inserted = MagicMock(inserted_id="507f1f77bcf86cd799439011")
	database.alert_rules.insert_one.return_value = inserted
	database.alert_rules.find_one.return_value = {
		"_id": "507f1f77bcf86cd799439011",
		"name": "Rule",
		"threshold": 5,
		"window_minutes": 10,
		"created_at": now,
		"updated_at": now,
	}
	with patch("app.models.alerts.get_mongo_db", return_value=database):
		created = alert_models.create_rule({
			"name": "Rule", "threshold": 5, "window_minutes": 10,
		})
		assert created["name"] == "Rule"
		assert alert_models.get_rule("507f1f77bcf86cd799439011") is not None
		assert alert_models.get_rule("bad") is None

	database.alerts.count_documents.return_value = 0
	database.alerts.find.return_value.sort.return_value.limit.return_value = []
	with patch("app.models.alerts.get_mongo_db", return_value=database):
		assert alert_models.list_alert_history() == {"items": [], "total": 0}


def test_file_model_operations_mocked():
	database = MagicMock()
	collection = database.files
	collection.find.return_value.sort.return_value.skip.return_value.limit.return_value = []
	collection.count_documents.return_value = 0
	with patch("app.models.files.get_mongo_db", return_value=database):
		assert file_models.list_files(1, 50) == {"items": [], "total": 0, "page": 1, "per_page": 50}
		document = file_models.create_file("u1", "logs.csv", "/uploads/u1__logs.csv", 100, "csv")
		assert document["upload_id"] == "u1"
		file_models.update_status("u1", "indexed", 20)


def test_alert_api_success_routes_are_mocked():
	app = app_with(alerts)
	payload = {"id": "r1", "name": "Rule", "threshold": 5, "window_minutes": 10}
	with patch("app.routes.alerts.list_rules", return_value={"items": [payload], "total": 1}), \
	     patch("app.routes.alerts.create_rule", return_value={"_id": "r1", "name": "Rule", "threshold": 5, "window_minutes": 10}), \
	     patch("app.routes.alerts.serialize_rule", return_value=payload), \
	     patch("app.routes.alerts.get_rule", return_value={"_id": "r1", "name": "Rule"}), \
	     patch("app.routes.alerts.update_rule", return_value={"_id": "r1", "name": "Updated"}), \
	     patch("app.routes.alerts.delete_rule", return_value=True), \
	     patch("app.routes.alerts.list_alert_history", return_value={"items": [], "total": 0}):
		client = app.test_client()
		assert client.get("/alerts/rules").status_code == 200
		assert client.post("/alerts/rules", json={"name": "Rule", "threshold": 5, "window_minutes": 10}).status_code == 201
		assert client.put("/alerts/rules/r1", json={"name": "Updated"}).status_code == 200
		assert client.delete("/alerts/rules/r1").status_code == 200
		assert client.get("/alerts/history").status_code == 200


def test_alert_api_error_routes_are_mocked():
	app = app_with(alerts)
	client = app.test_client()
	with patch("app.routes.alerts.list_rules", side_effect=RuntimeError("offline")):
		assert client.get("/alerts/rules").status_code == 503
	with patch("app.routes.alerts.create_rule", side_effect=RuntimeError("offline")):
		response = client.post("/alerts/rules", json={"name": "Rule", "threshold": 5, "window_minutes": 10})
		assert response.status_code == 503


def test_upload_preview_and_status_routes_are_mocked(tmp_path):
	app = app_with(upload)
	app.config["TESTING"] = True
	client = app.test_client()

	response = client.post(
		"/upload/preview",
		data={"file": (BytesIO(b"timestamp,level\n2026-01-01T00:00:00Z,INFO\n"), "logs.csv")},
		content_type="multipart/form-data",
	)
	assert response.status_code == 400

	file_record = {"uploaded_at": datetime.now(timezone.utc)}
	es = MagicMock()
	es.count.return_value = {"count": 3}
	with patch("app.routes.upload.get_file", return_value=file_record), \
	     patch("app.routes.upload.get_es", return_value=es), \
	     patch("app.routes.upload.update_status"):
		response = client.get("/upload/u1/status")
	assert response.status_code == 200
	assert response.get_json()["status"] == "indexed"


def test_upload_save_route_is_mocked(isolated_upload_dir, valid_csv_content):
	app = app_with(upload)
	client = app.test_client()
	with patch("app.routes.upload.create_file"), \
	     patch("app.routes.upload.invalidate_searches"), \
	     patch("app.routes.upload.os.chown") as chown, \
	     patch("app.routes.upload.os.chmod") as chmod:
		response = client.post(
			"/upload",
			data={"file": (BytesIO(valid_csv_content), "logs.csv")},
			content_type="multipart/form-data",
		)
	assert response.status_code == 202
	assert response.get_json()["format"] == "csv"
	assert list(isolated_upload_dir.glob("*__logs.csv"))
	assert chown.call_args.args[1:] == (-1, 1000)
	assert chmod.call_args.args[1] == 0o640


def test_search_run_search_cache_and_history():
	params = {"q": "error", "level": "", "service": "", "from": None, "to": None,
	          "page": 1, "per_page": 50, "sort": "timestamp", "order": "desc"}
	with patch("app.routes.search.get_search", return_value={"total": 1, "items": []}), \
	     patch("app.routes.search.get_mongo_db") as mongo:
		mongo.return_value.searches.insert_one = MagicMock()
		from app.routes.search import run_search
		result, status = run_search(params)
	assert status == "HIT"
	assert result["total"] == 1


def test_search_api_miss_route_and_export_errors():
	app = app_with(search)
	client = app.test_client()
	es = MagicMock()
	es.search.return_value = {"hits": {"hits": [], "total": {"value": 0}}, "took": 2}
	with patch("app.routes.search.get_search", return_value=None), \
	     patch("app.routes.search.set_search"), \
	     patch("app.routes.search.get_es", return_value=es), \
	     patch("app.routes.search.get_mongo_db") as mongo:
		mongo.return_value.searches.insert_one = MagicMock()
		response = client.get("/search?q=error")
	assert response.status_code == 200
	assert response.get_json()["total"] == 0

	with patch("app.routes.search.parse_search_params", side_effect=ValueError("bad")):
		assert client.get("/search/export.csv").status_code == 400


def test_versioned_api_routes_with_mocks():
	app = app_with(api)
	client = app.test_client()

	es = MagicMock()
	es.search.return_value = {"hits": {"hits": [], "total": {"value": 0}}, "took": 1}
	with patch("app.routes.api.run_search", return_value=({"total": 0, "items": []}, "MISS")):
		assert client.get("/api/v1/logs").status_code == 200

	es.search.return_value = {"hits": {"hits": [], "total": 0}, "took": 1}
	with patch("app.routes.api.get_es", return_value=es):
		assert client.get("/api/v1/logs/missing").status_code == 404

	with patch("app.routes.api.get_stats", return_value={"total_logs": 10}):
		response = client.get("/api/v1/stats")
	assert response.status_code == 200
	assert response.get_json()["total_logs"] == 10


def test_versioned_api_stats_aggregation():
	app = app_with(api)
	es = MagicMock()
	es.search.return_value = {
		"hits": {"total": {"value": 12}},
		"aggregations": {
			"logs_today": {"doc_count": 4},
			"error_logs": {"doc_count": 2},
			"logs_by_level": {"buckets": [{"key": "ERROR", "doc_count": 2}]},
			"logs_per_hour": {"buckets": [{"key_as_string": "2026-12-30T10:00:00Z", "doc_count": 3}]},
		},
	}
	mongo = MagicMock()
	mongo.files.count_documents.return_value = 2
	with patch("app.routes.api.get_stats", return_value=None), \
	     patch("app.routes.api.get_es", return_value=es), \
	     patch("app.routes.api.get_mongo_db", return_value=mongo), \
	     patch("app.routes.api.set_stats"):
		response = app.test_client().get("/api/v1/stats")
	assert response.status_code == 200
	assert response.get_json()["files_uploaded"] == 2


def test_alert_worker_query_and_notifications():
	rule = {
		"name": "High errors", "threshold": 5, "window_minutes": 15,
		"level": "error", "service": "api", "query": "timeout",
	}
	query = worker.build_count_query(rule)
	assert len(query["bool"]["filter"]) == 3
	worker.es.count = MagicMock(return_value={"count": 8})
	assert worker.evaluate_rule(rule) == (8, True)
	assert worker.notification_payload(rule, 8)["count"] == 8

	with patch("worker.ALERT_WEBHOOK_URL", ""):
		assert worker.send_webhook_notification(rule, 8)["status"] == "skipped"
	with patch("worker.SMTP_HOST", ""):
		assert worker.send_email_notification(rule, 8)["status"] == "skipped"


def test_anomaly_detection_filters_small_buckets_and_explains_outlier():
	buckets = [
		{
			"key_as_string": f"2026-12-30T00:{index:02d}:00.000Z",
			"doc_count": 100,
			"errors": {"doc_count": 4},
		}
		for index in range(50)
	]
	buckets.append({
		"key_as_string": "2026-12-30T01:00:00.000Z",
		"doc_count": 1200,
		"errors": {"doc_count": 900},
	})
	buckets.append({
		"key_as_string": "2026-12-30T01:10:00.000Z",
		"doc_count": 9,
		"errors": {"doc_count": 9},
	})

	result = detect_anomalies(buckets)

	assert result["bucket_count"] == 51
	assert len(result["anomalies"]) == 1
	assert result["anomalies"][0]["count"] == 1200
	assert result["anomalies"][0]["severity"] == "High"
	assert result["anomalies"][0]["reason"] == (
		"Traffic spike: 1200 logs (typical 100); Error rate 75% (typical 4%)"
	)


def test_anomaly_detection_discards_anomalies_below_both_medians(monkeypatch):
	class FixedIsolationForest:
		def __init__(self, contamination, random_state):
			assert contamination == 0.01
			assert random_state == 42

		def fit_predict(self, features):
			assert len(features) == 52
			return [1] * 50 + [-1, -1]

		def decision_function(self, features):
			return [0.0] * 50 + [-0.6, -0.5]

	monkeypatch.setattr(
		"app.services.anomaly_detection.IsolationForest",
		FixedIsolationForest,
	)
	buckets = [
		{
			"key_as_string": f"2026-12-30T00:{index:02d}:00.000Z",
			"doc_count": 100,
			"errors": {"doc_count": 4},
		}
		for index in range(50)
	]
	buckets.extend([
		{
			"key_as_string": "2026-12-30T01:00:00.000Z",
			"doc_count": 10,
			"errors": {"doc_count": 0},
		},
		{
			"key_as_string": "2026-12-30T01:05:00.000Z",
			"doc_count": 1000,
			"errors": {"doc_count": 500},
		},
	])

	result = detect_anomalies(buckets)

	assert [item["count"] for item in result["anomalies"]] == [1000]
	assert result["anomalies"][0]["severity"] == "High"


def test_anomaly_detection_rejects_post_without_same_origin_header():
	from app.routes.anomalies import anomalies as anomaly_routes

	response = app_with(anomaly_routes).test_client().post("/anomalies/detect")

	assert response.status_code == 403
