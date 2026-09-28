---
name: verify
description: Run every AthleteOS quality gate (lint, format, types, tests, knowledge-base validation, frontend checks) and report a pass/fail table.
---

# Verify the repository

1. Run `make check` from the repo root and capture the output.
2. If `frontend/package.json` exists, confirm the frontend checks ran as part of `make check`.
3. Report a table: gate | result | details (failing test names, file:line for lint/type errors).
4. If anything failed, name the owning agent for each failure (see CLAUDE.md) and propose the fix.
   Do not change code unless the user asked you to fix it.
