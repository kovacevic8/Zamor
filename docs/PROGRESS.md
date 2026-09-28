# Progress

The orchestrator updates this file at the end of every task and phase.

## Status
| Phase | Status | Branch | Notes |
|---|---|---|---|
| 0 — Starter | ✅ complete | main | Schemas, KB v0.1.0, load engine core, safety checker, gold set (12), 83 tests passing |
| 1 — Conversational logger | ⏳ not started | | |
| 2 — Load intelligence | ⏳ not started | | |
| 3 — Memory & self-report | ⏳ not started | | |
| 4 — Tennis depth | ⏳ not started | | |
| 5 — Coach, guardian, planning | ⏳ not started | | |
| 6 — Integrations & twin | ⏳ not started | | |

## Decisions
- 2026-09-28 (Phase 1, product owner): `DELETE /api/v1/sessions/{id}` hard-deletes the session,
  its activities and corrections, and **scrubs** the linked `parse_runs` row (`input_text`,
  `raw_output`, `errors` set to null, `scrubbed_at` set); only non-identifying metadata is kept
  (model, prompt_version, kb_version, status, latency_ms, attempts). Test proves the text is gone.
- 2026-09-28 (Phase 1, product owner): JWT access token, 7-day expiry (`JWT_EXPIRE_MINUTES`),
  plus `users.token_version` embedded in the token and checked on every request. Password change
  and `POST /api/v1/auth/logout-all` increment it (invalidating every other device).
- 2026-09-28 (Phase 1, product owner): `JWT_SECRET` comes from `.env`; the app refuses to start
  when `APP_ENV=production` and the secret is missing or the dev default. Tests use a fixed
  test secret.
- 2026-09-28 (Phase 1, T1, easy to reverse): `sessions.source` is `reported` for every Phase 1
  session (activities keep their own `source`); `ParsedSession.clarification` is accepted on save
  but never stored; a `503 parser_unavailable` (no key / provider failed before any output)
  writes no `parse_runs` row, every completed parse (success or failure) writes one.
- 2026-09-28 (Phase 1, orchestrator, easy to reverse): synchronous SQLAlchemy 2 + psycopg 3;
  SQLite in-memory for unit/API tests; `DB_AUTO_CREATE` for SQLite local dev / e2e;
  `LLM_PROVIDER=stub` deterministic client for local dev and Playwright; in-memory login rate
  limiter; business errors as `{"detail": {"code", "message"}}`; limit/offset pagination;
  Next.js rewrite `/api/*` -> backend so cookies are same-origin; `session_date` defaults to
  today in the athlete's timezone; `is_minor` computed at signup and stored.
- 2026-09: Deterministic load engine separated from LLM parsing (ADR 0001).
- 2026-09: Tests use SQLite in-memory for unit/API tests; Postgres-specific behavior is covered by
  `make test-db` (added in Phase 1) against docker compose Postgres (ADR 0002).

## Known limitations
- All knowledge-base weights are unvalidated expert estimates (KB v0.1.0).
- `load_kg` does not yet influence regional weights (no 1RM / bodyweight normalization).
- Phase 1 login rate limiter is in-memory (per process). It resets on restart and is not shared
  across workers; replace with a shared store before multi-instance deployment.

## Open questions for the product owner
- Auth provider: in-house (Phase 1 default) vs. a hosted provider (Clerk, Auth0, Supabase) later?
- Which academy / college program will be the first validation cohort?

## Phase 1 — plan (2026-09-28)

Branch `phase-1`. Orchestrator runs `make check` after every task and commits when green.
Agents never edit the same files in the same step. Interfaces below are fixed before code so
independent tasks can run in parallel.

### Fixed interfaces (contracts)
- **Parser -> API** (`backend/app/parser/service.py`, owned by parser-engineer):
  `parse_session(text, athlete_context, client, kb) -> ParseOutcome` where
  `ParseOutcome.result: ParsedSession | ParseFailure`, `ParseOutcome.attempts: list[ParseAttempt]`
  (`raw_output`, `errors`, `latency_ms`, `model`), `prompt_version`, `kb_version`.
  `AthleteContext` (`backend/app/parser/context.py`): `primary_sport`, `handedness`, `today`,
  `timezone`, `vocabulary` (empty list in Phase 1). `ParsedSession`/`ParseFailure` are unchanged.
- **LLM clients** (`backend/app/parser/client.py`): `AnthropicClient(api_key, model,
  fallback_model, timeout_s)` and `StubLLMClient()` (deterministic, no network, for local dev and
  Playwright). The API picks one from `Settings.llm_provider` (`anthropic` | `stub`).
- **HTTP API**: documented in `docs/API.md` (written in T1 before endpoints exist).
- **DB tables**: exactly `docs/DATA_MODEL.md` Phase 1; `activities` columns mirror `ParsedActivity`.

