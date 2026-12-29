"""Evaluate enabled LogLens alert rules against Elasticsearch."""

import json
import logging
import os
import smtplib
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from urllib.request import Request, urlopen

from elasticsearch import Elasticsearch
from pymongo import MongoClient
from redis import Redis


POLL_SECONDS = int(os.getenv("ALERT_POLL_SECONDS", "60"))
ES_HOST = os.getenv("ES_HOST", "http://elasticsearch:9200")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongodb:27017")
MONGO_DB = os.getenv("MONGO_DB", "loglens")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")
ALERT_WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "")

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


def notification_payload(rule, count):
	return {
		"alert": rule.get("name"),
		"count": count,
		"threshold": int(rule.get("threshold", 1)),
		"window_minutes": int(rule.get("window_minutes", 30)),
		"level": rule.get("level"),
		"service": rule.get("service"),
		"query": rule.get("query", ""),
		"fired_at": datetime.now(timezone.utc).isoformat(),
	}


def send_email_notification(rule, count):
	if not SMTP_HOST or not SMTP_FROM or not ALERT_EMAIL_TO:
		return {"channel": "email", "status": "skipped", "reason": "SMTP is not configured"}

	payload = notification_payload(rule, count)
	message = EmailMessage()
	message["Subject"] = f"LogLens alert: {payload['alert']}"
	message["From"] = SMTP_FROM
	message["To"] = ALERT_EMAIL_TO
	message.set_content(json.dumps(payload, indent=2))

	try:
		with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
			smtp.ehlo()
			if SMTP_USER:
				smtp.starttls()
				smtp.login(SMTP_USER, SMTP_PASSWORD)
			smtp.send_message(message)
		return {"channel": "email", "status": "sent"}
	except Exception as exc:
		return {"channel": "email", "status": "failed", "reason": str(exc)}


def send_webhook_notification(rule, count):
	if not ALERT_WEBHOOK_URL:
		return {"channel": "webhook", "status": "skipped", "reason": "Webhook URL is not configured"}

	body = json.dumps(notification_payload(rule, count)).encode("utf-8")
	request = Request(ALERT_WEBHOOK_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
	try:
		with urlopen(request, timeout=10) as response:
			if 200 <= response.status < 300:
				return {"channel": "webhook", "status": "sent", "status_code": response.status}
			return {"channel": "webhook", "status": "failed", "status_code": response.status}
	except Exception as exc:
		return {"channel": "webhook", "status": "failed", "reason": str(exc)}


def trigger_rule(rule, count):
	now = datetime.now(timezone.utc)
	rule_id = rule["_id"]
	cooldown_minutes = int(rule.get("cooldown_minutes", 30))
	cooldown_key = f"alert:cooldown:{rule_id}"

	cooldown_set = redis.set(cooldown_key, "1", ex=cooldown_minutes * 60, nx=True) if cooldown_minutes > 0 else True
	if not cooldown_set:
		return False

	notifications = []
	channels = rule.get("notification_channels", [])
	if "email" in channels:
		notifications.append(send_email_notification(rule, count))
	if "webhook" in channels:
		notifications.append(send_webhook_notification(rule, count))

	alert = {
		"rule_id": rule_id,
		"rule_name": rule.get("name"),
		"count": count,
		"threshold": int(rule.get("threshold", 1)),
		"window_minutes": int(rule.get("window_minutes", 30)),
		"notifications": notifications,
		"fired_at": now,
	}
	result = database.alerts.insert_one(alert)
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
