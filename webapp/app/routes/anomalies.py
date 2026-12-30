"""Anomaly detection page and endpoint."""

import logging
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request

from app.clients import get_es, get_mongo_db
from app.services.anomaly_detection import detect_anomalies

logger = logging.getLogger(__name__)
anomalies = Blueprint("anomalies", __name__, url_prefix="/anomalies")


def _serialize_anomaly(document):
	timestamp = document.get("timestamp")
	return {
		"timestamp": timestamp.isoformat() if isinstance(timestamp, datetime) else timestamp,
		"count": document.get("count", 0),
		"error_rate": document.get("error_rate", 0),
		"score": document.get("score", 0),
	}


@anomalies.get("")
def anomalies_page():
	try:
		records = list(
			get_mongo_db().anomalies.find({}, {"_id": 0}).sort("timestamp", 1)
		)
		return render_template(
			"anomalies.html",
			page_title="Anomaly detection",
			breadcrumb="Monitoring",
			active_page="anomalies",
			anomalies=[_serialize_anomaly(record) for record in records],
		)
	except Exception:
		logger.exception("Could not retrieve anomaly results")
		return render_template(
			"anomalies.html",
			page_title="Anomaly detection",
			breadcrumb="Monitoring",
			active_page="anomalies",
			anomalies=[],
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
		collection = get_mongo_db().anomalies
		collection.delete_many({})
		if documents:
			collection.insert_many(documents)
	except Exception:
		logger.exception("Could not save anomaly detection results")
		return jsonify(error="Could not save anomaly detection results."), 503

	return jsonify(
		message=(
			f"Detection complete across {result['bucket_count']} non-empty "
			f"5-minute buckets; found {len(documents)} anomalies."
		),
		bucket_count=result["bucket_count"],
		anomalies=[_serialize_anomaly(document) for document in documents],
	)
