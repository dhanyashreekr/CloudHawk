# CloudHawk architecture

CloudHawk watches containerised services, scores how likely each one is to fail soon, opens incidents, and (only when allowed) heals them. This page explains how the pieces fit and why.

## Components

```mermaid
flowchart LR
  subgraph Browser
    UI[React dashboard]
  end
  subgraph Compose network
    NG[nginx :80]
    API[FastAPI backend]
    DB[(PostgreSQL)]
    PR[Prometheus]
    GF[Grafana]
    RA[Recovery agent]
    W1[demo-workload]
    W2[demo-api]
  end
  DK[(Docker daemon)]

  UI -- REST + WebSocket --> NG --> API
  API <--> DB
  API -- scrape query / health probe --> PR
  PR -- scrape /metrics --> W1 & W2
  API -- probe /health --> W1 & W2
  API -- admin calls --> W1 & W2
  API -- token + allowlist --> RA -- restart --> DK
  GF -- PromQL --> PR
```

| Component | Role |
|---|---|
| **React dashboard** (`frontend/`) | Eight pages. Loads data from REST, refreshes instantly from WebSocket events, falls back to polling. |
| **nginx** | Serves the built dashboard and proxies `/api/` and the `/api/v1/ws` upgrade to the backend. |
| **Backend** (`backend/`) | REST API, the collector loop, ML models, incident rules, self-healing engine, WebSocket hub. |
| **PostgreSQL** | Services, metrics, predictions, incidents, recovery actions, settings. |
| **Prometheus** | Scrapes the demo services every 5 s. The collector reads it first and scrapes the service directly if Prometheus is unreachable. |
| **Grafana** | Raw-gauge dashboards over Prometheus (provisioned from files). |
| **Recovery agent** (`recovery-agent/`) | The only container with the Docker socket; can restart allowlisted, labelled containers and nothing else. |
| **Demo workload / demo API** | Two small services with safe, bounded fault injection so everything can be shown end to end. |

## One collection cycle (every `collection_interval_seconds`, default 10 s in Compose)

```mermaid
sequenceDiagram
  participant C as Collector (pipeline.tick)
  participant P as Prometheus / service
  participant DB as Database
  participant M as ML models
  participant I as Incident rules
  participant H as Healing engine
  participant WS as WebSocket hub
  C->>P: fetch metrics + probe /health
  C->>DB: store metric, update service status
  C->>M: score last window (anomaly + failure risk)
  M->>DB: store prediction
  C->>I: evaluate rules (3 consecutive samples)
  I->>DB: open / resolve incident
  I-->>WS: incident_created / incident_resolved
  C->>H: plan automatic actions (only if enabled and safe)
  H-->>WS: healing_action
  C-->>WS: tick (all services' latest numbers)
```

Anything slow (database, probes, models) runs in worker threads, so the API stays responsive. A failure inside one step (for example a model error) is logged and never stops collection.

## The AI part

Two models, deliberately separate (details and honest limits in `ml/README.md`):

1. **Anomaly detector** (Isolation Forest): "does this sample look unusual?"
2. **Failure-risk classifier**: "do the recent trends resemble the minutes before a failure?"

`ml/policy.py` combines them into a 0-100 risk score and a level (LOW / MODERATE / HIGH / CRITICAL). Hard evidence overrides the model: a failed health check floors the score at 60, a metric past its critical threshold at 70, three consecutive health failures at 90. The models are trained on **synthetic** data, so their metrics describe that data only.

## Incidents and self-healing

- An incident opens only after a condition persists for 3 samples (no flapping) and closes after recovery is confirmed.
- Self-healing is **off** by default; safe mode is **on** (automatic mode may only run non-disruptive actions). Cooldown, attempt limits, one action at a time per service, a kill switch, health verification after every action, and a full audit trail are described in `security.md`.

## Live updates (Milestone 7)

The WebSocket carries events, not data. On an event the browser invalidates the matching queries and refetches over REST, so the REST API remains the single source of truth.

| Event | Sent when | Payload (main fields) |
|---|---|---|
| `hello` | connection accepted | version, heartbeat interval |
| `tick` | every collection cycle | `ticks`, `last_tick`, `services[]` with status, cpu, memory, response_ms, network, error_rate, risk_score, risk_level |
| `incident_created` / `incident_resolved` | incident rules fire | service, incident type, severity |
| `healing_action` | an action is planned, starts or finishes | action id, type, status, service |
| `healing_status` | auto-healing toggled or kill switch changed | the full healing status |
| `settings_updated` | settings saved | names of the changed settings |
| `ping` / `pong` | idle heartbeat (25 s) | none |

Client behaviour (`frontend/src/services/live.ts`): reconnect with exponential backoff (1 s to 30 s, jittered); refetch everything after a reconnect; treat 70 s of silence as a dead link; while live, poll only once a minute, while disconnected poll every 5-10 s; events arriving within 250 ms are coalesced into one refetch.

## Data model

| Table | Holds |
|---|---|
| `services` | name, type, container, status, last health check |
| `metrics` | CPU, memory, network in/out, disk, response time, error rate per service per sample |
| `predictions` | risk score and level, anomaly flag, explanation, contributing features, model version |
| `incidents` | type, severity, status, description, timestamps, resolution |
| `healing_actions` | action type, status, reason, mode (manual / automatic), result, timestamps |
| `system_settings` | thresholds, healing policy, collection interval, notification preferences |

## Design decisions worth explaining in a viva

- **REST is the truth, WebSocket is a hint.** A missed event can never leave the UI wrong: the next refetch fixes it, and a reconnect refetches everything.
- **The API never holds the Docker socket.** A separate minimal agent does, behind a token and two allowlists.
- **Hard rules beat the model.** An ML score can raise concern but cannot hide an observed failure.
- **Everything dangerous is opt-in, bounded and audited.**
- **Grafana and the dashboard do different jobs.** Grafana shows raw metrics for engineers; CloudHawk adds prediction, incidents and recovery.
