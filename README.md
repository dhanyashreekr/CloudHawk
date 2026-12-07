# CloudHawk

**AI-Powered Cloud Failure Prediction and Self-Healing Infrastructure**

A college Cloud Computing project: monitor cloud-like infrastructure, detect anomalies, estimate failure risk, and run safe, allowlisted recovery actions on demo services.

> **Status: all 10 milestones complete (v1.0).** Real-time dashboard (WebSocket with polling fallback), AI failure-risk engine, incident detection, guarded self-healing, Grafana, tests and CI, and documentation including an AWS deployment guide. The test suite and Compose stack have been exercised in the development environment only partly (see `docs/testing.md`); run the quick checks below on your machine.

## What works now

- **Demo workloads** (`demo-workload`, `demo-api`): small services that behave like a steady application and expose Prometheus metrics (CPU, memory, network, disk, response time, error rate). Resource-limited (0.5 CPU, 256 MB).
- **Prometheus** scrapes them every 5 s.
- **Collector** (in the backend) reads Prometheus every `COLLECTION_INTERVAL_SECONDS` (default 10), probes each service's `/health`, stores a row in PostgreSQL and sets the service status with simple threshold rules. If Prometheus has no data it falls back to scraping the workload directly. A service that is down is marked `critical`; the loop never stops.
- **Simulation controls** on each service page: CPU load, memory pressure, latency, a gradual degradation ramp, a temporary failure, and restore. Faults are capped, expire by themselves, and run only inside the demo container.
- Infrastructure page with live status, charts, time-range filter and a collector status strip.
- **AI engine (Milestone 4):** an Isolation Forest anomaly detector and a separate Random Forest failure-risk model, trained on **synthetic** data at image build time. Every collection tick stores a prediction (risk 0-100, level, anomaly flag, explanation, contributing metrics, model version).
- **AI Predictions page**, a risk column on Infrastructure, and an "Analyze now" button. See `ml/README.md` for the method, the labelling logic, the evaluation and the limitations.
- **Incidents (Milestone 5):** opened automatically when a condition persists for 3 samples (service unavailable, sustained high risk, high latency, sustained anomaly), without duplicates, and resolved **only after recovery is verified**. Incidents page with search and filters.
- **Self-healing (Milestone 5):** four allowlisted actions (`reduce_load`, `restore_normal`, `restart_process`, `restart_container`). **Auto-healing is off by default**, safe mode is on, there is a cooldown, an attempt limit, health verification after every action, an audit trail and a kill switch. Container restarts go through an isolated recovery agent. See `docs/security.md`.
- **Dashboard (Milestone 6):** Overview (health score, risk overview and distribution, trend charts, service table, live activity feed, recent incidents), Metrics (service picker, 15 min to 24 h ranges, live toggle, history table), Settings (validated forms for risk and anomaly thresholds, healing policy, collection interval, notifications; saved in the database), service uptime, pop-up notifications for new incidents and recovery actions, loading/empty/error states, confirmation dialogs, and a responsive layout.
- **Live updates (Milestone 7):** the backend pushes `tick` (per-service metrics, status and risk), `incident_created`, `incident_resolved`, `healing_action`, `healing_status` and `settings_updated` events to every open dashboard. The header shows a **Live / Reconnecting / Polling** badge. The browser reconnects with exponential backoff and refetches everything after a reconnect. The socket checks the `Origin` header against `CORS_ORIGINS`, caps connections at 50 and drops slow clients.
- **Grafana (Milestone 8):** a Grafana container is provisioned automatically (data source and dashboard are files in `monitoring/grafana/`, no clicking needed). The **CloudHawk: service health** dashboard shows, per service or for all: availability, CPU, memory, response time, error rate, uptime, network, disk and the injected simulation levels, refreshing every 10 s. It shows the raw Prometheus gauges; AI risk scores, incidents and recovery actions stay in the CloudHawk dashboard. Log in with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` from `.env`; sign-up and anonymous access are off and the port is bound to 127.0.0.1.
- Everything from Milestones 1 and 2 (health endpoints, database, migrations, service registry).

## Quick start (Docker)

```bash
cp .env.example .env     # Windows PowerShell: copy .env.example .env
# edit .env: set POSTGRES_PASSWORD, WORKLOAD_ADMIN_TOKEN, RECOVERY_AGENT_TOKEN and GRAFANA_ADMIN_PASSWORD to your own values
docker compose up --build
```

| What | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| Infrastructure (real data) | http://localhost:3000/infrastructure |
| API docs | http://localhost:8000/docs |
| Collector status | http://localhost:8000/api/v1/monitoring/status |
| Incidents | http://localhost:3000/incidents |
| Self-Healing | http://localhost:3000/self-healing |
| AI Predictions | http://localhost:3000/predictions |
| Prediction API | http://localhost:8000/api/v1/predictions/latest |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3001 |

All ports are bound to `127.0.0.1`, so they are reachable only from your own computer. Stop with `docker compose down` (never add `-v` unless you want to erase the database).

## Tour the dashboard

1. **Overview** shows the numbers above. The health score is the average of (100 - risk) across services.
2. **Metrics**: pick a service and a range. Long ranges are averaged into at most 300 points.
3. **Settings**: change a threshold (for example the CRITICAL cut-off) and press **Save settings**. The new value applies to the next prediction. Out-of-range values are rejected with a message.
4. Pop-up notifications appear when a new incident opens (at or above the severity you choose in Settings) or a recovery action changes state.

## Try incidents and self-healing

1. Open **Self-Healing**. Status should read *manual approval* (auto-healing off, safe mode on).
2. Open a service page and press **Gradual degradation**, or **Simulate failure**. After about 30-60 seconds the **Incidents** page shows new incidents.
3. Nothing is repaired yet, because auto-healing is off. Go to **Self-Healing**, choose the service, pick **restart process** and press **Run action**, then confirm. The action appears in the history as SUCCESS ("health verified") and the incidents resolve after about a minute.
4. Now try automatic mode: press **Enable auto-healing** and confirm, then trigger **Simulate failure** again. With safe mode on, the restart is **REJECTED** ("needs manual approval") and the incident turns INVESTIGATING. Turn **Safe mode** off and confirm: CloudHawk restarts the service by itself.
5. Press **Kill switch** at any time to block all actions. **Reset demo** clears faults and closes incidents.

## Try the AI engine

1. Wait about a minute after start-up, then open http://localhost:3000/predictions. `demo-workload` should show a LOW risk score near 0.
2. On the service page press **Gradual degradation** (a 2-minute ramp).
3. Watch the Predictions page: the score climbs to HIGH and CRITICAL, "Anomaly detected" appears, and the contributing metrics show response time, CPU and memory far from normal.
4. Press **Restore normal**. The score falls back to LOW within a minute or two.
5. Press **CPU load +50%** on its own: you may see "Anomaly detected" while the risk stays low. That is the difference between an anomaly and a failure.

## Try the simulation

1. Open http://localhost:3000/infrastructure and click `demo-workload`.
2. Press **CPU load +50%** and confirm. Within about 10-20 s the CPU chart rises and the status turns `warning`.
3. Press **Simulate failure**. The status turns `critical`.
4. Press **Restore normal**. The status returns to `healthy`.

## Tests

See `docs/testing.md` for the full picture. Quick version:

```bash
python scripts/smoke_test.py --simulate  # with the stack running: health, collector, AI, WebSocket, failure drill
```

Per-component:

```bash
cd backend && pip install -r requirements.txt && python -m pytest -q
cd ../demo-workload && pip install -r requirements.txt && python -m pytest -q
cd ../recovery-agent && pip install -r requirements.txt && python -m pytest -q
cd ../frontend && npm install && npm test && npm run build
python scripts/train_model.py --fast     # optional: retrain models locally
```

## How collection works

```
demo containers --/metrics--> Prometheus --HTTP query--> backend collector --> PostgreSQL --> API --> dashboard
        ^                                                    |  (fallback: direct scrape)
        +---------------- /health probe ---------------------+
