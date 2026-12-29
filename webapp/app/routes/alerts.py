"""REST endpoints for alert rules."""

from flask import Blueprint, jsonify, render_template, request

from app.models.alerts import (
	create_rule,
	delete_rule,
	get_rule,
	list_rules,
	serialize_rule,
	list_alert_history,
	update_rule,
	validate_rule,
)

alerts = Blueprint("alerts", __name__, url_prefix="/alerts")


@alerts.get("/ui")
def alerts_ui():
	return render_template("alerts.html", page_title="Alerts", breadcrumb="Monitoring", active_page="alerts")


def _error(message, status):
	return jsonify(error=message), status


@alerts.get("/history")
def alerts_history():
	try:
		return jsonify(list_alert_history()), 200
	except Exception:
		return _error("Could not retrieve alert history.", 503)


@alerts.get("/rules")
def rules_list():
	"""
	List alert rules.
	---
	tags:
	  - alerts
	produces:
	  - application/json
	responses:
	  200:
	    description: Alert rules.
	"""
	try:
		return jsonify(list_rules()), 200
	except Exception:
		return _error("Could not retrieve alert rules.", 503)


@alerts.post("/rules")
def rules_create():
	"""
	Create an alert rule.
	---
	tags:
	  - alerts
	consumes:
	  - application/json
	produces:
	  - application/json
	responses:
	  201:
	    description: Alert rule created.
	  400:
	    description: Invalid alert rule.
	  503:
	    description: Alert rules service unavailable.
	"""
	payload = request.get_json(silent=True)
	try:
		payload = validate_rule(payload)
		document = create_rule(payload)
		return jsonify(serialize_rule(document)), 201
	except ValueError as error:
		return _error(str(error), 400)
	except Exception:
		return _error("Could not create alert rule.", 503)


@alerts.get("/rules/<rule_id>")
def rule_get(rule_id):
	"""
	Retrieve an alert rule.
	---
	tags:
	  - alerts
	parameters:
	  - name: rule_id
	    in: path
	    type: string
	    required: true
	produces:
	  - application/json
	responses:
	  200:
	    description: Alert rule.
	  404:
	    description: Alert rule not found.
	"""
	document = get_rule(rule_id)
	if document is None:
		return _error("Alert rule not found.", 404)
	return jsonify(serialize_rule(document)), 200


@alerts.put("/rules/<rule_id>")
def rule_update(rule_id):
	"""
	Update an alert rule.
	---
	tags:
	  - alerts
	parameters:
	  - name: rule_id
	    in: path
	    type: string
	    required: true
	consumes:
	  - application/json
	produces:
	  - application/json
	responses:
	  200:
	    description: Alert rule updated.
	  400:
	    description: Invalid alert rule.
	  404:
	    description: Alert rule not found.
	"""
	payload = request.get_json(silent=True)
	try:
		payload = validate_rule(payload, partial=True)
		document = update_rule(rule_id, payload)
		if document is None:
			return _error("Alert rule not found.", 404)
		return jsonify(serialize_rule(document)), 200
	except ValueError as error:
		return _error(str(error), 400)
	except Exception:
		return _error("Could not update alert rule.", 503)


@alerts.delete("/rules/<rule_id>")
def rule_delete(rule_id):
	"""
	Delete an alert rule.
	---
	tags:
	  - alerts
	parameters:
	  - name: rule_id
	    in: path
	    type: string
	    required: true
	produces:
	  - application/json
	responses:
	  200:
	    description: Alert rule deleted.
	  404:
	    description: Alert rule not found.
	"""
	try:
		if not delete_rule(rule_id):
			return _error("Alert rule not found.", 404)
		return jsonify(deleted=True), 200
	except Exception:
		return _error("Could not delete alert rule.", 503)
