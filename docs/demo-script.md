# Demo script (about 8 minutes)

Prepare: `docker compose up --build -d`, wait about a minute, open http://localhost:3000 and http://localhost:3001 (Grafana) in two tabs. Run `python scripts/smoke_test.py` first; if it passes, everything below will work. Keep auto-healing **off** until step 6.

| # | Do | Say / point out |
|---|---|---|
| 1 | **Overview** | Real stored data, not mock: health score, risk distribution, four charts, activity feed. The header badge says **Live**: updates arrive over a WebSocket (open DevTools, Network, WS, to show the `tick` messages every 10 s). |
| 2 | **Infrastructure**, then **Metrics** | Two demo services. Pick a service, switch 15 min / 1 h / 24 h; long ranges are averaged down to 300 points. |
| 3 | **Grafana** (sidebar link) | Same Prometheus gauges for engineers: provisioned automatically from files. CloudHawk adds what Grafana does not: prediction, incidents and recovery. |
| 4 | **AI Predictions** | Two models: anomaly vs failure risk. Open model status: trained on **synthetic** data, metrics describe that data only. A risk score is not proof of failure. |
| 5 | Service page, **Simulate failure** | Watch status, risk score and an incident appear within about 30-60 s, without refreshing, plus the pop-up notification. Mention the 3-sample observation window (no flapping). |
| 6 | **Self-Healing** | Show the safety design: auto-healing off by default, safe mode on, cooldown, attempt limit, kill switch with confirmation. Then enable it, trigger a manual restart (needs confirmation) and show the action and its audit entry in the activity feed. |
| 7 | **Kill switch** | Engage it: every action, manual and automatic, is blocked. |
| 8 | **Settings** | Change a risk cut-off, show that an invalid value is rejected, then save a valid one. |
| 9 | Close | `docs/security.md` (Docker socket isolated in a tiny agent), `docs/architecture.md` (REST is truth, WebSocket is a hint), tests and CI. Reset with the simulation reset button. |

## Questions to expect

- **"Is the AI real?"** Yes, two scikit-learn models, but trained on synthetic data because no production data exists. The policy layer adds hard rules so the model can never hide an observed failure.
- **"Why not give the API the Docker socket?"** It would make any API bug root-equivalent on the host. The agent has one capability, two allowlists and a token.
- **"What if the WebSocket drops?"** The badge changes to Reconnecting, pages poll again, the browser reconnects with backoff and refetches everything.
- **"Could it run on AWS?"** Yes on EC2 with Compose (`docs/aws-deployment.md`); it has no login yet, so it must be kept private or behind HTTPS and a password.
