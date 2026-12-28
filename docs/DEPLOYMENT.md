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
| `RATE_LIMIT_PEPPER` | backend | HMAC key for rate-limit buckets, at least 32 bytes, different from `JWT_SECRET` (`openssl rand -hex 32` again). **Required in production.** (`staging` may leave it unset: it is then derived from `JWT_SECRET` and the API logs a warning at startup.) |
| `COOKIE_SECURE` | backend | Must be `true`. |
| `CORS_ORIGINS` | backend | JSON list; the public origin only (`["https://zamor.example"]`). The browser calls the same origin through the proxy. |
| `LLM_PROVIDER` | backend | `anthropic`. |
| `ANTHROPIC_API_KEY` | backend | Parser, weekly narrative and Ask Zamor calls. |
| `ANTHROPIC_WORKSPACE_ID` | backend | Only for an organisation-level key: the workspace it works in (`wrkspc_...`), sent as the `anthropic-workspace-id` header. Empty for a workspace-scoped key. |
| `PARSER_MODEL`, `PARSER_FALLBACK_MODEL`, `PARSER_TIMEOUT_SECONDS` | backend | Optional model overrides. |
| `SIGNUPS_OPEN` | backend | `true` (default) or `false`. While false, `POST /auth/signup` answers `403 signups_closed` and the signup page shows a notice with the waitlist; the website, waitlist, login and existing accounts are unaffected. The production template sets `false`; change it to `true` and restart `backend` only when the counsel and safeguarding reviews are on record (docs/LAUNCH_CHECKLIST.md). |
| `AI_ESTIMATE_POLICY` | backend | `off` (default), `unmatched` or `always`. See "AI load estimator" below before changing it. |
| `ESTIMATOR_MODEL`, `ESTIMATOR_EFFORT`, `ESTIMATOR_SAMPLES`, `ESTIMATOR_EXTRA_SAMPLES`, `ESTIMATOR_TIMEOUT_SECONDS`, `ESTIMATOR_MAX_OUTPUT_TOKENS`, `ESTIMATOR_DAILY_CALL_CAP`, `ESTIMATOR_PENDING_TIMEOUT_SECONDS`, `ESTIMATOR_RETRY_AFTER_SECONDS`, `ESTIMATOR_STUB_PROFILE` | backend | Optional; only read when the policy is `unmatched` or `always`. Defaults and meaning in "AI load estimator" below. |
| `UVICORN_WORKERS` | backend | API processes (default 2). Mind the Postgres connection budget: "Database connections". |
| `RATE_LIMIT_POOL_SIZE`, `RATE_LIMIT_MAX_OVERFLOW`, `RATE_LIMIT_POOL_TIMEOUT_SECONDS` | backend | The rate limiter's own connection pool per API process (defaults 5, 5, 5 s). See "Database connections". |
| `JOBS_DAILY_HOUR_UTC` | jobs | Hour the daily retention job runs (default 3). |
| `PUBLIC_BASE_URL` | backend, jobs | The public https origin (`https://zamor.example`); provider OAuth redirect URIs and the links in account emails are built from it. **Required (https) in production**, and in staging when a provider is enabled. |
| `EMAIL_BACKEND` | backend, jobs | `smtp` (**required in production**). `console` (staging smoke test, development) only logs that an email would be sent; `memory` is for tests and refused outside development and test. "Email" below. |
| `SMTP_HOST`, `SMTP_PORT` | backend, jobs | The mail provider's SMTP submission host and port (587 with STARTTLS, 465 with `SMTP_SSL`). `SMTP_HOST` required with `smtp`. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | backend, jobs | SMTP credentials (the password is a secret: `SecretStr`, never logged). A username needs a password. |
| `SMTP_STARTTLS`, `SMTP_SSL` | backend, jobs | `SMTP_STARTTLS=true` (default, port 587) or `SMTP_SSL=true` (port 465), never both; one of them is required in deployed environments (no plain-text SMTP). |
| `SMTP_TIMEOUT_SECONDS` | backend, jobs | Connect and read timeout per message (default 10, at most 60). |
| `EMAIL_FROM`, `EMAIL_REPLY_TO` | backend, jobs | From header (`Zamor <no-reply@zamor.example>`, required with `smtp`; use a domain with SPF, DKIM and DMARC set up at the provider) and an optional monitored Reply-To. |
| `LEGAL_DIR` | backend | Directory holding `privacy.md` and `terms.md`. **Set by the compose file** to `/app/legal`, where `./legal` is mounted read-only into `backend` ("Legal documents" below); outside compose the default is the repository's `legal/`. |
| `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL`, `NEXT_PUBLIC_INSTAGRAM_HANDLE` | frontend (build) | Public values inlined into the browser bundle at **build** time (compose passes them as build args from this file): the privacy contact shown on the legal pages and the footer's social handle (without `@`). Empty hides them. Rebuild the frontend image (`zc up -d --build frontend`) after changing either. Not secrets. |
| `GRANT_CREATE_RATE_LIMIT_ATTEMPTS`, `GRANT_CREATE_RATE_LIMIT_WINDOW_SECONDS` | backend | `POST /api/v1/sharing/grants` per owner per window, any outcome (defaults 20 per 86 400 s: limits invitation spam and probing). |
| `MEMBERSHIP_INVITE_RATE_LIMIT_ATTEMPTS`, `MEMBERSHIP_INVITE_RATE_LIMIT_WINDOW_SECONDS` | backend | Phase 7b: `POST /api/v1/teams/{id}/invitations` per inviting user per window, any outcome (defaults 50 per 86 400 s: limits invitation spam and probing). The answer is held to `GRANT_CREATE_MIN_RESPONSE_SECONDS` too. |
| `PROFILE_RATE_LIMIT_ATTEMPTS`, `PROFILE_RATE_LIMIT_WINDOW_SECONDS` | backend | `PATCH /api/v1/auth/profile` per user per window, any outcome (defaults 30 per 3 600 s: bounds probing of the display-name filter). |
| `GRANT_CREATE_MIN_RESPONSE_SECONDS` | backend | A created grant is never answered faster than this (default 0.3, at most 5): best-effort timing neutrality whether or not the email has an account. |
| `RESEND_VERIFICATION_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS`, `PASSWORD_RESET_EMAIL_RATE_LIMIT_ATTEMPTS`, `PASSWORD_RESET_IP_RATE_LIMIT_ATTEMPTS`, `PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS`, `CHANGE_EMAIL_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS`, `PASSWORD_RESET_MIN_RESPONSE_SECONDS` | backend | Optional email-flow limits (defaults 3 per hour per user or email, 10 per hour per IP for reset requests, reset answered in at least 0.4 s); names and defaults in `backend/app/core/config.py` and docs/API.md "Rate limits". |
| `WAITLIST_RETENTION_DAYS` | jobs | Days a waitlist signup is kept before the daily job deletes it (default 180). |
| `PROVIDER_TOKEN_KEY` | backend, jobs | Fernet key(s) encrypting provider tokens at rest (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`). Several comma-separated keys rotate (the first encrypts). **Required when a provider is enabled.** Losing it makes every stored token unreadable: athletes must reconnect. |
| `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET` | backend, jobs | Enable WHOOP (docs/INTEGRATIONS.md). Unset: WHOOP is shown as unavailable. |
| `GARMIN_CLIENT_ID`, `GARMIN_CLIENT_SECRET`, `GARMIN_WEBHOOK_PATH_SECRET` | backend, jobs | Enable Garmin (all three; docs/INTEGRATIONS.md section 12). The path secret: at least 32 URL-safe characters (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). Unset: Garmin is shown as unavailable. |
| `GARMIN_AUTHORIZE_URL`, `GARMIN_TOKEN_URL`, `GARMIN_API_BASE_URL`, `GARMIN_REQUIRED_PERMISSIONS` | backend, jobs | Optional; defaults in docs/INTEGRATIONS.md "Configuration" (https required). |
| `WHOOP_SCOPES`, `WHOOP_AUTHORIZE_URL`, `WHOOP_TOKEN_URL`, `WHOOP_API_BASE_URL`, `INTEGRATION_*`, `CONNECTION_*_RATE_LIMIT_*` | backend, jobs | Optional; defaults in `backend/app/core/config.py` and docs/INTEGRATIONS.md "Configuration". The three WHOOP URLs must be https when WHOOP is enabled. `INTEGRATION_REQUEST_BUDGET_SECONDS` (60, at most 150) bounds a WHOOP fetch inside a request (connect backfill, sync) below the proxy's 3 minute `/api` response timeout; keep it there if you change either. `INTEGRATIONS_FAKE` is refused here. |
| Rate limits, retention, import caps | backend | Optional; names and defaults in `backend/app/core/config.py` and docs/API.md "Rate limits". `IMPORT_MAX_UPLOAD_BYTES` above 512 MiB also needs the proxy limit in `deploy/Caddyfile` raised. |

Set by the compose file and ignored if present in the env file: `TRUSTED_PROXY_IPS` (the proxy's
fixed address), `DATABASE_URL`, `IMPORT_TMP_DIR` (`/var/lib/zamor/imports`, volume
`imports_tmp`, shared by `backend` and `jobs`), `DB_AUTO_CREATE=false`, `LEGAL_DIR=/app/legal`.

Fixed retention windows (not settings; docs/DATA_MODEL.md "Retention windows"): grant
invitations never accepted are deleted 30 days after they ended; Apple Health
import jobs still `processing` after an hour are marked failed, finished ones are deleted after
30 days.

**The API refuses to start with unsafe settings.** With `APP_ENV=production` (or `staging`)
`Settings` validation fails, listing every problem by setting name and never by value (`hide_input_in_errors`: no validation error, in any environment, echoes an input value, so a startup error in the logs never carries a secret or the `DATABASE_URL` password; code that serialises a `ValidationError` itself must use `errors(include_input=False)`), when:
`JWT_SECRET` is missing, the development default, shorter than 32 bytes or still contains
`REPLACE_ME`; `RATE_LIMIT_PEPPER` (when set) contains `REPLACE_ME`, is shorter than 32 bytes or
equals `JWT_SECRET`; `ANTHROPIC_API_KEY` (when set) contains `REPLACE_ME`; `DB_AUTO_CREATE` is
true; `COOKIE_SECURE` is false; `CORS_ORIGINS` contains `*`; `TRUSTED_PROXY_IPS` is empty;
`DATABASE_URL` is not PostgreSQL. In `production` only, also when `ESTIMATOR_STUB_PROFILE` is
true. `AI_ESTIMATE_POLICY` accepts `off`, `unmatched` and `always` in every environment; any other value fails validation. In `production` only, also when `RATE_LIMIT_PEPPER` is unset,
`LLM_PROVIDER=stub` or the Anthropic key is missing. With a provider enabled (WHOOP client id
and secret set, or the three Garmin settings), also when `PROVIDER_TOKEN_KEY` is missing,
malformed or a placeholder, a WHOOP or Garmin credential contains `REPLACE_ME`, or
`PUBLIC_BASE_URL` is not `https://`, or (WHOOP enabled) a WHOOP URL is not https. Email (launch
final): in `production` when `EMAIL_BACKEND` is not `smtp` or `PUBLIC_BASE_URL` is not the https
origin; in both, with `smtp`, when `SMTP_HOST` or `EMAIL_FROM` is missing, neither
`SMTP_STARTTLS` nor `SMTP_SSL` is on, or an email setting contains `REPLACE_ME`; everywhere when
`EMAIL_BACKEND=memory` outside development/test, both TLS modes are on, or a username has no
password. Garmin credentials without `GARMIN_WEBHOOK_PATH_SECRET`, a
path secret shorter than 32 URL-safe characters or with `REPLACE_ME`, or a non-https Garmin URL
are refused too; `INTEGRATIONS_FAKE` is
refused in both. `migrate` and `jobs` load the same settings, so a bad env file stops
the whole stack before any traffic. Check a filled-in file without starting anything:

