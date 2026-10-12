# Deployment

How to run AthleteOS (Zamor) in production on one Docker host: `docker-compose.prod.yml`, the
images it builds, and the operations around it (launch readiness LR3). Architecture background:
docs/ARCHITECTURE.md ("Deployment", "Scheduled jobs", "Security baseline").

```
internet --80/443--> proxy (Caddy, deploy/Caddyfile)            network "edge" 172.30.57.0/24
                       |-- /api/v1/imports/apple-health --> backend:8000   (513 MiB, streamed)
                       |-- /api/*                       --> backend:8000   (2 MiB)
                       '-- everything else              --> frontend:3000  (Next.js standalone)
backend (uvicorn) --+                                        network "data" (internal, no egress)
migrate (one-shot) -+--> db (Postgres 16, volume pgdata, not published)
jobs (scheduler) ---+
```

| Service | Image | Command | Notes |
|---|---|---|---|
| `proxy` | `deploy/proxy.Dockerfile` (caddy 2.11.7, Caddyfile baked in) | caddy | The only service with published ports (80, 443 tcp+udp). Fixed address `172.30.57.10`. |
| `frontend` | `frontend/Dockerfile` (built with `API_URL=http://backend:8000`) | `node server.js` | Non-root `node` (uid 1000), read-only filesystem. |
| `migrate` | `backend/Dockerfile` | `alembic upgrade head` | Runs once per `up`; `backend` and `jobs` start only after it exits 0. |
| `backend` | `backend/Dockerfile` | uvicorn, `UVICORN_WORKERS` processes | Non-root `zamor` (uid 10001), read-only filesystem, healthcheck on `/health`. |
| `jobs` | `backend/Dockerfile` | `python -m app.jobs.scheduler` | One replica; the daily retention job (docs/ARCHITECTURE.md "Scheduled jobs"). |
| `db` | `postgres:16.15-bookworm` | postgres | Volume `pgdata`; only on the internal `data` network. |

All three backend roles run the same image, as the same non-root user, with all capabilities
dropped and `no-new-privileges`. No image contains a secret: configuration arrives at run time
from the env file, and `backend/.dockerignore`, `frontend/.dockerignore` and `deploy/.dockerignore`
keep `.env*` out of every build context.

## Prerequisites
- A Linux host with Docker Engine 24+ and the Compose plugin v2.24+ (tested with Docker 29.8,
  Compose 5.5), 2 vCPU / 4 GB RAM or more, and disk for Postgres, backups and upload temp files
  (an Apple Health upload is held on disk, up to 512 MiB, while it is parsed).
- A DNS name pointing at the host, with inbound ports 80 and 443 open (Caddy obtains and renews
  the certificate automatically; port 80 must stay reachable for the ACME HTTP challenge).
- An Anthropic API key for the parser.
- `openssl` to generate secrets.

## Configuration
Copy the template and fill in every `REPLACE_ME`:

```bash
cp deploy/env.production.example .env.production   # git-ignored (.env.*)
chmod 600 .env.production
openssl rand -hex 32   # JWT_SECRET; run again for RATE_LIMIT_PEPPER
openssl rand -hex 24   # POSTGRES_PASSWORD (hex: it goes into a URL unescaped)
```

Always pass the file twice, as `--env-file .env.production` (compose interpolation: ports, site
name, Postgres credentials) and through `ZAMOR_ENV_FILE` inside it (the env file the backend,
migrate and jobs containers read). Passing `--env-file` also stops compose from reading a
developer `.env` in the repository root. The examples below use an alias:

```bash
alias zc='docker compose --env-file .env.production -f docker-compose.prod.yml'
```

