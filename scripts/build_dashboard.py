#!/usr/bin/env python3
"""Rebuild the LogLens Kibana dashboard, save the export and import it."""
import json
import subprocess

PATH = "kibana/exports/loglens-dashboard.ndjson"
KIBANA = "http://localhost:5601"
VIEW = "loglens-logs-data-view"

with open(PATH) as f:
    objects = [json.loads(line) for line in f if line.strip()]
data_view = next(o for o in objects if o.get("type") == "index-pattern")


def col(op, label, field, dtype="number", bucket=False, params=None):
    c = {"label": label, "dataType": dtype, "operationType": op, "sourceField": field,
         "isBucketed": bucket, "scale": "ratio", "params": params or {}}
    if bucket:
        c["scale"] = "interval" if dtype == "date" else "ordinal"
    return c


def count(label="Logs"):
    return col("count", label, "___records___")


def avg():
    return col("average", "Average response time (ms)", "response_time_ms")


def over_time():
    return col("date_histogram", "Time", "@timestamp", "date", True, {"interval": "auto"})


def top(field, size):
    return col("terms", field.capitalize(), field, "string", True,
               {"size": size, "orderBy": {"type": "column", "columnId": "y"},
                "orderDirection": "desc", "otherBucket": False, "missingBucket": False})


def lens(oid, title, kind, columns, visual, query=""):
    layer = {"columns": columns, "columnOrder": list(columns), "incompleteColumns": {}}
    return {
        "type": "lens", "id": oid, "typeMigrationVersion": "8.9.0", "coreMigrationVersion": "8.8.0",
        "attributes": {
            "title": title, "description": "", "visualizationType": kind,
            "state": {"datasourceStates": {"indexpattern": {"layers": {"l": layer}}},
                      "filters": [], "query": {"language": "kuery", "query": query},
                      "visualization": visual}},
        "references": [
            {"id": VIEW, "type": "index-pattern", "name": "indexpattern-datasource-current-indexpattern"},
            {"id": VIEW, "type": "index-pattern", "name": "indexpattern-datasource-layer-l"}],
    }


def xy(oid, title, series, x, y, query=""):
    visual = {"preferredSeriesType": series, "legend": {"isVisible": False, "position": "right"},
              "valueLabels": "hide",
              "layers": [{"layerId": "l", "layerType": "data", "seriesType": series,
                          "xAccessor": "x", "accessors": ["y"]}]}
    return lens(oid, title, "lnsXY", {"x": x, "y": y}, visual, query)


def metric(oid, title, query=""):
    visual = {"layerId": "l", "layerType": "data", "metricAccessor": "y"}
    return lens(oid, title, "lnsMetric", {"y": count(title)}, visual, query)


def donut(oid, title, field):
    visual = {"shape": "donut", "layers": [{
        "layerId": "l", "layerType": "data", "primaryGroups": ["x"], "metrics": ["y"],
        "numberDisplay": "percent", "categoryDisplay": "default", "legendDisplay": "show"}]}
    return lens(oid, title, "lnsPie", {"x": top(field, 6), "y": count()}, visual)


ERRORS = "status_code >= 500"
# (visualization, x, y, width, height) on Kibana's 48-column grid
panels = [
    (metric("loglens-metric-total", "Total logs"), 0, 0, 24, 6),
    (metric("loglens-metric-errors", "Server errors", ERRORS), 24, 0, 24, 6),
    (xy("loglens-response-time-by-endpoint", "Average response time", "line",
        over_time(), avg()), 0, 6, 24, 10),
    (xy("loglens-server-error-count", "Server errors (5xx) over time", "area",
        over_time(), count(), ERRORS), 24, 6, 24, 10),
    (xy("loglens-slowest-endpoints", "Slowest endpoints", "bar_horizontal",
        top("endpoint", 5), avg()), 0, 16, 16, 11),
    (donut("loglens-logs-by-level", "Logs by level", "level"), 16, 16, 16, 11),
    (xy("loglens-total-logs", "Logs by service", "bar_horizontal",
        top("service", 10), count()), 32, 16, 16, 11),
]

layout, refs = [], []
for i, (vis, x, y, w, h) in enumerate(panels, 1):
    n = str(i)
    layout.append({"type": "lens", "panelIndex": n, "panelRefName": "panel_" + n,
                   "gridData": {"x": x, "y": y, "w": w, "h": h, "i": n},
                   "embeddableConfig": {"enhancements": {}}})
    refs.append({"id": vis["id"], "type": "lens", "name": f"{n}:panel_{n}"})

dashboard = {
    "type": "dashboard", "id": "loglens-saas-monitoring-dashboard",
    "typeMigrationVersion": "10.2.0", "coreMigrationVersion": "8.8.0", "references": refs,
    "attributes": {
        "title": "LogLens - SaaS monitoring", "version": 1,
        "description": "Live SaaS application log monitoring from Elasticsearch.",
        "panelsJSON": json.dumps(layout),
        "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
        "timeRestore": True, "timeFrom": "now-90d", "timeTo": "now",
        "refreshInterval": {"pause": False, "value": 30000},
        "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(
            {"query": {"language": "kuery", "query": ""}, "filter": []})}},
}

with open(PATH, "w") as f:
    for obj in [data_view] + [p[0] for p in panels] + [dashboard]:
        f.write(json.dumps(obj) + "\n")

subprocess.run(["curl", "-s", "-X", "POST", f"{KIBANA}/api/saved_objects/_import?overwrite=true",
                "-H", "kbn-xsrf: true", "--form", f"file=@{PATH}"], check=True)
print()