### Tasks
| # | Task | Owner | Files in scope | ACs | Depends on | Parallel with |
|---|---|---|---|---|---|---|
| T1 | Contracts + deps: add all Phase 1 backend deps (sqlalchemy, alembic, psycopg, argon2-cffi, pyjwt, anthropic), new settings (`jwt_secret`, `jwt_expire_minutes`, `cookie_secure`, `llm_provider`, rate-limit values, `db_auto_create`), API DTO schemas, `docs/API.md`, `docs/DATA_MODEL.md` touch-ups | backend-engineer | `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/core/config.py`, `backend/app/schemas/auth.py`, `backend/app/schemas/session.py`, `docs/API.md`, `docs/DATA_MODEL.md` | (enables all) | — | — |
| T2 | Parser: prompt (`PROMPT_VERSION`), `<athlete_log>` delimiters, tool-use against `ParsedSession` schema, one retry with validation errors, KB id constraint, safety scrub of `notes`/assumptions/clarification, `AnthropicClient`, `StubLLMClient`, `eval_runner.py`, gold set >= 30 cases, `docs/PARSER_CONTRACT.md` update | parser-engineer | `backend/app/parser/**`, `evals/parser/**`, `backend/tests/test_parser_*.py`, `docs/PARSER_CONTRACT.md` | AC1.4–AC1.8 | T1 | T3a, T4a |
| T3a | Persistence + auth + session CRUD (no parse endpoint yet): SQLAlchemy models, Alembic (reversible), `get_db`, argon2id, JWT cookie, login rate limit, under-13 block / `is_minor`, `POST/GET/GET{id}/PATCH/DELETE` sessions, corrections rows, `make test-db` + `postgres`-marked migration test | backend-engineer | `backend/app/db/**`, `backend/alembic/**`, `backend/alembic.ini`, `backend/app/api/**`, `backend/app/services/**`, `backend/app/core/security.py`, `backend/app/core/rate_limit.py`, `backend/app/main.py`, `backend/tests/conftest.py`, `backend/tests/test_auth.py`, `backend/tests/test_sessions_api.py`, `backend/tests/test_migrations.py`, `Makefile` (test-db) | AC1.1–AC1.3, AC1.9 | T1 | T2, T4a |
| T3b | Parse endpoint: `POST /api/v1/sessions/parse` wiring parser -> `parse_runs` row -> draft response; `parse_run_id` ownership check on save; LLM client dependency | backend-engineer | `backend/app/api/routes/sessions.py`, `backend/app/api/deps.py`, `backend/app/services/parse.py`, `backend/tests/test_sessions_api.py` | AC1.3 (parse), AC1.4 (via API) | T2, T3a | T4a |
| T4a | Frontend scaffold: create-next-app, Tailwind, Vitest, Playwright, ESLint, `tsc`, PWA manifest, Next rewrite `/api/*` -> backend, layout/nav, shared UI primitives, auth screens (unwired form components + unit tests) | frontend-engineer | `frontend/**` | AC1.10 (setup) | T1 (API doc) | T2, T3a |
| T4b | Frontend screens wired: generated API types (`gen:api`), typed client, Sign up / Log in, Today (textarea + Web Speech mic), Session Review (cards, chips, confidence badge, assumptions, clarification options, inline edit), History, Session detail with corrections; Playwright e2e at 375px (backend with `LLM_PROVIDER=stub` + SQLite) | frontend-engineer | `frontend/**` | AC1.10, AC1.11 | T3b, T4a | T5a |
| T5a | Backend edge-case tests: authz matrix per endpoint, password never logged/returned, DOB boundaries (13th birthday today, 18th birthday), correction before/after types, pagination bounds, rate-limit reset, parse failure persisted | test-engineer | `backend/tests/**` (+ `evals/parser/gold.jsonl` additions only) | AC1.1–AC1.9 | T3b | T4b |
| T5b | Frontend unit-test gaps (confidence badge thresholds, clarification options, edit form validation) | test-engineer | `frontend/**/*.test.tsx` | AC1.10 | T4b | — |
| T6 | Review: code-reviewer (full diff `main...HEAD`) and safety-reviewer (signup copy, under-13 message, prompt, review-screen copy, cookies/minors). Fix Must-fix items via owning agents, re-run `make check`, repeat until APPROVE (max 3 rounds) | code-reviewer, safety-reviewer | read-only | all | T5a, T5b | reviewers run in parallel |
| T7 | Record AC evidence in `docs/PROGRESS.md`, decisions, limitations, final commit | orchestrator | `docs/PROGRESS.md` | all | T6 | — |

Not used in Phase 1: `load-engine-engineer` (no load in UI, AC1.11), `knowledge-curator`
(only if gold-set expansion needs a KB entry; gold cases otherwise use existing ids or null).

### Pending steps (Phase 1 is not complete until these pass)
- [ ] `make db-up` then `make test-db` (Postgres migration up/down + Postgres-specific tests).
      Docker Desktop is being installed by the product owner; the orchestrator runs both once told.

Confirmed decisions are recorded under "Decisions" above.