```

The `status` column uses simple thresholds (warning at 75 % CPU or memory, 500 ms response time, 3 % errors; critical at 90 %, 1000 ms, 10 %). These are plain rules. The AI scores are separate and appear in the risk column and on the Predictions page.

## Project structure

```
backend/app/    api/routes, core (config, target allowlist), database, models, schemas, services, monitoring (collector, probes), ml (synthetic data, training, inference, policy)
demo-workload/  the monitored demo service with bounded fault injection
recovery-agent/ the only container with Docker access; one action, two allowlisted targets
monitoring/     prometheus/prometheus.yml, grafana/ (provisioning + dashboard)
docs/           architecture, api, security, testing, aws-deployment, demo-script
deploy/         ec2-setup.sh, Caddyfile (used by docker-compose.aws.yml)
scripts/        train_model.py, smoke_test.py
.github/        CI workflow
ml/             methodology and where saved models go (scripts/train_model.py)
frontend/src/  components, pages, layouts, hooks, services, types, utils, charts
```

## Security notes

- Only services in the allowlist (`MONITORED_TARGETS`, default the two demo containers) can be monitored or simulated. The frontend sends a service id, never a URL, container name or command.
- The workload admin API needs `WORKLOAD_ADMIN_TOKEN` and is not published to your host.
- Simulation commands are rate-limited (30 per minute) and audit-logged.
- The Docker socket is mounted **only** in the recovery agent, which has no published port, a read-only filesystem and an allowlist. The API container never gets it. `docs/security.md` explains the trade-offs and limits.
- Recovery needs an explicit confirmation, respects a cooldown and attempt limit, and every attempt is audit-logged.
- The dashboard and API have no login; ports are bound to `127.0.0.1` only. Do not expose them publicly as they are: see `docs/aws-deployment.md` for the private and the HTTPS-plus-password options.

## Roadmap

1. Skeleton (done) 2. Database and registry (done) 3. Demo workload, Prometheus, collector (done) 4. Anomaly detection and failure-risk models (done) 5. Incidents and self-healing (done) 6. Full dashboard pages (done) 7. WebSockets (done) 8. Grafana (done) 9. Tests (done) 10. Docs and AWS readiness (done)

## Documentation

| Doc | What it covers |
|---|---|
| `docs/architecture.md` | components, collection cycle, AI, WebSocket events, data model, design decisions |
| `docs/api.md` | every endpoint, error conventions, WebSocket |
| `docs/security.md` | self-healing safety design and the limits of the demo |
| `docs/testing.md` | the four test layers, coverage, smoke test, CI |
| `docs/aws-deployment.md` | readiness check, EC2 + Compose guide (private or HTTPS), hardening, upgrades |
| `docs/demo-script.md` | an 8-minute demonstration and likely viva questions |
| `ml/README.md` | ML methodology and honest limitations |

## Known limitations and future work

- Models are trained on synthetic data; retrain on real metrics before trusting scores on real workloads.
- No user accounts or login (see security notes).
- Self-healing needs a Docker daemon (EC2 or local); ECS/EKS would need an orchestrator-API recovery path.
- Only the two demo services are monitored by default; more targets can be added through `MONITORED_TARGETS` and the Prometheus config.
- No browser-level (Playwright) tests.


## Author

| Name | USN | Role & Contributions |
| :--- | :--- | :--- |
| **Dhanyashree K R** | `1BG24CS047` | End-to-end architecture, FastAPI backend, ML anomaly & failure-risk prediction engine, self-healing recovery agent, React TypeScript dashboard, Prometheus/Grafana monitoring, Docker Compose orchestration, and documentation. |
