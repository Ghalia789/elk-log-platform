"""MongoDB operations for alert rules."""

from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId

from app.clients import get_mongo_db


ALLOWED_LEVELS = {"DEBUG", "INFO", "WARN", "WARNING", "ERROR", "CRITICAL"}


def serialize_rule(document):
	return {
		"id": str(document["_id"]),
		"name": document.get("name", ""),
		"query": document.get("query", ""),
		"level": document.get("level"),
		"service": document.get("service"),
		"threshold": document.get("threshold"),
		"window_minutes": document.get("window_minutes"),
		"enabled": document.get("enabled", True),
		"notification_channels": document.get("notification_channels", []),
		"cooldown_minutes": document.get("cooldown_minutes", 30),
		"created_at": _datetime_iso(document.get("created_at")),
		"updated_at": _datetime_iso(document.get("updated_at")),
		"last_triggered_at": _datetime_iso(document.get("last_triggered_at")),
	}


def _datetime_iso(value):
	return value.isoformat() if value else None


def validate_rule(payload, *, partial=False):
	if not isinstance(payload, dict):
		raise ValueError("Request body must be a JSON object.")

	allowed = {
		"name", "query", "level", "service", "threshold", "window_minutes",
		"enabled", "notification_channels", "cooldown_minutes",
	}
	unknown = set(payload) - allowed
	if unknown:
		raise ValueError(f"Unknown field(s): {', '.join(sorted(unknown))}.")

	if not partial:
		missing = [field for field in ("name", "threshold", "window_minutes") if field not in payload]
		if missing:
			raise ValueError(f"Missing required field(s): {', '.join(missing)}.")

	values = dict(payload)
	if "name" in values:
		if not isinstance(values["name"], str) or not values["name"].strip():
			raise ValueError("name must be a non-empty string.")
		values["name"] = values["name"].strip()
	if "query" in values:
		if not isinstance(values["query"], str):
			raise ValueError("query must be a string.")
	if "level" in values:
		if values["level"] is not None:
			if not isinstance(values["level"], str):
				raise ValueError("level must be a string or null.")
			values["level"] = values["level"].strip().upper()
			if values["level"] and values["level"] not in ALLOWED_LEVELS:
				raise ValueError("level is not supported.")
	if "service" in values:
		if values["service"] is not None and not isinstance(values["service"], str):
			raise ValueError("service must be a string or null.")
	if "threshold" in values:
		if not isinstance(values["threshold"], int) or isinstance(values["threshold"], bool) or values["threshold"] < 1:
			raise ValueError("threshold must be a positive integer.")
	if "window_minutes" in values:
		if not isinstance(values["window_minutes"], int) or isinstance(values["window_minutes"], bool) or values["window_minutes"] < 1:
			raise ValueError("window_minutes must be a positive integer.")
	if "enabled" in values:
		if not isinstance(values["enabled"], bool):
			raise ValueError("enabled must be a boolean.")
	if "notification_channels" in values:
		channels = values["notification_channels"]
		if not isinstance(channels, list) or not all(isinstance(channel, str) and channel.strip() for channel in channels):
			raise ValueError("notification_channels must be an array of strings.")
		values["notification_channels"] = [channel.strip() for channel in channels]
	if "cooldown_minutes" in values:
		if not isinstance(values["cooldown_minutes"], int) or isinstance(values["cooldown_minutes"], bool) or values["cooldown_minutes"] < 0:
			raise ValueError("cooldown_minutes must be a non-negative integer.")
	return values


def create_rule(payload):
	now = datetime.now(timezone.utc)
	document = {
		"name": payload["name"],
		"query": payload.get("query", ""),
		"level": payload.get("level"),
		"service": payload.get("service"),
		"threshold": payload["threshold"],
		"window_minutes": payload["window_minutes"],
		"enabled": payload.get("enabled", True),
		"notification_channels": payload.get("notification_channels", []),
		"cooldown_minutes": payload.get("cooldown_minutes", 30),
		"created_at": now,
		"updated_at": now,
		"last_triggered_at": None,
	}
	result = get_mongo_db().alert_rules.insert_one(document)
	document["_id"] = result.inserted_id
	return document


def list_rules():
	collection = get_mongo_db().alert_rules
	items = list(collection.find().sort("created_at", -1))
	return {"items": [serialize_rule(document) for document in items], "total": len(items)}


def get_rule(rule_id):
	try:
		object_id = ObjectId(rule_id)
	except (TypeError, ValueError, InvalidId):
		return None
	return get_mongo_db().alert_rules.find_one({"_id": object_id})


def update_rule(rule_id, payload):
	document = get_rule(rule_id)
	if document is None:
		return None
	payload["updated_at"] = datetime.now(timezone.utc)
	get_mongo_db().alert_rules.update_one({"_id": document["_id"]}, {"$set": payload})
	document.update(payload)
	return document


def delete_rule(rule_id):
	document = get_rule(rule_id)
	if document is None:
		return False
	get_mongo_db().alert_rules.delete_one({"_id": document["_id"]})
	return True


def serialize_alert(document):
	notifications = document.get("notifications", [])
	return {
		"id": str(document["_id"]),
		"rule_id": str(document.get("rule_id", "")),
		"rule_name": document.get("rule_name", ""),
		"count": document.get("count", 0),
		"threshold": document.get("threshold", 0),
		"window_minutes": document.get("window_minutes", 0),
		"notifications": notifications,
		"fired_at": _datetime_iso(document.get("fired_at")),
	}


def list_alert_history(limit=50):
	collection = get_mongo_db().alerts
	items = list(collection.find().sort("fired_at", -1).limit(limit))
	return {"items": [serialize_alert(document) for document in items], "total": collection.count_documents({})}
