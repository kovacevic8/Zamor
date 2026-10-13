# AthleteOS task runner. `make check` is the definition of done.
.PHONY: setup test lint format typecheck check dev db-up db-down frontend-check eval-parser eval-coach e2e test-db scrub-parse-runs jobs-daily jobs-scheduler reapply-deletions prod-config prod-smoke account-export account-delete account-resend account-status

BACKEND := cd backend &&
HAS_FRONTEND := $(wildcard frontend/package.json)

setup:
	$(BACKEND) uv sync
ifneq ($(HAS_FRONTEND),)
	cd frontend && npm install
endif

test:
	$(BACKEND) uv run pytest

lint:
	$(BACKEND) uv run ruff check . && uv run ruff format --check .

format:
	$(BACKEND) uv run ruff format . && uv run ruff check --fix .

typecheck:
	$(BACKEND) uv run mypy

frontend-check:
ifneq ($(HAS_FRONTEND),)
	cd frontend && npm run lint && npm run typecheck && npm run test && npm run build
else
	@echo "frontend not scaffolded yet (Phase 1) - skipping"
endif

check: lint typecheck test frontend-check
	@echo "All checks passed."

dev:
	$(BACKEND) uv run uvicorn app.main:app --reload --port 8000

db-up:
	docker compose up -d db

db-down:
	docker compose down

eval-parser:
	@test -f backend/app/parser/eval_runner.py || (echo "eval runner is built in Phase 1" && exit 1)
	$(BACKEND) uv run python -m app.parser.eval_runner ../evals/parser/gold.jsonl

# Ask Zamor eval (AC6.4). Live: uses the configured Anthropic client and key from settings
# (.env), costs tokens, not part of `make check`. Pass flags with COACH_EVAL_ARGS, e.g.
# `make eval-coach COACH_EVAL_ARGS="--json /tmp/coach.json"` or `COACH_EVAL_ARGS=--stub`.
eval-coach:
	$(BACKEND) uv run python -m app.parser.coach_qa.eval_runner ../evals/coach_qa/cases.jsonl $(COACH_EVAL_ARGS)

e2e:
	cd frontend && npm run test:e2e

test-db:
	$(BACKEND) DATABASE_URL=postgresql+psycopg://athleteos:athleteos@localhost:5432/athleteos uv run pytest -m postgres

# Scrub stale, unlinked parse runs (docs/DATA_MODEL.md "Deletion and retention").
# Pass flags with SCRUB_ARGS, e.g. `make scrub-parse-runs SCRUB_ARGS="--dry-run --days 45"`.
scrub-parse-runs:
	$(BACKEND) uv run python -m app.jobs.scrub_parse_runs $(SCRUB_ARGS)

# The daily retention and cleanup job (docs/ARCHITECTURE.md "Scheduled jobs"): parse-run scrub,
# rate-limit pruning, stuck import jobs and stale upload temp files, stuck Ask Zamor reservations,
# old waitlist rows, ended unattached grant invitations, finished import jobs, provider pulls.
# Exit code 1 if any step failed. Pass flags with JOBS_ARGS, e.g. `make jobs-daily JOBS_ARGS=--dry-run`.
jobs-daily:
	$(BACKEND) uv run python -m app.jobs.daily $(JOBS_ARGS)

# After restoring a backup (docs/DEPLOYMENT.md "Restore"): erase again every account in the
# deletion ledger (`account_deletions`) that the restored database still holds. Idempotent; prints
# counts only. Pass flags with REAPPLY_ARGS, e.g. `make reapply-deletions REAPPLY_ARGS=--dry-run`.
reapply-deletions:
	$(BACKEND) uv run python -m app.jobs.reapply_deletions $(REAPPLY_ARGS)

# Operator commands for support requests (docs/DEPLOYMENT.md "Support requests"). Output is counts
# and flags only. EMAIL is required; account-export also needs OUT (written with mode 0600) and
# takes FORMAT=json|csv (default json); account-delete is irreversible and needs CONFIRM=yes.
account-export:
	@test -n "$(EMAIL)" && test -n "$(OUT)" || (echo "usage: make account-export EMAIL=... OUT=... [FORMAT=csv]" && exit 2)
	$(BACKEND) uv run python -m app.cli export-account --email "$(EMAIL)" --format "$(or $(FORMAT),json)" --out "$(abspath $(OUT))"

account-delete:
	@test -n "$(EMAIL)" && test "$(CONFIRM)" = "yes" || (echo "usage: make account-delete EMAIL=... CONFIRM=yes (irreversible)" && exit 2)
	$(BACKEND) uv run python -m app.cli delete-account --email "$(EMAIL)" --confirm

account-resend:
	@test -n "$(EMAIL)" || (echo "usage: make account-resend EMAIL=..." && exit 2)
	$(BACKEND) uv run python -m app.cli resend-verification --email "$(EMAIL)"

account-status:
	@test -n "$(EMAIL)" || (echo "usage: make account-status EMAIL=..." && exit 2)
	$(BACKEND) uv run python -m app.cli list-account-status --email "$(EMAIL)"

# Long-running loop that runs the daily job at JOBS_DAILY_HOUR_UTC (default 3) every day.
jobs-scheduler:
	$(BACKEND) uv run python -m app.jobs.scheduler

# Production stack (docs/DEPLOYMENT.md). Validate docker-compose.prod.yml against the example env
# (placeholders only; never the real .env), and run the local end-to-end smoke test (builds the
# images, starts the stack with throwaway random secrets, checks it, removes it).
prod-config:
	ZAMOR_ENV_FILE=deploy/env.production.example docker compose --env-file deploy/env.production.example -f docker-compose.prod.yml config --quiet && echo "docker-compose.prod.yml: config OK"

prod-smoke:
	deploy/smoke.sh