| Variable | Used by | Meaning |
|---|---|---|
| `ZAMOR_ENV_FILE` | compose | Path of this env file (default `.env.production`). |
| `SITE_ADDRESS` | proxy | Public host name. A real domain gets automatic HTTPS; `localhost` uses Caddy's internal CA (smoke test only). |
| `HSTS` | proxy | `on` for a real domain (Strict-Transport-Security, one year, includeSubDomains); `off` (default) for localhost. |
| `API_MAX_BODY` | proxy | Body limit on `/api/*` except the import route (default `2MiB`). |
| `ZAMOR_HTTP_PORT`, `ZAMOR_HTTPS_PORT` | proxy | Host ports to publish (default 80, 443). |
| `ZAMOR_VERSION` | compose | Tag for the three built images (use the git commit). |
| `ZAMOR_SUBNET`, `ZAMOR_PROXY_IP` | compose | The `edge` network and the proxy's fixed address (default `172.30.57.0/24`, `.10`). Change both together if the range collides. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | db, backend | Database credentials; `DATABASE_URL` is built from them in the compose file. |
| `APP_ENV` | backend | `production`. (`staging` exists only for the smoke test, see below.) |
| `JWT_SECRET` | backend | Session-cookie signing key, at least 32 bytes. Rotating it signs everyone out. |
| `RATE_LIMIT_PEPPER` | backend | HMAC key for rate-limit buckets. Optional; when unset it is derived from `JWT_SECRET` and the API logs a warning at startup. |
| `COOKIE_SECURE` | backend | Must be `true`. |
| `CORS_ORIGINS` | backend | JSON list; the public origin only (`["https://zamor.example"]`). The browser calls the same origin through the proxy. |
| `LLM_PROVIDER` | backend | `anthropic`. |
| `ANTHROPIC_API_KEY` | backend | Parser, weekly narrative and Ask Zamor calls. |
| `PARSER_MODEL`, `PARSER_FALLBACK_MODEL`, `PARSER_TIMEOUT_SECONDS` | backend | Optional model overrides. |
| `UVICORN_WORKERS` | backend | API processes (default 2). |
| `JOBS_DAILY_HOUR_UTC` | jobs | Hour the daily retention job runs (default 3). |
| Rate limits, retention, import caps | backend | Optional; names and defaults in `backend/app/core/config.py` and docs/API.md "Rate limits". `IMPORT_MAX_UPLOAD_BYTES` above 512 MiB also needs the proxy limit in `deploy/Caddyfile` raised. |

Set by the compose file and ignored if present in the env file: `TRUSTED_PROXY_IPS` (the proxy's
fixed address), `DATABASE_URL`, `IMPORT_TMP_DIR` (`/var/lib/zamor/imports`, volume
`imports_tmp`, shared by `backend` and `jobs`), `DB_AUTO_CREATE=false`.

**The API refuses to start with unsafe settings.** With `APP_ENV=production` (or `staging`)
`Settings` validation fails, listing every problem by setting name and never by value, when:
`JWT_SECRET` is missing, the development default, or shorter than 32 bytes; `DB_AUTO_CREATE` is
true; `COOKIE_SECURE` is false; `CORS_ORIGINS` contains `*`; `TRUSTED_PROXY_IPS` is empty;
`DATABASE_URL` is not PostgreSQL. In `production` only, also when `LLM_PROVIDER=stub` or the
Anthropic key is missing. `migrate` and `jobs` load the same settings, so a bad env file stops
the whole stack before any traffic. Check a filled-in file without starting anything:

```bash
zc config --quiet && echo "compose OK"
zc run --rm --no-deps migrate python -c "from app.core.config import Settings; Settings(); print('settings OK')"
```

`staging` applies every production check except the LLM ones. It exists so the local smoke test
can run the real stack with the stub parser; never use it for a deployment that real users
reach.

## Build and first deploy
```bash
git checkout <release-commit>
export ZAMOR_VERSION=$(git rev-parse --short HEAD)   # or set it in .env.production
zc build
zc up -d            # db -> migrate (alembic upgrade head) -> backend, jobs -> frontend -> proxy
zc ps -a            # migrate "Exited (0)", everything else "running (healthy)"
zc logs migrate     # the applied revisions
curl -fsS https://zamor.example/api/v1/health
```

`migrate` runs on every `up`; `alembic upgrade head` is a no-op when the schema is current. If it
fails, `backend` and `jobs` do not start (`depends_on: service_completed_successfully`) and the
proxy keeps waiting: read `zc logs migrate`, fix, `zc up -d` again.

## Smoke test (local)
```bash
make prod-config   # docker-compose.prod.yml against deploy/env.production.example
make prod-smoke    # deploy/smoke.sh
```