```bash
zc config --quiet && echo "compose OK"
zc run --rm --no-deps migrate python -c "from app.core.config import Settings; Settings(); print('settings OK')"
```

`staging` applies every production check except the LLM ones and the required pepper. It exists so the local smoke test
can run the real stack with the stub parser; never use it for a deployment that real users
reach.

## Email
Account emails (verification, password reset, email-change confirmation and notice, "password
changed") go through one SMTP connection per message with TLS (`app.core.email`). Choose a
provider with an SMTP submission endpoint, verify the sending domain there (SPF, DKIM, DMARC),
and set the `SMTP_*` and `EMAIL_FROM` variables above. Messages are plain text plus minimal HTML
with no images or tracking; links point at `PUBLIC_BASE_URL` with the token in the URL fragment.
A send failure is logged as `email not sent template=<name> error=<ExceptionClass>` (no address,
no link) and never fails the request; resend-verification answers `503 email_unavailable`. After
the first deploy, check delivery with the operator CLI ("Support requests":
`resend-verification` on a test account) and watch for those log lines. Staging (the smoke test)
uses `EMAIL_BACKEND=console` and logs a warning at startup.

## Legal documents
The privacy notice and terms are `legal/privacy.md` and `legal/terms.md` (Markdown, written by
the owner with counsel; the repository holds templates with section guidance). The API reads them
once at startup from `LEGAL_DIR` and serves them at `GET /api/v1/legal/{privacy,terms}`; each
document's version is a hash of its content, and signup records the versions accepted. **The API
refuses to start in production while either file is missing, empty (or whitespace only) or still contains the marker line
`<!-- ZAMOR-LEGAL-TEMPLATE: replace before launch -->`** (staging starts with a warning; the
smoke test runs on the templates). The backend image is built from `backend/` only, so
`docker-compose.prod.yml` mounts the checkout's `./legal` read-only at `/app/legal` in the
`backend` service and sets `LEGAL_DIR=/app/legal`: fill in the two files in the checkout on the
server. Editing a file changes its version: restart the backend (`zc restart backend`) to serve
it, and new signups accept the new version (existing
accounts keep the version they accepted on record).

## Support requests
`python -m app.cli` handles account requests that arrive by email (run it only after checking
the request came from the account's own address, or from a guardian through the safeguarding
process). Output and logs carry counts and yes/no flags only, never the address, names, athlete
data, tokens or links.

```bash
zc run --rm --no-deps -v "$PWD/exports:/exports" backend \
  python -m app.cli export-account --email person@example.com --format json --out /exports/export.json
zc run --rm --no-deps backend python -m app.cli delete-account --email person@example.com --confirm
zc run --rm --no-deps backend python -m app.cli resend-verification --email person@example.com
zc run --rm --no-deps backend python -m app.cli list-account-status --email person@example.com
```

`export-account` (`--format json` or `csv`) writes the same export the athlete can download, mode
0600, and never overwrites a file unless `--force`; send it to the person over a secure channel
and delete your copy. `delete-account` is the same immediate, irreversible erasure as in-app
deletion (provider connections revoked first, deletion ledger written) and needs `--confirm`.
Locally: `make account-export EMAIL=... OUT=...`, `make account-delete EMAIL=... CONFIRM=yes`,
`make account-resend EMAIL=...`, `make account-status EMAIL=...`.

## AI load estimator
ADR 0003 (`docs/decisions/0003-ai-load-estimator.md`), docs/LOAD_MODEL.md section 14. A second
model call that estimates body-region involvement for activities the knowledge base does not
know. **It ships switched off.** With `AI_ESTIMATE_POLICY=off` no estimator call is made, the
table `ai_activity_profiles` is neither read nor written, and estimates are exactly what the
knowledge base gives.

Migration `0027_ai_activity_profiles.py` must be applied whatever the policy is: it adds the
table and two nullable columns on `load_estimates` that the application reads on every load
query. `migrate` applies it on `zc up -d` ("Upgrades"). It changes no existing row.

| Variable | Default | Meaning |
|---|---|---|
| `AI_ESTIMATE_POLICY` | `off` | `off`: no estimator call, ever. `unmatched`: activities the knowledge base does not know get an AI estimate in the background after a session write or Recompute. `always` (2026-12-04): the same, and every other logged activity with a stated quantity is sent to the estimator too; an activity the knowledge base knows keeps its dose and may have each level moved by at most one, and keeps the table's numbers when the estimate fails. |
| `ESTIMATOR_MODEL` | `claude-sonnet-5-5` | One model for every estimate. Part of the stored profile key: changing it means every activity is estimated again. |
| `ESTIMATOR_EFFORT` | `medium` | `low`, `medium` or `high` (`output_config.effort`). Part of the profile key. |
| `ESTIMATOR_SAMPLES` | `3` | Answers drawn per estimate (1 to 9); the median level per cell is used. Part of the profile key. |
| `ESTIMATOR_EXTRA_SAMPLES` | `2` | Further answers when any cell differs by two levels or more between samples (0 to 6). Part of the profile key. |
| `ESTIMATOR_TIMEOUT_SECONDS` | `60` | Timeout of one estimator call (one sample). |
| `ESTIMATOR_MAX_OUTPUT_TOKENS` | `16000` | `max_tokens` of one call (at least 1024). |
| `ESTIMATOR_DAILY_CALL_CAP` | `60` | Provider calls per athlete per UTC day; each sample is one call. An estimate is scheduled only while the calls used or reserved today plus `ESTIMATOR_SAMPLES + ESTIMATOR_EXTRA_SAMPLES` fit under it (12 new estimates a day with the defaults). Stored profiles never count. `0` schedules nothing. |
| `ESTIMATOR_PENDING_TIMEOUT_SECONDS` | `900` | A scheduled estimate still in flight after this long (the worker restarted) reads as not estimated and may be scheduled again by the next session write or Recompute. |
| `ESTIMATOR_RETRY_AFTER_SECONDS` | `3600` | How long a failed estimate waits before a later session write or Recompute may schedule it again. |
| `ESTIMATOR_STUB_PROFILE` | `false` | Only with `LLM_PROVIDER=stub`: the stub returns one fixed test profile instead of "cannot estimate", to exercise the flow locally without a provider. Not an estimate of anything. Refused when `APP_ENV=production`. |

The estimator uses `ANTHROPIC_API_KEY` and `ANTHROPIC_WORKSPACE_ID`, the same as the parser.
With `LLM_PROVIDER=anthropic` and no key, every estimate fails as `provider_failed` and the
activities stay not estimated. `PARSER_MODEL` and the parser call are not affected by any of
these settings.

**Before switching it on for real users (decision D9), with `unmatched` or `always`.** All
three must hold; none is done by this repository:
1. The repeatability run passes (`docs/research/ai-load-rules-proposal.md` section 6: 60
   activities x 10 fresh calls; proposed targets: identical level in at least 97% of cells and
   ICC at least 0.95 with three samples). It is a paid run and needs the owner's approval.
2. The published-order check passes (the order of exercises by tendon load agrees with the
   published order).
3. Counsel approves the new purpose line in the privacy policy (`legal/privacy.md`; the owner
   and counsel own that text). The estimator sends an activity's name as the athlete wrote it,
   with its sport, kind and stated quantities, to the provider, and stores it with the raw
   answers until the account is deleted.

Until the expert panel of D10 has reported, public wording stays: estimated by an AI model
under written rules; repeatable; not validated against experts.

`always` was meant to follow an expert panel (D10); the setting no longer enforces that order,
so switching it on before the panel has reported is the owner's call, with the same public
wording.

Operating notes:
- `always` costs more than `unmatched`: every logged activity with a new description is an
  estimate. For an activity the knowledge base knows, the description includes the stated
  sets, reps and kilograms, so a new weight on the bar is a new estimate. Calls are bounded
  per athlete and UTC day by `ESTIMATOR_DAILY_CALL_CAP` (12 new estimates with the
  defaults); activities past the cap keep the table's numbers, or stay not estimated when
  the table does not know them, until a later session write or Recompute. The first
  Recompute after switching to `always` schedules estimates for past sessions, most recent
  first, a day's cap at a time.
- Cost: one estimate is 3 to 5 samples (up to twice that when samples have to be drawn again),
  once per athlete and activity description; later sessions with the same description make no
  call. The daily cap bounds the calls per athlete. Each call logs `estimator_usage` (model,
  effort, stop reason, token counts, latency) and each estimate `estimator outcome` (status,
  failure code, calls, counts); never text.
- Estimates run as a background task in the `backend` process after the response
  (docs/ARCHITECTURE.md "Background work"). A restart loses running ones; they are scheduled
  again by the next session write or Recompute after the pending timeout.
- Past sessions get their estimates when the athlete runs Recompute, most recent first,
  within the daily cap.
- Changing `ESTIMATOR_MODEL`, `ESTIMATOR_EFFORT` or a sample count, a new knowledge-base
  version, or a new rulebook, prompt or schema version each make a new profile key, so every
  activity is estimated again on its next session write or Recompute. Old profile rows are
  kept.
- Switching back to `off`: no further call is made; stored estimates with AI parts read as
  stale and `POST /load/recompute` rebuilds them from the knowledge base alone. Stored
  profiles stay in the database (exported and deleted with the account).
- Rollback of the migration: "Rollback" below; the downgrade drops the table and the two
  columns, so stored profiles are lost.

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

## Provider integrations (WHOOP)
Register the app in the WHOOP Developer Dashboard (pre-launch checklist: app approval, privacy
policy URL): redirect URL `https://zamor.example/api/v1/connections/whoop/callback` (exactly
`PUBLIC_BASE_URL` + that path), webhook URL `https://zamor.example/api/v1/webhooks/whoop` with
model version **v2**, scopes `offline read:recovery read:sleep read:workout read:profile`. Put
the client id and secret and a fresh `PROVIDER_TOKEN_KEY` in the env file. The backend and jobs
containers need outbound HTTPS to `api.prod.whoop.com`. The webhook route takes no cookie and
is authenticated by its signature; it passes the proxy's normal 2 MiB `/api` body limit (the
app refuses bodies over 64 KiB). Disconnecting or deleting an account revokes access at WHOOP
(best effort); the daily `jobs` run pulls the last 3 days for every connection, so a missed
webhook is caught within a day. Live verification against the real WHOOP API is on the
pre-launch checklist (the code is built against the documented formats and a fake server).

