# Testing CloudHawk (Milestone 9)

Four layers, from fastest to slowest.

| Layer | Where | Run it | What it proves |
|---|---|---|---|
| Backend unit + API tests | `backend/tests` (pytest, SQLite, fake probes/executor) | `cd backend && python -m pytest -q` | rules, ML policy, incidents, self-healing safety rules, API contracts, WebSocket events |
| Service tests | `demo-workload/tests`, `recovery-agent/tests` | `python -m pytest -q` in each folder | bounded fault injection; the recovery agent's allowlist and token check |
| Frontend logic tests | `frontend/src/**/*.test.ts` (Node's built-in test runner + `tsx`; needs Node 22 or newer) | `cd frontend && npm install && npm test` | the live-update client (connect, event to refetch mapping, backoff, reconnect catch-up, silence timeout, polling fallback) and status helpers |
| End-to-end smoke test | `scripts/smoke_test.py` (standard library only) | `docker compose up --build -d` then `python scripts/smoke_test.py --simulate` | the real stack: health, collector, AI predictions, WebSocket hello and tick, failure to incident to reset |

## What the backend tests deliberately do NOT touch

Tests never talk to Docker, Prometheus or a real demo container. `app.deps` holds the swap points (`fetch_metrics`, `probe`, `admin_call`, `executor`); tests replace them with fakes, so a failing test points at CloudHawk code, not at the network. The smoke test is what exercises the real wiring.

## Coverage

`python -m pytest -q --cov=app --cov-report=term-missing` (needs `pip install pytest-cov`). CI prints this table on every push. No minimum is enforced; read the "Missing" column and add tests where the safety-relevant code (`healing/`, `services/incidents.py`) has gaps.

## Smoke test options

```
python scripts/smoke_test.py                 # read-only, about a minute
python scripts/smoke_test.py --simulate      # also injects a demo failure on demo-workload, waits for the incident, then resets
python scripts/smoke_test.py --base http://localhost:8000   # talk to the backend directly (default is the frontend on :3000)
```

`--simulate` only touches the allowlisted demo containers. If auto-healing is enabled the engine may restart `demo-workload` during the drill; that is the system working, not a test failure.

## Continuous integration

`.github/workflows/ci.yml` runs every layer above on each push and pull request, validates `docker-compose.yml`, and on `main` (or by hand) builds the whole stack on the runner and runs the smoke test with `--simulate`.

## Known limits

- The AI models are trained on synthetic data; tests check the policy and plumbing, not real-world accuracy (see `ml/README.md`).
- Frontend tests cover logic, not rendered pages. There are no browser (Playwright/Cypress) tests; the smoke test and a manual walk through the README tour cover the UI.
- `frontend/package-lock.json` must be regenerated (`npm install`) after pulling this milestone because `tsx` was added; commit the new lock file.
