"""Anomaly detection page and endpoint."""

import logging
from datetime import datetime, timezone

from flask import Blueprint, jsonify, render_template, request

from app.clients import get_es, get_mongo_db
from app.services.anomaly_detection import detect_anomalies

logger = logging.getLogger(__name__)
anomalies = Blueprint("anomalies", __name__, url_prefix="/anomalies")


def _serialize_datetime(value):
	if not isinstance(value, datetime):
		return value
	if value.tzinfo is None:
		value = value.replace(tzinfo=timezone.utc)
	return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _serialize_anomaly(document):
	timestamp = document.get("timestamp")
	return {
		"timestamp": _serialize_datetime(timestamp),
		"count": document.get("count", 0),
		"error_rate": document.get("error_rate", 0),
		"score": document.get("score", 0),
		"severity": document.get("severity", "Low"),
		"reason": document.get("reason", "Run detection again to generate an explanation."),
	}


@anomalies.get("")
def anomalies_page():
	try:
		db = get_mongo_db()
		records = list(
			db.anomalies.find({}, {"_id": 0}).sort("timestamp", -1)
		)
		last_run = db.anomaly_runs.find_one({"_id": "latest"})
		return render_template(
			"anomalies.html",
			page_title="Anomaly detection",
			breadcrumb="Monitoring",
			active_page="anomalies",
			anomalies=[_serialize_anomaly(record) for record in records],
			last_run_at=(
				_serialize_datetime(last_run["last_run_at"])
				if last_run and isinstance(last_run.get("last_run_at"), datetime)
				else None
			),
		)
	except Exception:
		logger.exception("Could not retrieve anomaly results")
		return render_template(
			"anomalies.html",
			page_title="Anomaly detection",
			breadcrumb="Monitoring",
			active_page="anomalies",
			anomalies=[],
			last_run_at=None,
			load_error="Could not load saved anomaly results.",
		), 503


@anomalies.post("/detect")
def detect():
	if request.headers.get("X-Requested-With") != "XMLHttpRequest":
		return jsonify(error="CSRF validation failed."), 403

	try:
		response = get_es().search(
			index="logs-saas-*",
			size=0,
			query={"range": {"@timestamp": {"gte": "now-90d", "lte": "now"}}},
			aggs={
				"buckets": {
					"date_histogram": {
						"field": "@timestamp",
						"fixed_interval": "5m",
						"min_doc_count": 0,
						"extended_bounds": {"min": "now-90d", "max": "now"},
					},
					"aggs": {
						"errors": {
							"filter": {"range": {"status_code": {"gte": 500}}}
						}
					},
				}
			},
		)
		result = detect_anomalies(response["aggregations"]["buckets"]["buckets"])
	except ValueError as error:
		return jsonify(error=str(error)), 422
	except Exception:
		logger.exception("Anomaly detection failed")
		return jsonify(error="Anomaly detection is temporarily unavailable."), 503

	documents = [
		{
			**item,
			"timestamp": datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")),
		}
		for item in result["anomalies"]
	]
	try:
		db = get_mongo_db()
		collection = db.anomalies
		collection.delete_many({})
		if documents:
			collection.insert_many(documents)
		last_run_at = datetime.now(timezone.utc)
		db.anomaly_runs.update_one(
			{"_id": "latest"},
			{"$set": {
				"last_run_at": last_run_at,
				"bucket_count": result["bucket_count"],
				"anomaly_count": len(documents),
			}},
			upsert=True,
		)
	except Exception:
		logger.exception("Could not save anomaly detection results")
		return jsonify(error="Could not save anomaly detection results."), 503

	return jsonify(
		message=(
			f"Detection complete across {result['bucket_count']} qualifying "
			f"5-minute buckets; found {len(documents)} anomalies."
		),
		last_run_at=last_run_at.isoformat(),
		bucket_count=result["bucket_count"],
		anomalies=[_serialize_anomaly(document) for document in documents],
	)
