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
- 2026-09: Deterministic load engine separated from LLM parsing (ADR 0001).
- 2026-09: Tests use SQLite in-memory for unit/API tests; Postgres-specific behavior is covered by
  `make test-db` (added in Phase 1) against docker compose Postgres (ADR 0002).

## Known limitations
- All knowledge-base weights are unvalidated expert estimates (KB v0.1.0).
- `load_kg` does not yet influence regional weights (no 1RM / bodyweight normalization).

## Open questions for the product owner
- Auth provider: in-house (Phase 1 default) vs. a hosted provider (Clerk, Auth0, Supabase) later?
- Which academy / college program will be the first validation cohort?