## Provider integrations (Garmin)
Needs Garmin Connect Developer Program approval and a commercial licence (pre-launch checklist).
In Garmin's developer portal: redirect URL `https://zamor.example/api/v1/connections/garmin/callback`;
notification endpoint (push or ping, for `dailies`, `sleeps`, `hrv`, `activities`,
`deregistrations`, `userPermissionsChange`)
`https://zamor.example/api/v1/webhooks/garmin/<GARMIN_WEBHOOK_PATH_SECRET>`. Put the client id,
secret, path secret and `PROVIDER_TOKEN_KEY` in the env file; the backend and jobs containers
need outbound HTTPS to `apis.garmin.com` and the token host (`diauth.garmin.com` by default).
The path secret is the route's only authentication: **keep access logs off** (the backend
image runs uvicorn with `--no-access-log`; the proxy has no access log) or redact that path;
to rotate it, change the setting and the portal URL together. Notification bodies pass the
proxy's 2 MiB `/api` limit (the app's own limit is the same). Items marked unverified in
docs/INTEGRATIONS.md section 12.8 must be checked against the live API before launch.

## Smoke test (local)
```bash
make prod-config   # docker-compose.prod.yml against deploy/env.production.example
make prod-smoke    # deploy/smoke.sh
```

`deploy/smoke.sh` never reads a repository `.env`. It writes a throwaway env file with fresh
random secrets into a private temporary directory (`APP_ENV=staging`, `LLM_PROVIDER=stub`,
`EMAIL_BACKEND=console` (allowed in staging, refused in production), `SITE_ADDRESS=localhost`,
ports 18080/18443, subnet 172.30.59.0/24, project `zamor-smoke`, signup per-IP limit 3), builds
and starts the stack on the repository's template legal files (staging starts on them with a
warning), and checks: `/` and `/api/v1/health` answer 200 through
the proxy over HTTPS; HTTP redirects to HTTPS; the security headers are set and HSTS is off on
localhost; a page has exactly one Content-Security-Policy, the frontend's nonce policy (nonce and
`'strict-dynamic'`, no `'unsafe-inline'` in `script-src`, a different nonce per request), while
`/api/v1/health` and `/icon.svg` get the proxy's `default-src 'none'` fallback; FastAPI's `/docs` is not exposed;
`GET /api/v1/legal` answers 200 with two 12-hex versions and `is_template: true`, and both
documents are served; signup (sending those versions as `accepted_terms_version` /
`accepted_privacy_version`) sets an `HttpOnly`, `Secure` cookie, login and `/auth/me` work with
it; a spoofed `X-Forwarded-For` does not escape the per-IP signup limit; a 3 MB JSON body to
`/api/v1/auth/login` is refused by the proxy (413) while a 3 MB upload to the import route
reaches the backend (`202` with a job id; the job then fails as `invalid_import`); a minimal
`export.xml` upload's job finishes `done` with counts; an unknown job id is a 404 and a job read
without a cookie a 401; no upload temp file is left in the imports volume; `migrate` exited 0; `jobs` is
running and ran the daily job at start; backend and frontend run as non-root; only the proxy
publishes ports; the proxy's root filesystem is read-only and `db` drops all capabilities but
the five it adds back; the same configuration with `APP_ENV=production` refuses to start (stub
LLM), as do a `REPLACE_ME` `JWT_SECRET` and `APP_ENV=production` without `RATE_LIMIT_PEPPER`
(the smoke env file itself generates a random pepper). Then it runs
`down -v` and deletes the temporary directory (`KEEP=1` leaves the stack up and prints the `down`
command). Output is `PASS`/`FAIL` lines and `SMOKE TEST PASSED`.

