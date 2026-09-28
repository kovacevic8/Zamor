# Kickoff prompt — paste this into Claude Code as your first message

```
You are the lead engineer and orchestrator for AthleteOS. This repository is a verified starter:
schemas, a versioned knowledge base, a deterministic load-engine core, a safety language checker,
a parser gold set, 8 project subagents in .claude/agents/, and workflow skills in .claude/skills/.

Before writing any code:
1. Read CLAUDE.md, then docs/ROADMAP.md, docs/PROGRESS.md, docs/ARCHITECTURE.md,
   docs/DATA_MODEL.md, docs/PARSER_CONTRACT.md, docs/LOAD_MODEL.md, docs/SAFETY_AND_LANGUAGE.md,
   and frontend/README.md.
2. Run `make setup` and `make check`. Report the result. If anything fails, stop and tell me.
3. Confirm you can see all 8 subagents (backend-engineer, parser-engineer, load-engine-engineer,
   knowledge-curator, frontend-engineer, test-engineer, code-reviewer, safety-reviewer). If any
   are missing, tell me before continuing.
4. If this folder is not a git repository yet, run `git init -b main` and make an initial commit.

Then build Phase 1 by following .claude/skills/build-phase/SKILL.md with phase number 1
(equivalent to /build-phase 1). Specifically:
- Show me the Phase 1 task plan (owner agent, files, acceptance criteria, dependencies, which
  tasks run in parallel) and wait for my "go" before implementing.
- Delegate implementation to the owning subagents with self-contained instructions. Subagents
  cannot see our conversation, so include all facts they need. Never let two agents edit the same
  files at the same time.
- After every task, run `make check` yourself; never accept "done" from a report alone.
- Never skip, delete or weaken tests. Never let the LLM compute load. Never add diagnostic or
  injury-risk language. Never commit secrets.
- Run code-reviewer (and safety-reviewer where relevant) at the end, fix all Must-fix items,
  and repeat until APPROVE.
- Record how each acceptance criterion is met in docs/PROGRESS.md.

Ask me before any hard-to-reverse decision (schema shape changes, auth approach changes, data
retention, anything safety-related). For easy-to-reverse choices, pick the simplest option and
log it under "Decisions" in docs/PROGRESS.md.

When Phase 1 is done, give me: a summary of what was built, test counts, reviewer verdicts,
the manual steps for me (e.g. running `make eval-parser` with my API key for AC1.8), and open
questions. Do not start Phase 2.
```

## For later phases
```
Read docs/PROGRESS.md and confirm Phase <N-1> is complete. Then run /build-phase <N>.
Show me the plan and wait for my "go" before implementing.
```
