"""Application routes."""

from flask import Blueprint, jsonify, render_template

from app.clients import check_all

main = Blueprint("main", __name__)


@main.get("/")
def index():
    """
    Return the LogLens home page.
    ---
    tags:
      - pages
    produces:
      - text/html
    responses:
      200:
        description: LogLens home page.
    """
    return render_template("dashboard.html", page_title="Dashboard", breadcrumb="Overview")


@main.get("/health")
def health():
    """
    Report application dependency health.
    ---
    tags:
      - health
    produces:
      - application/json
    responses:
      200:
        description: Dependency statuses and aggregate health.
        schema:
          type: object
          properties:
            status:
              type: string
              enum: [healthy, degraded, down]
            dependencies:
              type: object
    """
    dependencies = check_all()
    statuses = [result["status"] for result in dependencies.values()]
    if all(status == "up" for status in statuses):
        status = "healthy"
    elif all(status == "down" for status in statuses):
        status = "down"
    else:
        status = "degraded"
    return jsonify(status=status, dependencies=dependencies)
