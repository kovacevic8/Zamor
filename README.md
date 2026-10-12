# AthleteOS

AI-native athlete intelligence: describe your training in plain language; get structured sessions,
explainable body-region load estimates, and a long-term athlete memory. First sport: tennis.

## Quick start
Requirements: [uv](https://docs.astral.sh/uv/), Node.js 20+, Docker (for Postgres), Claude Code.

```bash
cp .env.example .env        # add your ANTHROPIC_API_KEY (needed from Phase 1)
make setup                  # install backend deps
make check                  # should print "All checks passed."
make dev                    # API at http://localhost:8000/docs
```

## Deployment
Production runs as one Docker Compose stack (Caddy proxy, Next.js, FastAPI, migrations, jobs,
Postgres): see [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). `make prod-smoke` builds and checks it
locally with throwaway secrets.

## Building with Claude Code
1. Open this folder in Claude Code (`claude` from the repo root) and accept the workspace-trust prompt
   (required for the project hook and agents).
2. Paste the prompt from `KICKOFF_PROMPT.md`.
3. Each later phase: `/build-phase 2`, `/build-phase 3`, ...

Useful commands inside Claude Code: `/verify`, `/review-changes`, `/add-kb-activity <drill>`.
If a slash command doesn't run, say "Follow .claude/skills/<name>/SKILL.md" instead.

## Map
| Path | What |
|---|---|
| `CLAUDE.md` | Rules and workflow Claude Code follows |
| `.claude/agents/` | 8 subagents (6 builders, 2 read-only reviewers) |
| `.claude/skills/` | Slash-command workflows |
| `docs/` | Roadmap, progress, architecture, data model, parser contract, load model, safety |
| `backend/` | FastAPI app, load engine, knowledge base, tests |
| `evals/parser/` | Gold set for parser accuracy |
| `frontend/` | Next.js app (scaffolded in Phase 1) |

## Important
Knowledge-base weights (v0.1.0) are unvalidated expert estimates. Have a qualified sport scientist
review them before any load feature reaches real athletes, and have counsel review
`docs/SAFETY_AND_LANGUAGE.md` before launch.
