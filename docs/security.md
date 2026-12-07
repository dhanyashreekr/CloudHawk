# CloudHawk security notes (self-healing)

## The problem
Restarting a container means talking to the Docker daemon. Whoever can do that can start a privileged
container and take over the host. So the web API must **never** hold the Docker socket.

## The design

```
dashboard --> backend API --(token)--> recovery agent --> Docker daemon
                  |                         ^ only component with /var/run/docker.sock
                  +--(token)--> demo workload /admin  (reduce_load, restore_normal, restart_process)
```

1. **Allowlists, in two places.** The backend only acts on services in `MONITORED_TARGETS` (default `demo-workload`, `demo-api`) and only with four named actions. The recovery agent independently accepts only `restart_container`, only for containers named in `ALLOWED_TARGETS`, and only if they carry the label `cloudhawk.managed=true`. A bug or compromise in one layer does not remove the other.
2. **No generic commands.** There is no API field for a command, image, URL or container name. The dashboard sends a service id and an action name; everything else comes from server-side config.
3. **Isolated agent.** It publishes no host port, joins only the internal Compose network, runs with a read-only filesystem, all Linux capabilities dropped and `no-new-privileges`. Every request needs a bearer token (constant-time comparison); with no token configured it refuses everything.
4. **Safe defaults.** Auto-healing is **off**. Safe mode is **on**, so automatic mode may only run non-disruptive actions; restarts need manual approval. Manual actions need an explicit confirmation.
5. **Guard rails.** Observation window (a condition must persist for 3 samples), per-service cooldown (60 s), at most 3 attempts per service per 30 minutes, one action at a time per service, a timeout on every action, health verification after every action, rate limiting on sensitive endpoints.
6. **Kill switch.** Blocks every action (manual and automatic), turns auto-healing off, and cancels any action that has not started yet.
7. **Audit trail.** Every attempt, including refusals, is stored in `healing_actions` and logged with the prefix `AUDIT`.

## What the socket still means
The agent holds the Docker socket, which is root-equivalent on the host **if the agent is compromised**.
The controls above make that hard (token, allowlist, no published port, minimal container), but not
impossible. For production you would run recovery through a purpose-built mechanism (for example an
orchestrator API with a narrowly scoped role, or a socket proxy that only permits container restarts).

## Local-demo limitations
- The dashboard and API have no login. Ports are bound to `127.0.0.1`, which limits access to your own machine. Do not expose them publicly without adding authentication.
- Tokens come from `.env`. Use long random values and never commit `.env`.
- Docker Desktop shares its VM with every container you run; a restart action only ever touches the two allowlisted ones.

## Added in Milestones 7 to 10

- **WebSocket (`/api/v1/ws`).** Browsers do not apply CORS to WebSockets, so the server checks the `Origin` header against `CORS_ORIGINS` and refuses anything else. It accepts at most 50 connections, drops clients that cannot take a message within 2 s, and is server-to-client only (the only thing it reads is the text `ping`). Events contain operational data already visible in the dashboard, never secrets.
- **Grafana.** Admin password required by Compose (`GRAFANA_ADMIN_PASSWORD`), sign-up and anonymous access off, port bound to `127.0.0.1`, dashboards provisioned read-only from files.
- **No login on the dashboard or API.** `POST /services`, `/metrics/ingest`, `/incidents`, `/healing/*`, `/simulation/*` and `PATCH /settings` are protected only by network placement. This is acceptable for `127.0.0.1` and an SSM tunnel; it is **not** acceptable on the internet. `docs/aws-deployment.md` describes a private option and an HTTPS-plus-password option, and lists real authentication (ALB with Cognito/OIDC) as future work.
- **Supply chain.** CI runs the full test suite and a Compose validation on every push; images pin versions (`grafana/grafana:11.4.0`, `caddy:2.8-alpine`, `nginx:1.27-alpine`).