`deploy/smoke.sh` never reads a repository `.env`. It writes a throwaway env file with fresh
random secrets into a private temporary directory (`APP_ENV=staging`, `LLM_PROVIDER=stub`,
`SITE_ADDRESS=localhost`, ports 18080/18443, subnet 172.30.59.0/24, project `zamor-smoke`, signup
per-IP limit 3), builds and starts the stack, and checks: `/` and `/api/v1/health` answer 200 through
the proxy over HTTPS; HTTP redirects to HTTPS; the security headers are set and HSTS is off on
localhost; FastAPI's `/docs` is not exposed; signup sets an `HttpOnly`, `Secure` cookie, login and
`/auth/me` work with it; a spoofed `X-Forwarded-For` does not escape the per-IP signup limit; a
3 MB JSON body to `/api/v1/auth/login` is refused by the proxy (413) while a 3 MB upload to the
import route reaches the backend (its own `422 invalid_import`); `migrate` exited 0; `jobs` is
running and ran the daily job at start; backend and frontend run as non-root; only the proxy
publishes ports; the same configuration with `APP_ENV=production` refuses to start. Then it runs
`down -v` and deletes the temporary directory (`KEEP=1` leaves the stack up and prints the `down`
command). Output is `PASS`/`FAIL` lines and `SMOKE TEST PASSED`.

## Client IP and the proxy
The backend keys per-IP rate limits (login, signup, waitlist, guardian redeem) on the client
address it derives itself (`app.api.deps.get_client_ip`): it believes `X-Forwarded-For` only
from a peer in `TRUSTED_PROXY_IPS` and then uses the **rightmost** entry. In this stack:
- Caddy trusts no upstream proxy (no `trusted_proxies` in the Caddyfile, deliberately), so for
  every request it **replaces** any client-supplied `X-Forwarded-For` with the TCP peer address.
  A spoofed header never reaches the backend (verified by the smoke test).
- `TRUSTED_PROXY_IPS` is the proxy's fixed address on the `edge` network, set in the compose
  file. The frontend container is also on `edge` but is not trusted: anything it forwards keys on
  its own address.
- uvicorn runs with `--no-proxy-headers`, so the header is interpreted once, by the app.
- Do not put a CDN or load balancer in front of Caddy without revisiting this: Caddy would have
  to trust it (`trusted_proxies`) and would then append the CDN's address, which the backend
  would take as the client.
- Behind Docker Desktop (macOS/Windows) every client appears as the VM gateway address; on a
  Linux host with published ports the real client address reaches Caddy.

