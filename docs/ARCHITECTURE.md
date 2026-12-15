# Architecture

```
frontend/ (Next.js PWA)  --HTTPS/JSON-->  backend/app (FastAPI)
                                             |-- api/routes      thin handlers, authz
                                             |-- services/       business logic (Phase 1+)
                                             |-- parser/         text -> ParsedSession (LLM via LLMClient)
                                             |     estimator/    AI load estimator: second call, returns levels as data (ADR 0003; off by default)
                                             |-- load_engine/    pure deterministic math
                                             |-- knowledge/      loads + validates knowledge_base/*.yaml
                                             |-- safety/         language checker for AI text
                                             |-- db/             SQLAlchemy models, session (Phase 1)
                                             |-- jobs/           daily retention job + scheduler (python -m)
                                             |-- integrations/   provider adapters (WHOOP, Garmin), HTTP client, token cipher, fake providers
                                          PostgreSQL (docker compose locally)
```

## Data flow for a logged session
1. Athlete text -> `POST /sessions/parse` -> vocabulary pre-pass -> LLM (structured output against
   the `ParsedSession` JSON schema) -> Pydantic validation -> KB id check -> draft returned (not saved).
2. Athlete reviews/corrects -> `POST /sessions` -> saved with original text and `parse_run_id`.
3. Load engine computes estimates from the saved structure + current KB version (Phase 2).
   Only with `AI_ESTIMATE_POLICY=unmatched` or `always` (default `off`; ADR 0003): for an
   activity the knowledge base does not know, and under `always` for every activity with a
   stated quantity, the save schedules an AI estimate. For an activity the table knows the
   profile may only move levels by one; the table's dose and modifiers stay. After the response, a
   background task calls the estimator (`parser/estimator/`), the pure checks and merge in
   `load_engine/ai_profile.py` turn the answers into one profile, the profile is stored
   (`ai_activity_profiles`) and the engine recomputes the session from it. The athlete never
   waits for the provider, and every stored number is computed by the engine.
