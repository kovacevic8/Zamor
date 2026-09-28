---
name: add-kb-activity
description: Add a new activity, drill or exercise to the AthleteOS knowledge base via the knowledge-curator subagent, with versioning and tests.
argument-hint: "[plain-language description of the drill or exercise]"
---

# Add a knowledge-base activity

Activity to add: $ARGUMENTS

1. Search `backend/knowledge_base/activities/` for an existing entry or alias that already covers
   it. If one exists, propose adding an alias instead and ask the user.
2. Delegate to `knowledge-curator` with the description above and these requirements: correct file
   for the sport, aliases, movement patterns, region x load-type weights, `mapping_confidence`,
   honest `evidence`, version bump, and a CHANGELOG line.
3. Run `make check`.
4. Show the user the new YAML entry and the version change, and list anything flagged as needing
   review by a sport scientist.
