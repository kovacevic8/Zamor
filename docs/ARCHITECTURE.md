# Architecture

```
frontend/ (Next.js PWA)  --HTTPS/JSON-->  backend/app (FastAPI)
                                             |-- api/routes      thin handlers, authz
                                             |-- services/       business logic (Phase 1+)
                                             |-- parser/         text -> ParsedSession (LLM via LLMClient)
                                             |-- load_engine/    pure deterministic math
                                             |-- knowledge/      loads + validates knowledge_base/*.yaml
                                             |-- safety/         language checker for AI text
                                             |-- db/             SQLAlchemy models, session (Phase 1)
                                          PostgreSQL (docker compose locally)
```

## Data flow for a logged session
1. Athlete text -> `POST /sessions/parse` -> vocabulary pre-pass -> LLM (structured output against
   the `ParsedSession` JSON schema) -> Pydantic validation -> KB id check -> draft returned (not saved).
2. Athlete reviews/corrects -> `POST /sessions` -> saved with original text and `parse_run_id`.
3. Load engine computes estimates from the saved structure + current KB version (Phase 2).
4. Aggregations (daily, weekly, EWMA, monotony) are computed from stored estimates.

## Wearable integrations (Phase 6)
A web app cannot read HealthKit or Health Connect: both are on-device stores that only a native
app may query. Phase 6 therefore has two entry points into the same storage
(`backend/app/services/imports.py`, docs/API.md "Imports"):

1. **Apple Health file import** (`POST /imports/apple-health`): the athlete exports from the
   Health app and uploads the zip or `export.xml`. The request body is streamed to a temporary
   file under a size cap (`app/core/uploads.py`), the zip member is streamed (never extracted),
   the XML is parsed streaming with defusedxml (`app/services/apple_health.py`), only workouts,
   resting HR, HRV (SDNN) and sleep from the last 180 days are kept, and the file is deleted in
   `finally`. One transaction per import; re-imports are idempotent. The request's database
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
   request buffering off on that path so the body streams to the backend.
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

## Boundaries (enforced by review)
- `load_engine/` imports only `schemas/` and `knowledge/models`. No DB, no HTTP, no LLM, no clock.
- `parser/` never computes load and never writes to the DB; it returns data.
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

## Security baseline
Server-side authorization on every query (filter by owner), argon2id password hashing, httpOnly
cookies, CORS allowlist from settings, no PII in logs (log ids, not text), secrets only via env.
Rate limiting (launch readiness R1, `app.core.rate_limit`): every limiter (login and the
account-deletion password, signup, waitlist, guardian redeem, export, file and batch imports,
session parse, the weekly-narrative budgets) counts rows in one Postgres table,
`rate_limit_events`, so limits hold across API processes and restarts; Ask Zamor counts its own
audit rows in the database. A limiter works in its own short transaction on a separate pooled
connection (never the request's), serialised per bucket with `pg_advisory_xact_lock`; a counted
attempt commits even if the request then fails. Buckets are HMAC-SHA256 of scope and key with a
server pepper (`RATE_LIMIT_PEPPER`, else derived from `JWT_SECRET`): no raw email or IP is
stored. Rows are pruned after the longest window by the daily job. SQLite (tests, local dev)
uses a process-wide lock instead of the advisory lock. Limits and errors: docs/API.md "Rate
limits".
Per-IP limits key on the client IP when it is known. The backend believes
`X-Forwarded-For` only from peers listed in `TRUSTED_PROXY_IPS`, and then uses its rightmost entry
(the one that proxy appended); an unknown IP falls back to the per-email limit alone. The Next.js
rewrite does not append to `X-Forwarded-For` (it passes a client-supplied header through
unchanged), so list its address only when an appending reverse proxy sits in front of it;
otherwise leave the list empty and put such a proxy in place before production. Database engines
are created with `hide_parameters=True`, so SQL errors never carry athlete text, emails or hashes
into logs.