With `KEEP=1` the script also deletes every row of `rate_limit_events` in the smoke database after
the checks (it prints only the row count), because the signup-limit checks above use up this
client's per-IP signup bucket. A follow-up run against the kept stack, such as
`E2E_BASE_URL=https://localhost:18443 npx playwright test e2e/csp.spec.ts` from `frontend/`, can
then sign up. This only touches the throwaway smoke stack, never a real deployment.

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

## Database connections
Each API process (uvicorn worker) has two connection pools to Postgres:

| Pool | Size | Checkout timeout | Used for |
|---|---|---|---|
| Request pool (`app.db.session`, SQLAlchemy defaults) | 5 + 10 overflow = up to 15 | 30 s | one connection per request that touches the database, held for the request |
| Rate-limiter pool (`app.core.rate_limit.limiter_engine`) | `RATE_LIMIT_POOL_SIZE` 5 + `RATE_LIMIT_MAX_OVERFLOW` 5 = up to 10 | `RATE_LIMIT_POOL_TIMEOUT_SECONDS` 5 s | the limiter's short transactions (count, insert, advisory lock), milliseconds each |

The limiter never takes a connection from the request pool: a limited request already holds one
request connection, and if it needed a second from the same pool, a burst of concurrent limited
requests (one account firing parallel parses is enough) could leave every request holding one
connection and waiting for another until the pool timeout, stalling the worker. With its own
pool the limiter only ever waits for other limiter transactions, which are short. **Fail
closed:** when no limiter connection frees up within its timeout, the request is refused with
`503 rate_limit_unavailable` (`Retry-After: 5`), never let through uncounted; this applies to
login and signup as to every other limited route (docs/API.md "Rate limits").

