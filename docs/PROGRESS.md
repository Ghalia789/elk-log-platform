# LogLens project progress

Last reviewed: 2026-12-30

## Completed

- Repository scaffold created for the Flask app, Logstash, Elasticsearch,
  Kibana, scripts, documentation, and tests.
- Docker Compose defines Elasticsearch, Kibana, Logstash, Redis, MongoDB
  options, the Flask webapp, and the alert worker on the `elk-net` bridge
  network. MongoDB Atlas is the default; MongoDB 7 remains available through
  the optional `local-mongo` profile.
- Persistent named volumes are configured for Elasticsearch, Logstash data,
  local MongoDB, Redis, and shared uploads.
- `.env.example` documents the Atlas configuration by default and the optional
  local profile. `.env` is ignored by Git.
- Flask application factory implemented with dashboard, health, upload, search,
  versioned API, and alert blueprints.
- Lazy Elasticsearch, MongoDB, and Redis clients implement dependency checks
  and startup retries. MongoDB startup creates indexes for files, searches,
  alert rules, and alerts.
- Upload preview and upload endpoints implement pure CSV, JSON, and TXT
  validation plus atomic writes into the shared uploads volume.
- MongoDB stores uploaded-file metadata, search history, alert rules, and alert
  history.
- Redis caches search and statistics responses and invalidates search caches
  after uploads.
- Elasticsearch search supports text, level, service, date-range, sorting,
  pagination, single-log lookup, CSV export, and file/statistics APIs.
- Search and alert REST endpoints have Swagger/OpenAPI docstrings. Swagger UI
  is available at `/apidocs/`.
- The Flask UI includes upload, search, search history, dashboard, and alert
  management pages.
- Alert rules support validation, CRUD, enable/disable state, thresholds,
  time windows, notification channels, and cooldowns.
- The alert worker evaluates enabled rules against Elasticsearch and supports
  email and webhook notifications.
- The Kibana data view and dashboard export exist in
  `kibana/exports/loglens-dashboard.ndjson`. `scripts/build_dashboard.py`
  rebuilds and imports the dashboard.
- Focused tests cover validation, search query construction, route behavior,
  alert rules, notifications, dashboard URLs, and CSV export.
- Mock-backed advanced-module tests cover upload and search validation,
  dependency checks, MongoDB/Redis operations, alert CRUD routes, versioned APIs,
  and alert-worker query/notification logic. The suite has 46 passing tests and
  79% statement coverage.
- Shared pytest fixtures isolate Flask apps, upload directories, environment
  variables, valid CSV content, and lazy backend clients, with cleanup after
  each test.
- GitHub Actions CI is configured for Ruff linting, Python compilation,
  coverage tests, Docker image builds, and GHCR publication.
- The Flask image uses Python 3.11, installs dependencies before application
  code, runs Gunicorn on port 8000, and uses a non-root user.
- Faker-based SaaS log generator implemented at
  `scripts/generate_logs.py`. It emits CSV or newline-delimited JSON and
  supports weighted levels, services, HTTP statuses, and recent timestamps.
- README contains setup, environment, service, troubleshooting, API, and sample
  log-generation instructions.
- Logstash CSV and NDJSON pipelines read the shared upload volume, parse fields,
  derive upload IDs, and write valid or tagged-failure events to Elasticsearch.
- `elasticsearch/index-template.json` defines mappings and one-shard/zero-replica
  settings for `logs-saas-*`.

## Current limitations

- Failed-event routing under `logs-failed-*` still requires confirmed
  end-to-end evidence for invalid dates and parser failures.
- Runtime verification of the file permission fix, alert worker, notification
  delivery, Redis/MongoDB integrations, dashboard import, and end-to-end upload
  ingestion is not fully recorded.
- The local MongoDB profile can require a host or VM with AVX support.
- The project does not yet provide automated live-stack tests that start all
  services and verify the complete ingestion and alert workflow.

## Next implementation steps

1. Complete live upload-to-Logstash-to-Elasticsearch verification for CSV and
   NDJSON fixtures, including `logs-saas-*` and `logs-failed-*`.
2. Run and document the alert-worker integration, including cooldown and
   notification behavior.
3. Import the Kibana dashboard and verify the embedded dashboard in Flask.
4. Add live-stack checks for Redis caching and MongoDB metadata persistence.