4. Aggregations (daily, weekly, EWMA, monotony) are computed from stored estimates. The weekly
   summary reads the 35 days before the week in full and older history as scalars only (the
   EWMA needs every logged day's session-RPE load; docs/API.md "GET /load/weekly", hardening H3).

## Wearable integrations (Phase 6)
A web app cannot read HealthKit or Health Connect: both are on-device stores that only a native
app may query. Phase 6 therefore has two entry points into the same storage
(`backend/app/services/imports.py`, docs/API.md "Imports"):

1. **Apple Health file import** (`POST /imports/apple-health`): the athlete exports from the
   Health app and uploads the zip or `export.xml`. The request body is streamed to a temporary
   file under a size cap (`app/core/uploads.py`), the zip member is streamed (never extracted),
   the XML is parsed streaming with defusedxml (`app/services/apple_health.py`), only workouts,
   resting HR, HRV (SDNN) and sleep from the last 180 days are kept, and the file is deleted in
   `finally`. Since launch final L4 the parse runs after a `202` in a background task and the
   client polls `GET /imports/jobs/{id}` ("Background work" below). One transaction per import;
   re-imports are idempotent. The request's database
   transaction is committed before the body is streamed, so a slow upload does not hold a
   pooled connection.

   **Upload path and proxies.** The backend enforces its own cap on every upload
   (`IMPORT_MAX_UPLOAD_BYTES`, checked against a declared `Content-Length` and against the
   bytes actually streamed; `413 import_too_large`), so it never relies on a proxy for that.
   The Next.js app keeps its default (small) body limit for every route; a dedicated streaming
   route handler for `POST /api/v1/imports/apple-health` forwards the body unbuffered. That
   handler exists for development and single-host deployments only. **Production
   requirement:** a reverse proxy routes `/api/*` straight to the backend (bypassing Next.js)
   and raises the request body limit (to `IMPORT_MAX_UPLOAD_BYTES` plus multipart overhead)
   **only** on `/api/v1/imports/apple-health`, keeping a small limit everywhere else, with
   request buffering off on that path so the body streams to the backend. The production stack does
   exactly this (`deploy/Caddyfile`: 513 MiB streamed on that path, 2 MiB on every other `/api`
   route; see "Deployment" below).
2. **Batch endpoint** (`POST /imports/batch`): the normalized contract (`ImportBatchIn`) for a
   future native companion app (for example a Capacitor shell) that reads HealthKit / Health
   Connect on the phone and posts what it read. Health Connect has no usable file export, so its
   data arrives only this way once the companion exists (pre-launch checklist: the app itself,
   App Store / Play review of health-data use).

Imported workouts never reach the load model on their own: the engine's matcher
(`load_engine/reconcile.py`) only suggests a link; the athlete links (optionally using the
device duration), adds the workout as a session (RPE required) or ignores it, and only those
confirmations change a session, through the normal session pipeline. Recovery metrics and the
response analyses are engine outputs (`load_engine/recovery.py`, `associations.py`) over stored
rows. Ask Zamor (`app/services/coach_qa.py`) builds a fact pack from engine outputs only
(`app/services/coach_facts.py`) and calls `app.parser.coach_qa.run_coach_qa`; only an audit row
without text is stored. All of it is owner-only: none of these tables has a sharing category.

## Provider integrations (WHOOP, Garmin)
Server-side connections to wearable providers (docs/INTEGRATIONS.md is the contract). The
athlete connects through OAuth (`/api/v1/connections/{provider}/start` -> the provider's
consent page -> `/callback`, state single-use and bound to the athlete); tokens are encrypted
with Fernet under `PROVIDER_TOKEN_KEY` and refreshed server-side under a row lock (WHOOP rotates
refresh tokens). Data arrives three ways, all into the Phase 6 tables through
`app.services.imports.store_import` with `source_app` = the provider: a bounded 30-day backfill
at connect, signed webhooks (`/api/v1/webhooks/whoop`, HMAC-SHA256, 5-minute window; the record
is then fetched with that user's own token) and a daily reconciliation pull (last 3 days). The
review flow is unchanged: nothing counts toward load until the athlete confirms a workout.

Layers: `app/integrations/` adapters only speak HTTP (`httpx2`, timeouts, bounded retries with
backoff on 429/5xx) and normalize records to the import types, keeping only the listed fields;
`app/services/connections.py` owns connections, tokens, sync windows, webhook routing and
disconnect; `app/api/routes/connections.py` validates and calls in. Every provider URL is a
setting; a provider is enabled only with its client credentials. Tests and the e2e run
against an in-process fake WHOOP (`app/integrations/fake_whoop.py`, an `httpx2.MockTransport`;
`INTEGRATIONS_FAKE=1` adds a local consent page, development and test only). Account deletion
revokes every connection at its provider before the erase transaction.

Garmin (J3, docs/INTEGRATIONS.md section 12) is push-based: OAuth 2.0 with PKCE (the verifier
encrypted in `oauth_states`), then Garmin posts notifications to
`/api/v1/webhooks/garmin/{GARMIN_WEBHOOK_PATH_SECRET}` (secret path, no signature): pushed
summaries are stored at once (`app/services/garmin_notifications.py`), ping `callbackURL`s are
fetched after the `200` in a background task, only on the configured Garmin API host over
https. Connect and sync request a backfill (delivered the same way); the daily job only
refreshes tokens and checks permissions. Fake: `app/integrations/fake_garmin.py`.

Recovery summaries, response analyses and Ask Zamor facts read one source app per metric,
chosen by the engine's `select_recovery_source` (`app/services/recovery.py`).

## Scheduled jobs (launch readiness R3)
One daily job, `python -m app.jobs.daily [--dry-run]` (`make jobs-daily`), runs every retention
and cleanup step, each in its own database session and transaction with its own error handling:
(1) scrub parse runs no session references after 30 days (this includes runs that never led to a
saved session), (2) prune `rate_limit_events`, (3) mark background Apple Health import jobs
(`import_jobs`) still `processing` an hour after they were accepted as `failed`
(`import_failed`), (4) delete upload temp files (`zamor-import-*.upload` directly in
`IMPORT_TMP_DIR`, regular files only, never following a symlink) older than one hour, which
includes the files of the jobs failed in step 3 and skips the upload of a job still `processing`
(`zamor-import-job_<id>.upload`), (5) turn Ask Zamor audit rows stuck `pending`
for over an hour into `unavailable`, (6) prune `job_runs` after 90 days, (7) prune the deletion
ledger (`account_deletions`) after 35 days, (8) prune expired provider OAuth states, (9) prune
emailed link tokens (`auth_tokens`) a day after they expire, (10) delete waitlist signups older
than `WAITLIST_RETENTION_DAYS` (180), (11) delete grant invitations never accepted (attached to an
account or not, so the owner learns nothing from it) 30 days after they ended (revoked, declined or past `ends_at`), (12) delete finished import jobs
after 30 days, (13) delete team invitations (`memberships` rows never accepted; Phase 7b) 30
days after they ended (declined, withdrawn or past their 14-day expiry), (14) the provider
reconciliation pull: the last 3 days for every `active`
connection of an enabled provider, each in its own session (a failing connection records its error code; three authorization failures
in a row set it to `error`), no network in a dry run. Windows: docs/DATA_MODEL.md "Retention
windows". A failing step is logged with its exception type only and the others still run; the
exit code is 1 when any step failed. Every step is idempotent. Each step logs one line and the
run one summary line (`status=... <step>=<count> ...`), counts only, never content.
`--dry-run` changes nothing and prints the counts a real run would affect.

A real run first takes a session-level Postgres advisory lock (`pg_try_advisory_lock` with a
two-key id, a key space separate from the rate limiter's one-key locks) on a dedicated
autocommit connection; if another run holds it, the run logs `status=skipped` and exits 0, so
two schedulers, or a scheduler and an operator, never overlap. It records itself in `job_runs`
(docs/DATA_MODEL.md "Operational: job runs"). SQLite (tests, local dev) has no cross-process
lock.

`python -m app.jobs.scheduler` (`make jobs-scheduler`) is the long-running process for a
deployment (the production compose service runs exactly this command, one replica): it
runs the daily job at `JOBS_DAILY_HOUR_UTC`:00 UTC (default 3) every day, sleeping in slices of
at most five minutes, and once at start when the latest `success` row in `job_runs` started 24
hours or more ago (or there is none, or it cannot be read). A failed or crashed run is logged and
the loop continues; SIGTERM/SIGINT stop it between runs. Running more than one scheduler is
safe (the lock), but one is enough.

After a backup restore, `python -m app.jobs.reapply_deletions` (`make reapply-deletions`) erases
again every account listed in the deletion ledger that the restored database still holds, with
the same erasure as a user-initiated deletion; idempotent, counts only in its output
(docs/DEPLOYMENT.md "Restore").

## Background work (launch final L4)
Single host, no queue: work that must not hold an HTTP request runs as a FastAPI background task
in the API process that received the request, after the response is sent, with its own database
session (`app.api.deps.background_db`), never the request's. Used for the Apple Health import
(`POST /imports/apple-health` answers `202` with a job id once the upload is on disk; the task
parses and stores it, records the outcome on its `import_jobs` row and deletes the file in
`finally`), the WHOOP sleep/recovery webhook resync and Garmin ping fetches, account emails, and
(2026-12-03, only with `AI_ESTIMATE_POLICY=unmatched` or `always`) the AI load estimator: routes that
write a session (the planned-session accept included) or recompute declare `RunsAiEstimates` (`app/api/ai_estimates.py`), which
queues one task per request that runs the athlete's scheduled estimates and recomputes the
sessions they belong to. A lost task leaves its row in flight; after
`ESTIMATOR_PENDING_TIMEOUT_SECONDS` it reads as not estimated and the next session write or
Recompute schedules it again.
Each task runs in the worker's thread pool (a sync function), catches and records its own
failures (ids and codes in logs only) and never retries. A worker restart or crash loses a
running task: the import job then reads as `failed` (`import_failed`) once it is an hour old
(`GET /imports/jobs/{id}` and the daily job's step 3), and its upload file is deleted by step 4.
More than one host would need a shared temp volume or a real queue (out of scope).

## Accounts: email, verification, legal acceptance (launch final)
`app.core.email` is the one provider-agnostic sender: SMTP with STARTTLS or implicit TLS in
production (`EMAIL_BACKEND=smtp`, refused otherwise), a console backend for development and the
staging smoke test (logs the template name and a hashed recipient only), an in-memory backend
for tests. Templates are plain text plus minimal HTML with no images or tracking.
`app.services.account_email` issues single-use link tokens (256-bit, only the SHA-256 stored in
`auth_tokens`, the token in the link's URL fragment) for email verification (24 h), password
reset (30 min) and email change (24 h); services return the messages and the route sends them
after the commit as a background task, so a mail-server failure never breaks a request (it is
logged by exception class). Unverified accounts can log training but cannot create grants or
guardian invites, redeem invites or connect WHOOP/Garmin (`VerifiedUser` / `VerifiedAthlete`
dependencies, `403 email_not_verified`). Display names go through a deterministic
contact-detail filter (`app.core.contact_filter`). The privacy notice and terms are Markdown
files (`legal/`, `app.core.legal`) read once at startup, versioned by content hash; signup must
accept the current versions, and production refuses to start while either is still the
template. Support requests use the operator CLI `python -m app.cli` (export, delete, resend
verification, account status; counts only in its output; docs/DEPLOYMENT.md "Support
requests").

## Deployment (launch readiness R5)
`docker-compose.prod.yml` (details: docs/DEPLOYMENT.md): a Caddy reverse proxy (`deploy/Caddyfile`,
the only published ports, automatic HTTPS) routes `/api/*` straight to FastAPI and everything
else to the Next.js standalone server; a one-shot `migrate` service (`alembic upgrade head`) must
exit 0 before `backend` and `jobs` (the scheduler, one replica) start; Postgres sits on an
internal network with no published port. Backend, migrate and jobs share one image
(`backend/Dockerfile`: locked runtime dependencies only, non-root, read-only filesystem, uvicorn
with `--no-proxy-headers` so only the app interprets `X-Forwarded-For`). Caddy trusts no upstream
proxy and so replaces any client-supplied `X-Forwarded-For` with the peer address; the backend's
`TRUSTED_PROXY_IPS` is the proxy's fixed address on a fixed-subnet compose network. Settings
validation refuses to start a deployed environment (`APP_ENV=production`, or `staging`, which
exists only for the local smoke test `deploy/smoke.sh` and additionally allows the stub LLM)
with unsafe values (`app/core/config.py`, docs/DEPLOYMENT.md "Configuration").

## Boundaries (enforced by review)
- `load_engine/` imports only `schemas/` and `knowledge/models`. No DB, no HTTP, no LLM, no clock.
- `parser/` never computes load and never writes to the DB; it returns data. This includes
  `parser/estimator/` (ADR 0003): it returns the model's answers and the profile merged from
  them as data. The checks, the merge, the confidence and every load value are computed in
  `load_engine/ai_profile.py` and `load_engine/regional.py`, which receive those answers as
  plain data and call no model. Storage and scheduling are in `services/ai_estimates.py`.
  The estimator's own numbers are compared with the engine's and never stored as an estimate.
- Route handlers do not contain business logic.
- The browser never talks to the LLM provider.

## Key choices
| Area | Choice | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 | Typed contracts, generated OpenAPI for the frontend |
| Packaging | uv with lockfile | Reproducible installs |
| DB | PostgreSQL + SQLAlchemy 2 + Alembic | Relational core; JSONB for flexible payloads |
| Tests | pytest; SQLite in-memory for unit/API; Postgres via `make test-db` | Fast `make check` with real-DB coverage available |
| LLM | Anthropic API behind `LLMClient`; model ids from env | Swappable, testable with a fake |
| Frontend | Next.js App Router, TypeScript strict, Tailwind, Playwright | Mobile-first PWA with one codebase |
| Quality gates | ruff, mypy strict, pytest, ESLint, tsc, Vitest, Playwright | `make check` = definition of done |

## Model routing (parser)
Default `PARSER_MODEL` (fast, cheap) for routine logs; retry or low-confidence cases may escalate to
`PARSER_FALLBACK_MODEL`. Both are configurable in `.env`; never hard-coded.

The AI load estimator has its own model setting (`ESTIMATOR_MODEL`, one model for every
estimate, no fallback model) and its own client (`app/parser/estimator/client.py`: structured
output through `output_config.format`, no tools). The parser call is not changed by it
(docs/PARSER_CONTRACT.md "Estimator contract").

**Prompt caching (2026-12-01).** Every model call (`app/parser/client.py`,
`cached_system_blocks`) marks the fixed part of its prompt as a cache breakpoint: for the parser
that is the tool schema plus the rules, up to the "## Athlete context" heading (about 5,600
tokens of the roughly 8,800 sent per parse); the athlete's context and their sports' knowledge-
base slice follow uncached. A request within 5 minutes of another reads that prefix at a tenth
of the input price. The narrative and Ask Zamor prompts are fixed as a whole and marked too, but
are shorter than Haiku 4.5's 4,096-token cache minimum, so they only cache on a model with a
lower minimum. Each call logs `llm_usage` with token counts (`cache_read`, `cache_write`), never
text. Moving the knowledge-base slice ahead of the athlete context would let it cache as well,
but changes the prompt and needs the parser eval rerun.

## Security baseline
Server-side authorization on every query (filter by owner), argon2id password hashing, httpOnly
cookies, CORS allowlist from settings, no PII in logs (log ids, not text), secrets only via env.
Rate limiting (launch readiness R1, `app.core.rate_limit`): every limiter (login and the
account-deletion password, signup, waitlist, guardian redeem, export, file and batch imports,
session parse, the weekly-narrative budgets, grant and (Phase 7b) team invitations) counts rows in one Postgres table,
`rate_limit_events`, so limits hold across API processes and restarts; Ask Zamor counts its own
audit rows in the database. A limiter works in its own short transaction on its own small
connection pool (one per API process, `RATE_LIMIT_POOL_SIZE`/`RATE_LIMIT_MAX_OVERFLOW`, never the
request's pool, so a request holding its one connection never waits for a second one from the
same pool), serialised per bucket with `pg_advisory_xact_lock`; a counted attempt commits even if
the request then fails. When no limiter connection frees up within
`RATE_LIMIT_POOL_TIMEOUT_SECONDS` the request is refused, `503 rate_limit_unavailable` (fail
closed). Buckets are HMAC-SHA256 of scope and key with a
server pepper (`RATE_LIMIT_PEPPER`, else derived from `JWT_SECRET`): no raw email or IP is
stored. Rows are pruned after the longest window by the daily job. SQLite (tests, local dev)
uses a process-wide lock instead of the advisory lock and the request's own bind (the in-memory
pool has one connection), so the Postgres tests (`make test-db`) are the guard for pool
behaviour. Limits and errors: docs/API.md "Rate
limits".
Per-IP limits key on the client IP when it is known. The backend believes
`X-Forwarded-For` only from peers listed in `TRUSTED_PROXY_IPS`, and then uses its rightmost entry
(the one that proxy appended); an unknown IP falls back to the per-email limit alone. The Next.js
rewrite does not append to `X-Forwarded-For` (it passes a client-supplied header through
unchanged), so list its address only when an appending reverse proxy sits in front of it.
Production uses the Caddy proxy in "Deployment" above, and a deployed environment with an
empty list refuses to start. Database engines
are created with `hide_parameters=True`, so SQL errors never carry athlete text, emails or hashes
into logs.
