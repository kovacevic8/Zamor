# AthleteOS — Instructions for Claude Code

AthleteOS is an AI-native athlete intelligence platform. Athletes describe training in plain
language; the system turns it into structured sessions, body-region load estimates, and weekly
load intelligence, and grows into a long-term "digital twin". First sport: **tennis**.

Read these before doing any work (they are the source of truth, in this order):
1. `docs/ROADMAP.md` — phases, scope, and acceptance criteria. **Only build the current phase.**
2. `docs/PROGRESS.md` — what is done, what is in progress, open questions.
3. `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/PARSER_CONTRACT.md`, `docs/LOAD_MODEL.md`
4. `docs/SAFETY_AND_LANGUAGE.md` — non-negotiable product-safety rules.

## Non-negotiable rules

1. **Every stored load number is computed or checked by code.** The parser LLM only turns text
   into a `ParsedSession` (`backend/app/schemas/parsed_session.py`). Session-RPE load, EWMA,
   monotony and strain come only from the deterministic `backend/app/load_engine/` package. Since
   the owner's decision of 2026-12-03 (ADR 0003, `docs/research/ai-load-rules-proposal.md`
   section 10) an AI estimator may return anchored involvement levels, and its own numbers, for
   body regions; the engine recomputes every number from the model's stated inputs and stores
   the checked value with source `ai_estimated`. A raw model number is never stored as an estimate.
2. **No medical or diagnostic claims.** Never write copy or prompts that diagnose, predict injury,
   or promise prevention. Use "estimated", "associated with", "worth reviewing". The checker in
   `backend/app/safety/language.py` must pass on all user-facing AI text.
3. **Every estimate carries confidence and a source** (`reported`, `wearable`, `video`,
   `ai_estimated`). Never drop these fields.
4. **Knowledge base changes are versioned.** Any edit under `backend/knowledge_base/` must bump
   `version.yaml` and add a line to `backend/knowledge_base/CHANGELOG.md`.
5. **Contracts before code.** If you need to change a schema in `backend/app/schemas/` or a
   documented API, update the matching doc in `docs/` in the same change, and say so in your report.
6. **Tests are the definition of done.** Nothing is "done" until `make check` passes.
   Never delete, skip, or weaken a test to make it pass. If a test is wrong, explain why and fix it.
7. **No secrets in the repo.** Use `.env` (git-ignored). Never print or commit keys.
8. **Minors are users.** Default all sharing to private; never add features that expose a
   minor's data to adults without a guardian-controlled permission.

## Commands

```bash
make setup       # install backend deps (uv) — frontend deps once frontend exists
make test        # backend pytest
make lint        # ruff check + ruff format --check
make typecheck   # mypy (strict) on backend/app
make check       # lint + typecheck + test (+ frontend checks once they exist) — must pass before "done"
make db-up       # start local Postgres via docker compose
make dev         # run the API at http://localhost:8000
```

Backend: Python 3.12, uv, FastAPI, Pydantic v2, pytest, ruff, mypy (strict).
Frontend (from Phase 1): Next.js (App Router) + TypeScript + Tailwind, mobile-first PWA. See `frontend/README.md`.

## How to work: orchestrator + subagents

The main session is the **orchestrator**. It plans, delegates, integrates, and verifies. Subagents
in `.claude/agents/` do focused work in their own context and report back. Subagents cannot see
this conversation, so every delegation message must include: the goal, the exact files/dirs in
scope, the relevant acceptance criteria copied from `docs/ROADMAP.md`, and what to report back.

| Agent | Owns | Use for |
|---|---|---|
| `backend-engineer` | `backend/app/api`, `backend/app/core`, DB models, migrations | API endpoints, persistence, auth, permissions |
| `parser-engineer` | `backend/app/parser`, `evals/parser` | LLM prompt, structured output, validation, clarification, vocabulary |
| `load-engine-engineer` | `backend/app/load_engine` | Deterministic load math and regional exposure |
| `knowledge-curator` | `backend/knowledge_base` | Activities, movement patterns, region mappings, versioning |
| `frontend-engineer` | `frontend/` | UI screens, API client, mobile-first UX |
| `test-engineer` | `backend/tests`, frontend tests | Test coverage, edge cases, regression fixtures |
| `code-reviewer` | read-only | Review every completed change before it is marked done |
| `safety-reviewer` | read-only | Review any user-facing text, AI prompt, data-sharing or permissions change |

Standard loop for each roadmap task:
1. Plan: restate the task and acceptance criteria; list files each agent will touch. Agents must
   not edit files owned by another agent in the same step (avoids conflicting edits).
2. Delegate implementation to the owning agent(s). Independent work may run in parallel.
3. Delegate tests to `test-engineer` (or have the implementing agent write them, then have
   `test-engineer` add edge cases).
4. Run `make check` yourself. Fix or re-delegate until green.
5. Delegate review to `code-reviewer` (and `safety-reviewer` when relevant). Address every
   "must fix" item, re-run `make check`.
6. Update `docs/PROGRESS.md`. Commit with a clear message (`feat(load-engine): ...`).

Use `/build-phase <n>` to run this loop for a whole phase, `/verify` to run all checks, `/review-changes`
for a review pass, and `/add-kb-activity <description>` to add a knowledge-base entry.

## When uncertain

If a requirement is ambiguous and the choice is hard to reverse (schema shape, public API, data
retention, anything safety-related), stop and ask the user. If it is easy to reverse, make the
simplest choice, record it in `docs/PROGRESS.md` under "Decisions", and continue.