## Body limits and timeouts
- `/api/v1/imports/apple-health`: 513 MiB (the backend's `IMPORT_MAX_UPLOAD_BYTES` default of
  512 MiB plus 1 MiB of multipart framing; Caddy's `MiB` is binary, its `MB` decimal), streamed to
  the backend without buffering, 15 minutes to the backend's answer. The backend still enforces
  its own cap (`413 import_too_large`).
- Every other `/api/*` route: `API_MAX_BODY` (2 MiB). A full 2000-item `/imports/batch` in compact
  JSON is well under 1 MB. 3 minutes to the backend's answer (parse calls can retry the model).
- Frontend: 1 MiB, 1 minute.
- In production the Next.js import route handler and the `/api` rewrite are not used: the proxy
  sends `/api/*` straight to FastAPI.

## Security headers
Set by the proxy on every response: `Content-Security-Policy` (same-origin only;
`'unsafe-inline'` for scripts and styles because the Next.js App Router inlines its bootstrap and
flight data; `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`,
`form-action 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (camera, microphone,
geolocation, payment, usb off), `Cross-Origin-Opener-Policy: same-origin`, HSTS when `HSTS=on`;
`Server` and `X-Powered-By` are removed. Checked 2026-10-11 with headless Chromium against the
smoke stack (landing, signup through the form, `/today`, `/body`, `/trends`, `/week`,
`/history`, `/you`): no CSP violations and no page errors. Moving to nonce-based scripts would
need the frontend to render a per-request nonce.

## Backups
The only state worth backing up is the `pgdata` database (`caddy_data` holds the certificates
and ACME account; it can be regenerated, but keeping it avoids issuance rate limits).

Nightly logical backup (cron on the host; keep copies off the host, encrypted, with retention that
matches docs/DATA_MODEL.md "Deletion and retention": a deleted account remains in old backups
until they expire, so keep the backup window short, e.g. 14-30 days):

```cron
15 2 * * * cd /srv/zamor && docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > /srv/backups/zamor-$(date +\%F).dump && find /srv/backups -name 'zamor-*.dump' -mtime +14 -delete
```

Test a restore at least monthly, into a scratch container, never the live database:

```bash
docker run -d --name zamor-restore -e POSTGRES_PASSWORD=restore-test postgres:16.15-bookworm
docker exec -i zamor-restore sh -c 'until pg_isready -U postgres; do sleep 1; done; createdb -U postgres athleteos'
docker exec -i zamor-restore pg_restore -U postgres -d athleteos --no-owner < /srv/backups/zamor-YYYY-MM-DD.dump
docker exec zamor-restore psql -U postgres -d athleteos -c 'select version_num from alembic_version' -c 'select count(*) from users'
docker rm -f zamor-restore
```

## Upgrades
1. Read the release's migrations (`backend/alembic/versions/`) and docs/PROGRESS.md.
2. Take a backup (above).
3. `git checkout <new-commit>`, set `ZAMOR_VERSION` to the new commit, `zc build`.
4. `zc up -d`: `migrate` applies new revisions, then `backend`, `jobs`, `frontend` and `proxy` are
   recreated. Expect a short interruption while the backend restarts (one host, no rolling
   update).
5. `zc ps -a`, `curl -fsS https://<site>/api/v1/health`, and a login.

## Rollback
- **Application only (no new migrations in the release):** set `ZAMOR_VERSION` back to the
  previous tag (images are kept locally until pruned) and `zc up -d --no-build`.
- **With new migrations:** prefer restoring the pre-upgrade backup if the release has been live
  only briefly. `alembic downgrade` must run with the **newer** image (only it knows the newer
  revisions) before switching back: `zc run --rm migrate alembic downgrade <previous-revision>`.
  Every migration implements `downgrade`, but a downgrade that drops a column or table loses the
  data written to it since the upgrade, so take a backup first and read the migration's
  `downgrade()` before running it. Then start the previous image with `--no-build`.

## Logs
`docker compose logs` (json-file driver, 10 MB x 5 files per container). The API logs ids, counts
and exception type names, never session text, emails, passwords or tokens (docs/API.md
"Logging"); database errors hide bound parameters. uvicorn access logs are off
(`--no-access-log`: request lines carry paths and query strings) and Caddy writes no access log
(no `log` directive). Rate-limit buckets are HMACs, not addresses. If you add access logging,
treat it as personal data (client IPs) and set a retention.

## The jobs service
`jobs` runs `python -m app.jobs.scheduler`: the daily retention and cleanup job at
`JOBS_DAILY_HOUR_UTC`:00 UTC, and once at start if the last successful run is 24 hours old or
missing. It mounts the same `imports_tmp` volume as the backend so it can delete abandoned upload
temp files. Run it by hand with `zc run --rm jobs python -m app.jobs.daily [--dry-run]`; the
Postgres advisory lock makes an overlapping run skip. Check it with
`zc logs jobs | grep 'scheduler daily job'` (counts only).

## Scaling notes
- API processes: raise `UVICORN_WORKERS`. Every rate limit, quota and narrative budget is
  database-backed (`rate_limit_events`, Ask Zamor audit rows), so limits hold across processes
  and containers.
- More backend containers (`zc up -d --scale backend=N`) also work behind Caddy's
  `reverse_proxy backend:8000` (Docker DNS round robin), but the proxy's view of upstream health
  is basic; a second host needs an external load balancer and a fresh look at "Client IP" above.
- The scheduler should stay one replica. A second one is safe (the job takes an advisory lock)
  but useless.
- Postgres is a single container with a local volume. For managed Postgres, drop the `db`
  service, point `DATABASE_URL` at it (edit the compose `environment`), and keep the backups and
  restore tests.

## What remains for humans
The engineering side ends here. Before real users: the pre-launch checklist in docs/PROGRESS.md
(production settings, counsel review of docs/SAFETY_AND_LANGUAGE.md and the privacy posture,
sport-scientist review of the knowledge base, safeguarding lead, email delivery), plus
operations this repo cannot do: the domain and DNS, the host and its OS updates, firewall
(only 80/443 inbound; SSH restricted), off-host encrypted backup storage, uptime monitoring of
`/api/v1/health`, alerting on `jobs` failures (`status=failed` lines), and who holds the
secrets.
