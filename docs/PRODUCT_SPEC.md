# Product spec (condensed from Product Blueprint v1.0 + v2 review)

**One line (2026-10-28, owner):** Zamor keeps an athlete's whole team on the same page: one shared
record for the athlete and everyone who supports them (coaches, S&C, athletic trainers, physios,
nutritionists, sport psychologists, parents), organised by AI, where the athlete decides who sees
what. Training load is one feature of that record, not the headline.

**Accounts for everyone:** athletes, coaches, staff and parents each have their own account. A
coach signs up to support their athletes; a parent signs up to approve a minor's coach or physio.

**What the AI brings:** it turns plain language into structured, reviewable records; summarises and
answers questions with citations; drafts notes and tasks for people to approve. People decide; it
never diagnoses and never saves anything a person has not approved.

**Earlier wedge (2025-2026 build):** natural-language logging + body-region load + weekly load
intelligence, for tennis first.

**Principles:** natural language first; structure without friction; track effects, not just
activities; personalize over time; evidence over false precision; sport-specific depth on a
cross-sport architecture; human override always; athlete owns their data.

**Primary screens:** Today (log), Session Review (parsed items, assumptions, corrections), Week
(calendar, totals, change vs baseline), Body (body map + contributions), History, later: AI Coach,
Progress, Digital Twin, Coach Dashboard.

**Retention loop:** post-session prompt -> 20-second log -> immediate useful summary -> Sunday
weekly narrative -> "twin maturity" grows with each log. Streaks reward logging consistency,
never training volume.

**Success metrics:** median time-to-log < 30 s; >= 85% of parses accepted without edits; >= 50% of
active users logging 4+ sessions/week at day 60; weekly report open rate >= 60%; coaches using it
weekly without prompting.

**Differentiation:** no exercise search; understands custom drills; one load model across tennis,
gym, running; explains *why* a region is loaded; learns athlete vocabulary; honest uncertainty.

**Not building early:** own computer-vision pipeline (import/partner first), elite pro team
deployments, a second sport before tennis retention is proven.
