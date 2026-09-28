---
name: review-changes
description: Run the code-reviewer (and safety-reviewer when relevant) subagents on the current changes or a git range and summarize required fixes.
argument-hint: "[optional git range; default is main...HEAD plus uncommitted work]"
---

# Review current changes

1. Determine the diff. If a range was given ("$ARGUMENTS"), use `git diff $ARGUMENTS`; otherwise use
   `git diff main...HEAD` plus `git diff` for uncommitted work.
2. Delegate to the `code-reviewer` subagent with that range and any relevant acceptance criteria
   from `docs/ROADMAP.md`.
3. If the diff touches user-facing copy, prompts (`backend/app/parser/`, AI coach), permissions,
   sharing, minors, or wellness/health-adjacent data, also delegate to `safety-reviewer`.
4. Summarize: verdicts, a merged numbered list of Must-fix items with the owning agent for each,
   and Should-fix items. Ask the user whether to apply the fixes.
