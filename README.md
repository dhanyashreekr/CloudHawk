# CloudHawk

**AI-Powered Cloud Failure Prediction and Self-Healing Infrastructure**

A college Cloud Computing project: monitor cloud-like infrastructure, detect anomalies, estimate failure risk, and run safe, allowlisted recovery actions on demo services.

> **Status: Milestone 1 of 10 (project skeleton).** The dashboard currently shows **generated demo data**, clearly labelled in the UI. Real monitoring, ML and self-healing arrive in later milestones.

## What works now

- FastAPI backend with `GET /api/v1/health` (liveness) and `GET /api/v1/health/ready` (checks the database)
- `GET /api/v1/overview/demo`: generated demo data for the dashboard skeleton
- PostgreSQL 16 with a persistent volume
- React + TypeScript + Vite + Tailwind dashboard: sidebar, summary cards, system health panel, charts, live API connection status
- Docker Compose running postgres, backend and frontend (nginx)

## Quick start (Docker)

```bash
cp .env.example .env        # then edit .env and set POSTGRES_PASSWORD
docker compose up --build
```

Open:

| What | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Liveness | http://localhost:8000/api/v1/health |
| Readiness | http://localhost:8000/api/v1/health/ready |

Stop with `docker compose down`. Your database is kept. Don't add `-v` unless you want to erase it.

## Run without Docker (development)

Backend (uses a local SQLite file unless `DATABASE_URL` is set):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (proxies `/api` to localhost:8000):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

## Tests

```bash
cd backend && python -m pytest -q
cd frontend && npm run build      # type-checks and builds
```

## Project structure

```
backend/app/    api/routes, core, database, models, schemas, services, monitoring, ml, healing, websocket
frontend/src/   components, pages, layouts, hooks, services, types, utils, charts
ml/             datasets, training, saved_models, notebooks      (Milestone 4)
monitoring/     prometheus, grafana                              (Milestone 3, 8)
scripts/ docs/  helper scripts and documentation
```

## Roadmap

1. Skeleton (done)
2. Database models, Alembic, service registry, metric storage
3. Demo workload, Prometheus
4. Isolation Forest + failure-risk model
5. Self-healing engine, incidents, isolated recovery agent
6. Full dashboard pages
7. WebSockets
8. Grafana
9. Tests
10. Docs and AWS EC2 readiness

## Security notes

No secrets are committed; `.env` is git-ignored. The API has no recovery or Docker endpoints yet. When self-healing is added it will be disabled by default and limited to an allowlist of demo containers.

## Team contributions

_To be filled in by the team._
