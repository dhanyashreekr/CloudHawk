# CloudHawk API reference

Base URL `http://localhost:8000` (or `http://localhost:3000` through the dashboard's nginx). Interactive docs with request and response schemas: **`/docs`** (Swagger UI) and `/openapi.json`. This table lists every route and is checked against the code when the docs are generated.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Liveness (process is up; no database). |
| GET | `/api/v1/health/ready` | Readiness (database reachable; 503 if not). |
| GET | `/api/v1/services` | All monitored services with latest metric and risk. |
| POST | `/api/v1/services` | Register a service. |
| GET | `/api/v1/services/{service_id}` | One service. |
| GET | `/api/v1/services/{service_id}/metrics` | Recent metrics of one service. |
| GET | `/api/v1/services/{service_id}/health` | Health summary of one service. |
| POST | `/api/v1/metrics/ingest` | Store one metric sample (used by tests and external agents). |
| GET | `/api/v1/metrics` | Metric rows, filterable. |
| GET | `/api/v1/metrics/latest` | Latest sample per service. |
| GET | `/api/v1/metrics/history` | Time-range history, averaged down to at most `max_points` (default 300). |
| GET | `/api/v1/monitoring/status` | Collector state: interval, last tick, Prometheus reachability, per-target source. |
| GET | `/api/v1/predictions` | Stored predictions, filterable. |
| GET | `/api/v1/predictions/latest` | Newest prediction per service. |
| GET | `/api/v1/predictions/model-status` | Model versions, training date, disclaimer. |
| GET | `/api/v1/predictions/evaluation` | Precision / recall / confusion matrix on the synthetic test set. |
| POST | `/api/v1/predictions/analyze` | Score one service now ("Analyze now"). |
| GET | `/api/v1/predictions/{service_id}` | Prediction history of one service. |
| GET | `/api/v1/incidents` | List with `status`, `severity`, `q` filters. |
| GET | `/api/v1/incidents/{incident_id}` | Incident plus its recovery actions. |
| POST | `/api/v1/incidents` | Open an incident by hand. |
| PATCH | `/api/v1/incidents/{incident_id}` | Update status or notes. |
| GET | `/api/v1/healing/status` | Mode (manual / automatic / kill switch), limits, allowlists, in-flight actions, 24 h counts. |
| GET | `/api/v1/healing/actions` | Recovery action history. |
| GET | `/api/v1/healing/actions/{action_id}` | One action. |
| POST | `/api/v1/healing/actions/trigger` | Run an allowlisted action (needs `confirm: true`; rate-limited). |
| POST | `/api/v1/healing/enable` | Turn auto-healing on (needs `confirm: true`). |
| POST | `/api/v1/healing/disable` | Turn auto-healing off. |
| POST | `/api/v1/healing/kill-switch` | Engage or release the kill switch. |
| GET | `/api/v1/overview/summary` | Everything the Overview page shows in one call. |
| GET | `/api/v1/overview/activity` | Merged feed of incidents and recovery actions. |
| GET | `/api/v1/settings` | All runtime settings. |
| PATCH | `/api/v1/settings` | Change settings (validated; 422 on bad values). |
| GET | `/api/v1/simulation/status` | Which demo targets are reachable and the fault limits. |
| POST | `/api/v1/simulation/cpu-load` | Inject CPU load (capped, expires). |
| POST | `/api/v1/simulation/memory` | Inject memory pressure. |
| POST | `/api/v1/simulation/latency` | Inject latency. |
| POST | `/api/v1/simulation/failure` | Make the service fail health checks for a while. |
| POST | `/api/v1/simulation/degrade` | Gradual degradation ramp. |
| POST | `/api/v1/simulation/recovery` | Clear faults on one service. |
| POST | `/api/v1/simulation/reset` | Clear faults everywhere and close open incidents. |
| WEBSOCKET | `/api/v1/ws` | Live events (see architecture.md for the event list). |

## Conventions

- Errors are `{"detail": "message"}` with a meaningful status: 400 missing confirmation, 403 not allowlisted, 404 unknown id, 409 action already running, 422 invalid value, 423 kill switch engaged, 429 cooldown / rate limit / attempt limit.
- Timestamps are ISO-8601 in UTC.
- **There is no authentication.** Write endpoints (`POST /services`, `/metrics/ingest`, `/incidents`, `/healing/*`, `/simulation/*`, `PATCH /settings`) are protected only by network placement. Put an authenticating reverse proxy in front before exposing the API beyond your machine (see `aws-deployment.md`).

## WebSocket

`GET /api/v1/ws` upgrades to a WebSocket. Server to client only; the client may send the text `ping` and gets a `pong`. Every message is JSON `{"seq", "ts", "type", "data"}`. The `Origin` header must be listed in `CORS_ORIGINS`. Event types and payloads are in `architecture.md`.
