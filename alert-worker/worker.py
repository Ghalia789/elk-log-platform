"""Evaluate enabled LogLens alert rules against Elasticsearch."""

import logging
import os
import time
from datetime import datetime, timezone

from elasticsearch import Elasticsearch
from pymongo import MongoClient
from redis import Redis


POLL_SECONDS = int(os.getenv("ALERT_POLL_SECONDS", "60"))
ES_HOST = os.getenv("ES_HOST", "http://elasticsearch:9200")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongodb:27017")
MONGO_DB = os.getenv("MONGO_DB", "loglens")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("alert-worker")

mongo = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
database = mongo[MONGO_DB]
es = Elasticsearch(ES_HOST, request_timeout=5)
redis = Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=5, socket_timeout=5)


def build_count_query(rule):
	window_minutes = int(rule.get("window_minutes", 30))
	filters = [{"range": {"@timestamp": {"gte": f"now-{window_minutes}m", "lte": "now"}}}]

	level = rule.get("level")
	if level:
		filters.append({"term": {"level": str(level).upper()}})

	service = rule.get("service")
	if service:
		filters.append({"term": {"service": str(service)}})

	must = []
	query = rule.get("query", "")
	if query:
		must.append({"simple_query_string": {"query": str(query), "fields": ["message"]}})

	return {"bool": {"must": must, "filter": filters}}


def evaluate_rule(rule):
	count = es.count(index="logs-saas-*", query=build_count_query(rule))["count"]
	threshold = int(rule.get("threshold", 1))
	return count, count >= threshold


def trigger_rule(rule, count):
	now = datetime.now(timezone.utc)
	rule_id = rule["_id"]
	cooldown_minutes = int(rule.get("cooldown_minutes", 30))
	cooldown_key = f"alert:cooldown:{rule_id}"

	cooldown_set = redis.set(cooldown_key, "1", ex=cooldown_minutes * 60, nx=True) if cooldown_minutes > 0 else True
	if not cooldown_set:
		return False

	database.alerts.insert_one({
		"rule_id": rule_id,
		"rule_name": rule.get("name"),
		"count": count,
		"threshold": int(rule.get("threshold", 1)),
		"window_minutes": int(rule.get("window_minutes", 30)),
		"fired_at": now,
	})
	database.alert_rules.update_one({"_id": rule_id}, {"$set": {"last_triggered_at": now, "updated_at": now}})
	logger.warning("Alert triggered: rule=%s count=%s", rule.get("name"), count)
	return True


def evaluate_all():
	rules = list(database.alert_rules.find({"enabled": True}))
	for rule in rules:
		try:
			count, triggered = evaluate_rule(rule)
			if triggered:
				trigger_rule(rule, count)
		except Exception:
			logger.exception("Could not evaluate alert rule %s", rule.get("name", rule.get("_id")))


if __name__ == "__main__":
	logger.info("Alert worker started: polling every %s seconds", POLL_SECONDS)
	while True:
		try:
			mongo.admin.command("ping")
			es.count(index="logs-saas-*", query={"match_all": {}})
			redis.ping()
			evaluate_all()
		except Exception:
			logger.exception("Alert worker dependency check failed")
		time.sleep(POLL_SECONDS)
