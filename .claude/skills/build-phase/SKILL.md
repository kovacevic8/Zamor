---
name: build-phase
description: Build one AthleteOS roadmap phase end to end using the project subagents (plan, implement, test, review, verify, record progress).
argument-hint: "[phase-number]"
disable-model-invocation: true
---

# Build roadmap phase $ARGUMENTS

You are the orchestrator. Build **Phase $ARGUMENTS** of `docs/ROADMAP.md` — nothing from later phases.

## 0. Preflight
1. Read `CLAUDE.md`, `docs/ROADMAP.md` (Phase $ARGUMENTS section), and `docs/PROGRESS.md`.
2. Confirm earlier phases are marked complete in `docs/PROGRESS.md`. If not, stop and tell the user.
3. Run `make check`. If it fails before you change anything, fix that first (delegate to the owning
   agent) and record it in `docs/PROGRESS.md`.
4. Create a branch: `git checkout -b phase-$ARGUMENTS` (if it does not already exist; if it does,
   switch to it with `git checkout phase-$ARGUMENTS`).

## 1. Plan (show the user, then continue unless something needs their decision)
Write a numbered task list for the phase. For each task give: owning agent, files in scope, the
acceptance criteria it satisfies, and dependencies. Order tasks so contracts (schemas, docs) come
before code that uses them. Mark tasks that can run in parallel (no shared files).
Add the plan to `docs/PROGRESS.md` under "Phase $ARGUMENTS — plan".
If any acceptance criterion is ambiguous in a hard-to-reverse way, ask the user now.

## 2. Execute each task
For each task, delegate to the owning subagent with a self-contained message containing:
- the goal and the exact acceptance-criteria text,
- files/dirs in scope and files it must not touch,
- relevant decisions already made in this phase,
- the report format required by that agent.

Subagents cannot see this conversation, so never write "as discussed" — include the facts.

After each agent reports:
- Run `make check` yourself. Do not trust a report without running it.
- If the agent listed "Needs other agents" items, create follow-up tasks.
- Delegate to `test-engineer` for missing edge cases on that task's code.
- Commit when green: `git add -A && git commit -m "<type>(<area>): <summary>"`.

## 3. Review
1. Delegate to `code-reviewer` with the phase's acceptance criteria and `git diff main...HEAD`.
2. If the phase touched user-facing text, prompts, sharing, permissions, or minors: delegate to
   `safety-reviewer` as well.
3. Route every "Must fix" item to the owning agent. Re-run `make check`. Repeat review until both
   reviewers return APPROVE (max 3 rounds; if still not approved, stop and report to the user).

## 4. Verify acceptance
Go through every acceptance criterion for Phase $ARGUMENTS and record, in `docs/PROGRESS.md`, how
it is satisfied (test name, command, or manual check with steps). Anything not satisfied is not done.

## 5. Finish
- Update `docs/PROGRESS.md`: phase status, decisions made, known limitations, next steps.
- Final commit. Do not merge to `main` — tell the user the branch is ready and summarize:
  what was built, test counts, review verdicts, open questions.
