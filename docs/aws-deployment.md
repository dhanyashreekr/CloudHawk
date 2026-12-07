# Deploying CloudHawk on AWS

> **Honest status.** CloudHawk runs with Docker Compose. Everything in this guide is a plan built from the project's actual configuration. It has **not** been run against a real AWS account from the development environment, so treat the commands as a careful starting point and expect small fixes. Nothing here changes the code: the application is the same on your laptop and on AWS.

## 1. Readiness check

| Question | Answer |
|---|---|
| Is it containerised with health checks? | Yes. Every service has a Dockerfile; Most services (Postgres, backend, Grafana, recovery agent, demo services) have Compose health checks. `GET /api/v1/health` (liveness) and `/health/ready` (database) suit load-balancer checks. |
| Is configuration external? | Yes. Everything comes from environment variables / `.env`; no secrets in images. |
| Is state separated from compute? | Yes. All state is in PostgreSQL (and Prometheus/Grafana volumes). `DATABASE_URL` can point at Amazon RDS. |
| Is it safe on the open internet? | **No, not by itself.** The dashboard and API have no login and the write endpoints are unauthenticated. Never publish port 8000 or 3000 as they are. Use option A or B below. |
| Does self-healing work on any AWS compute? | Only where the recovery agent can reach a Docker daemon: **EC2 with Docker, yes. ECS Fargate or EKS, no** (there is no Docker socket; recovery would have to call the ECS/Kubernetes API with a narrowly scoped IAM role, which is future work). |
| Is WebSocket supported? | Yes, through nginx, Caddy and an ALB (set the ALB idle timeout above 60 s; the server pings every 25 s). |

## 2. Recommended path: one EC2 instance running Compose

Why: it is the closest to what you already run and tested, keeps self-healing functional, and is cheap and easy to tear down.

**Instance.** Ubuntu 24.04, at least 2 vCPU and 4 GB RAM (for example `t3.medium`), 20 GB gp3 disk. The stack runs about eight containers and the backend image trains its ML models while building; 2 GB machines tend to run out of memory. These sizes are guidelines, not measurements.

**Network (security group).** Inbound: nothing at all for option A; 80 and 443 only for option B. **Do not open 22 to the world**; use SSM Session Manager (attach an instance role with `AmazonSSMManagedInstanceCore`) or restrict 22 to your IP. Outbound: allow.

### Steps

1. Launch the instance, connect with SSM or SSH.
2. Copy the project and run the helper (installs Docker, adds swap):
   `ssh ubuntu@<ip> 'bash -s' < deploy/ec2-setup.sh`
3. On the instance: unzip, `cp .env.example .env`, and set **every** secret to a long random value (`openssl rand -hex 24`): `POSTGRES_PASSWORD`, `WORKLOAD_ADMIN_TOKEN`, `RECOVERY_AGENT_TOKEN`, `GRAFANA_ADMIN_PASSWORD`.
4. `docker compose up --build -d`, then `python3 scripts/smoke_test.py --simulate`. All checks should pass.

### Option A: private (safest, nothing public)

Leave the Compose ports bound to `127.0.0.1` (the default) and reach them through a tunnel from your laptop:

```bash
aws ssm start-session --target i-0123456789abcdef0 \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
```

Repeat for 3001 (Grafana) if wanted, then open http://localhost:3000. This is the right choice for a project demo: no certificate, no password handling, no attack surface.

### Option B: public HTTPS with a password

1. Point a DNS name at the instance's Elastic IP.
2. Open inbound 80 and 443 in the security group.
3. In `.env` add (see `.env.example`): `CLOUDHAWK_DOMAIN`, `CLOUDHAWK_BASIC_USER`, `CLOUDHAWK_BASIC_HASH` (single-quoted bcrypt hash from `docker run --rm caddy:2.8-alpine caddy hash-password --plaintext 'your-password'`) and `CORS_ORIGINS=https://<your domain>` (the WebSocket refuses origins that are not listed).
4. `docker compose -f docker-compose.yml -f docker-compose.aws.yml up --build -d`.

Caddy obtains the TLS certificate by itself and asks for the password on every request, including API and WebSocket traffic. Grafana, Prometheus and the raw API stay on `127.0.0.1` (reach them via option A's tunnel). Use a strong password: basic auth is a single shared credential, not user management.

## 3. Hardening checklist before showing it to anyone else

- [ ] All four secrets replaced with random values; `.env` never committed.
- [ ] No security-group rule exposes 3000, 3001, 8000, 9090 or 5432.
- [ ] SSH closed to the world (SSM or your IP only); IMDSv2 required on the instance.
- [ ] EBS volume encrypted; automatic snapshots on.
- [ ] Self-healing left **off** (the default) unless you are demonstrating it; safe mode left **on**.
- [ ] `docker compose logs` checked for `AUDIT` lines after the demo.

## 4. Optional upgrades (not implemented, with what each needs)

| Upgrade | What changes |
|---|---|
| **Amazon RDS for PostgreSQL** | Set `DATABASE_URL` to the RDS endpoint, drop the `postgres` service from Compose, allow the instance's security group on port 5432 in the RDS security group. |
| **Real login** | Put an Application Load Balancer with Cognito or OIDC authentication in front, or add authentication to the API. Needed before multi-user or internet-wide use. |
| **CloudWatch Logs** | Use Docker's `awslogs` logging driver (instance role needs `logs:CreateLogStream` and `logs:PutLogEvents`). |
| **ECS Fargate / EKS** | Needs a new recovery mechanism (ECS `UpdateService` / Kubernetes rollout restart with a least-privilege role) instead of the Docker-socket agent, plus managed Prometheus/Grafana or sidecar equivalents. |
| **Monitor real workloads** | Add targets to the backend's `MONITORED_TARGETS` (comma-separated `name|container|url`, passed in the backend's `environment:`) and to `monitoring/prometheus/prometheus.yml`; models were trained on synthetic data, so retrain on real metrics before trusting scores. |

## 5. Cost control

Stop the instance when not demonstrating (the EBS volume and Elastic IP still bill a small amount); terminate everything and delete the volume and Elastic IP when finished. Set an AWS Budget alert before you start.
