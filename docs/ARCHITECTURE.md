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
Login rate limiting keys on the email and, when known, the client IP. The backend believes
`X-Forwarded-For` only from peers listed in `TRUSTED_PROXY_IPS`, and then uses its rightmost entry
(the one that proxy appended); an unknown IP falls back to the per-email limit alone. The Next.js
rewrite does not append to `X-Forwarded-For` (it passes a client-supplied header through
unchanged), so list its address only when an appending reverse proxy sits in front of it;
otherwise leave the list empty and put such a proxy in place before production. Database engines
are created with `hide_parameters=True`, so SQL errors never carry athlete text, emails or hashes
into logs.