Budget: `UVICORN_WORKERS x (15 + 10)` + `jobs` (up to 15 + 10, normally 2) + `migrate` (1, only
at start) must stay below Postgres `max_connections` (100 in the `postgres:16` image), with some
room for `psql` and backups. The default 2 workers use at most about 75. For more than 3
workers, raise `max_connections` (`command: ["postgres", "-c", "max_connections=200"]` on the
`db` service, plus memory) or put PgBouncer in front of Postgres; or lower
`RATE_LIMIT_POOL_SIZE`/`RATE_LIMIT_MAX_OVERFLOW`. A `rate_limit_unavailable` 503 in practice
means the limiter pool is too small for the traffic or Postgres is struggling.

## Body limits and timeouts
- `/api/v1/imports/apple-health`: 513 MiB (the backend's `IMPORT_MAX_UPLOAD_BYTES` default of
  512 MiB plus 1 MiB of multipart framing; Caddy's `MiB` is binary, its `MB` decimal), streamed to
  the backend without buffering, 15 minutes to the backend's answer. The backend still enforces
  its own cap (`413 import_too_large`).
- Every other `/api/*` route: `API_MAX_BODY` (2 MiB). A full 2000-item `/imports/batch` in compact
  JSON is well under 1 MB. 3 minutes to the backend's answer (parse calls can retry the model).
- Frontend: 1 MiB, 1 minute.
- Body read time: Caddy 2.11 has no per-route body-read timeout (`request_body` has no
  `read_timeout`), so `read_body` is set server-wide to 1 hour, sized for the import route (a
  513 MiB upload in an hour needs about 1.2 Mbit/s). Every other route buffers its whole small
  body in the proxy first (`request_buffers`, 2 MiB API / 1 MiB frontend), so a slow-body client
  never holds a backend connection; it only holds a proxy connection, at most an hour. Headers
  must arrive within 30 s (`read_header`).
- In production the Next.js import route handler and the `/api` rewrite are not used: the proxy
  sends `/api/*` straight to FastAPI.

## Security headers
Set by the proxy on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` (camera, geolocation,
payment, usb off; `microphone=(self)`: session dictation uses the browser's Web Speech API on our
own origin, and no other origin or frame may use the microphone), `Cross-Origin-Opener-Policy: same-origin`, HSTS when `HSTS=on`;
`Server` and `X-Powered-By` are removed.

**Content-Security-Policy.** Pages get their policy from the frontend, not from Caddy
(`frontend/src/proxy.ts`; frontend/README.md "Content-Security-Policy (hardening H4)"). Every page
response carries a fresh per-request nonce:

```
default-src 'self'; script-src 'self' 'nonce-<n>' 'strict-dynamic'; style-src 'self' 'nonce-<n>';
style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self';
manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self';
frame-ancestors 'none'
```

- No `'unsafe-inline'` for scripts or `<style>` elements; Next.js stamps the nonce on its
  bootstrap, flight-data and chunk scripts, and `'strict-dynamic'` extends trust to the chunks
  those scripts load.
- The one exception is `style-src-attr 'unsafe-inline'`: inline style *attributes* carry
  data-driven sizes (bar widths and heights). A nonce cannot cover an attribute, and a style
  attribute cannot run script.
- A nonce needs per-request rendering, so every page (the landing page included) is rendered
  dynamically; none is served as a prebuilt static HTML file.
- Caddy must not add its own policy to pages: a browser enforces every policy it receives, so a
  second, static policy would block the nonced scripts. The Caddyfile therefore sets only a
  fallback, `?Content-Security-Policy "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"`,
  which Caddy applies only when the upstream response has no policy: `/api` JSON responses,
  `/_next/static` files and file-like paths such as `/icon.svg` (the frontend's matcher skips them).

The smoke test checks that a page has exactly one policy, with a nonce and `'strict-dynamic'` and
no `'unsafe-inline'` in `script-src`; that the nonce differs between two requests; and that an
`/api` response and `/icon.svg` get the fallback. `frontend/e2e/csp.spec.ts` checks the pages in
a browser for violations.

## Backups
The only state worth backing up is the `pgdata` database (`caddy_data` holds the certificates
and ACME account; it can be regenerated, but keeping it avoids issuance rate limits).

Retention: **no copy older than 14 days** (docs/DATA_MODEL.md "Retention windows"); the app tells
athletes "Backup copies are removed within 14 days", so the schedule below deletes early on purpose. A dump holds everything in the
database at dump time, including accounts deleted since, until it expires; a restore re-applies
those deletions from the deletion ledger ("Restore" below), which is kept 35 days, longer than
any backup.

Prepare the directory once (owner root, nobody else can read it):

```bash
sudo install -d -m 700 -o root -g root /srv/backups
```

Nightly logical backup (root's crontab on the host). `umask 077` makes every file private; the
dump is written to a temporary name and renamed only when `pg_dump` succeeded, so a failed run
never leaves a truncated file that looks like a backup; `find -mtime +12` deletes a dump once it is 13 whole days old, so no host copy lives past 14 days
(`-mtime +N` only matches files older than N+1 whole days):

`deploy/backup.sh` does exactly this (and the optional encryption and off-host copy below when
`AGE_RECIPIENT` and `RCLONE_REMOTE` are set; it refuses `RCLONE_REMOTE` without `AGE_RECIPIENT`):

```cron
15 2 * * * AGE_RECIPIENT=age1...recipient... RCLONE_REMOTE=offsite:zamor-backups /srv/zamor/deploy/backup.sh >>/var/log/zamor-backup.log 2>&1
```

**Encrypt before the dump leaves the host, and keep a copy off the host.** With
[age](https://age-encryption.org) (public-key; only the recipient key lives on the host, the
private identity is kept offline by the people who hold the secrets):

```bash
# once, on an offline machine: age-keygen -o zamor-backup.key   (prints the public key age1...)
# nightly, after the dump (deploy/backup.sh does this when AGE_RECIPIENT / RCLONE_REMOTE are set):
age -r age1...recipient... -o "$f.age" "$f" && rclone copy "$f.age" offsite:zamor-backups/ && rm -f "$f.age"
# restore side: age -d -i zamor-backup.key -o zamor-YYYY-MM-DD.dump zamor-YYYY-MM-DD.dump.age
```

(`gpg --encrypt --recipient <key-id>` works the same way.) Give the off-host store a
13-day expiry (a bucket lifecycle rule; providers usually round up to the next midnight), so no
off-host copy outlives the 14 days the app promises.

Test a restore at least monthly, into a scratch container, never the live database:

```bash
docker run -d --name zamor-restore -e POSTGRES_PASSWORD=restore-test postgres:16.15-bookworm
docker exec -i zamor-restore sh -c 'until pg_isready -U postgres; do sleep 1; done; createdb -U postgres athleteos'
docker exec -i zamor-restore pg_restore -U postgres -d athleteos --no-owner < /srv/backups/zamor-YYYY-MM-DD.dump
docker exec zamor-restore psql -U postgres -d athleteos -c 'select version_num from alembic_version' -c 'select count(*) from users'
docker rm -f zamor-restore
```

## Restore
A restore must not bring back an account that was deleted after the dump was taken. Every
deletion writes the user's random id to the `account_deletions` ledger (no email, no name;
docs/DATA_MODEL.md "Operational: deletion ledger"), and `reapply-deletions` erases again every
listed account the restored database still holds. The ledger rows that matter are the ones
written **after** the dump, so they must come from the newest live database, not from the
dump. In order:

1. **Stop traffic** (the API, the scheduler and the proxy; keep `db`):
   `zc stop proxy backend jobs frontend`.
2. **Save the newest ledger** from the live database (skip only if the live database is lost;
   then the dump's own ledger is the newest there is, and deletions after it cannot be
   re-applied):

   ```bash
   zc exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only --table=public.account_deletions --inserts --on-conflict-do-nothing' > /srv/backups/zamor-ledger-$(date +%F-%H%M).sql
   ```

   `--inserts --on-conflict-do-nothing` makes the file safe to load into a database that
   already holds some of the same rows. If the live database predates migration 0014 there is
   no ledger yet and nothing to save.
3. **Restore** the dump into a fresh database (the live database is replaced):

   ```bash
   zc exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
   zc exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' < /srv/backups/zamor-YYYY-MM-DD.dump
   ```

4. **Run migrations** (a dump older than 0014 gets the ledger table here):
   `zc run --rm migrate`.
5. **Load the saved ledger**:
   `zc exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < /srv/backups/zamor-ledger-....sql`.
6. **Re-apply deletions**: `zc run --rm migrate python -m app.jobs.reapply_deletions --dry-run`
   (prints how many accounts would be erased), then without `--dry-run`. Idempotent; output and
   logs carry counts only (`make reapply-deletions` runs the same against a local database).
7. **Reopen**: `zc up -d`, then `curl -fsS https://<site>/api/v1/health` and a login.

Keep the saved ledger file as private as the backups (it is in `/srv/backups`, mode 700) and
delete it with them.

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
- Apple Health imports parse in a background task of the API process that received the upload
  (docs/ARCHITECTURE.md "Background work"), reading the file from the `imports_tmp` volume.
  Several backend containers on one host share that volume, so this holds; a second host needs
  a shared volume or a real job queue. A restart while an import is parsing loses that import:
  its job reads as `failed` (`import_failed`) after an hour and the athlete uploads again.
- The scheduler should stay one replica. A second one is safe (the job takes an advisory lock)
  but useless.
- Postgres is a single container with a local volume. For managed Postgres, drop the `db`
  service, point `DATABASE_URL` at it (edit the compose `environment`), and keep the backups and
  restore tests.

## What remains for humans
The engineering side ends here. Before real users: the pre-launch checklist in docs/PROGRESS.md
(production settings, counsel review of docs/SAFETY_AND_LANGUAGE.md and the privacy posture,
sport-scientist review of the knowledge base, safeguarding lead, the SMTP provider account and
sending-domain records, the final `legal/` texts, and, before `AI_ESTIMATE_POLICY=unmatched` or `always`
for real users, the three conditions in "AI load estimator"), plus
operations this repo cannot do: the domain and DNS, the host and its OS updates, firewall
(only 80/443 inbound; SSH restricted), off-host encrypted backup storage, uptime monitoring of
`/api/v1/health`, alerting on `jobs` failures (`status=failed` lines), and who holds the
secrets.
