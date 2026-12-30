"""Shared pytest fixtures and cleanup for LogLens tests."""

import sys
from pathlib import Path

import pytest
from flask import Flask


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEBAPP_ROOT = PROJECT_ROOT / "webapp"
WORKER_ROOT = PROJECT_ROOT / "alert-worker"

sys.path.insert(0, str(WEBAPP_ROOT))
sys.path.insert(0, str(WORKER_ROOT))


@pytest.fixture
def flask_app():
	app = Flask(__name__)
	app.config["TESTING"] = True
	return app


@pytest.fixture
def isolated_upload_dir(tmp_path, monkeypatch):
	upload_dir = tmp_path / "uploads"
	upload_dir.mkdir()
	monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
	yield upload_dir


@pytest.fixture
def valid_csv_content():
	header = (
		"timestamp,level,service,endpoint,http_method,status_code,"
		"response_time_ms,client_ip,user_id,trace_id,message"
	)
	row = (
		"2026-12-30T10:00:00Z,INFO,api,/health,GET,200,12.5,"
		"192.0.2.1,u1,t1,ok"
	)
	return f"{header}\n{row}\n".encode()


@pytest.fixture(autouse=True)
def reset_lazy_clients():
	"""Reset process-wide client singletons before and after every test."""
	clients = sys.modules.get("app.clients")
	if clients is None:
		yield
		return

	clients._es_client = None
	clients._mongo_client = None
	clients._mongo_db = None
	clients._redis_client = None
	yield
	clients._es_client = None
	clients._mongo_client = None
	clients._mongo_db = None
	clients._redis_client = None
