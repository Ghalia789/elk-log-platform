"""Small service-free tests for validation and Elasticsearch query helpers."""

import sys
from unittest.mock import patch
from pathlib import Path

import pytest
from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webapp"))

from app.services.search_query import build_query, pagination_offset
from app.services.validation import EXPECTED_COLUMNS, ValidationError, validate_csv, validate_json, validate_upload
from app.routes.search import search


def create_search_test_app():
	template_folder = Path(__file__).resolve().parents[1] / "webapp" / "app" / "templates"
	app = Flask(__name__, template_folder=str(template_folder))
	app.register_blueprint(search)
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


def test_search_pages_render_from_base_layout():
	client = create_search_test_app().test_client()

	assert client.get("/search/ui").status_code == 200
	assert client.get("/history").status_code == 200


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