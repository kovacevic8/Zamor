# Progress

The orchestrator updates this file at the end of every task and phase.

## Status
| Phase | Status | Branch | Notes |
|---|---|---|---|
| 0 — Starter | ✅ complete | main | Schemas, KB v0.1.0, load engine core, safety checker, gold set (12), 83 tests passing |
| 1 — Conversational logger | ✅ complete (2026-10-09) | phase-1 -> main | 689 backend + 1 Postgres tests, 94 frontend unit, 12 Playwright; code-reviewer APPROVE (round 3), safety-reviewer APPROVE (round 2); gold set 37; prompt 1.0.1; live eval canonical_id 91.8%, numeric 94.1% |
| 2 — Load intelligence | ✅ complete; merged to main 2026-10-10 (with 2b) | phase-2 -> main | 887 backend + 4 Postgres tests, 219 frontend unit, 15 Playwright; engine 0.2.2; migrations 0002-0004 |
| 2b — Zamor design & landing page | ✅ built (2026-10-10); safety-reviewer APPROVE x2; code-reviewer must-fix items closed; `make check`, `make e2e`, `make test-db` green | phase-2 | 1019 backend + 5 Postgres tests, 344 frontend unit, 26 Playwright; engine 0.2.3 (`by_day`); migration 0005; `docs/DESIGN.md` is the spec; pre-launch checklist items added |
| 3 — Memory & self-report | ✅ complete; merged to main 2026-10-10 | phase-3 -> main | 1555 backend + 6 Postgres tests, 467 frontend unit, 32 Playwright; engine 0.2.4; parse prompt 1.1.1; narrative prompt 1.1.0; migration 0006 |
| 4 — Tennis depth | 🟡 built, review-approved, live eval PASS, merged to main (2026-10-10); complete after the sport-scientist review | phase-4 -> main | 2154 backend + 7 Postgres tests, 613 frontend unit, 36 Playwright; engine 0.3.1; KB 0.2.0; parse prompt 1.2.1; migration 0007 |
| 5 — Coach, guardian, planning | ✅ built, review-approved, merged to main (2026-10-11); counsel and safeguarding-lead reviews pending (pre-launch checklist) | phase-5 -> main | 2735 backend + 11 Postgres tests, 734 frontend unit, 41 Playwright; engine 0.3.2; KB 0.3.0; parse prompt 1.2.2; migrations 0008-0010 |
| 6 — Integrations & twin | ✅ built, review-approved, live eval PASS, merged to main (2026-10-11); counsel, safeguarding-lead and sport-scientist reviews pending (pre-launch checklist); native companion app not built | phase-6 -> main | 3757 backend + 18 Postgres tests, 872 frontend unit, 47 Playwright; engine 0.4.0; coach Q&A prompt 1.1.1; migration 0011 |
| L — Launch readiness | 🔨 in progress (2026-10-11, delegated "continue") | launch-readiness | engineering items from the pre-launch checklist; plan below |

## Decisions
- 2026-10-11 (launch readiness review round 1, orchestrator under delegated authority, protective):
  account deletion writes a minimal ledger row (the deleted user's random id and time only), kept 35
  days (longer than the 14-day backup window) and pruned by the daily job; after any restore,
  `reapply-deletions` erases those accounts again before traffic reopens. The rate limiter gets its
  own small connection pool (no second connection from the request's pool) and fails closed
  (503 `rate_limit_unavailable`, Retry-After 5) when that pool is exhausted. Caddy 2.11.7 has no
  per-route body-read timeout: server-wide `read_body 1h` (sized for the import) plus
  `request_buffers` on non-import routes, so slow small bodies stall only the proxy. The production pepper
  is required and placeholders are refused. Dictation stays enabled (`microphone=(self)`).
- 2026-10-11 (launch readiness R5, orchestrator, easy to reverse): Caddy 2.11.7 as the reverse
  proxy; it replaces any client `X-Forwarded-For` with the peer address and the backend trusts only
  the proxy's fixed address; uvicorn runs with `--no-proxy-headers`; body limits 513 MiB on the
  import path, 2 MiB on other `/api/*`, 1 MiB for the frontend; CSP allows `'unsafe-inline'` for
  Next.js bootstrap scripts (nonces would need frontend work); no access logs; `APP_ENV=staging`
  exists for the smoke test only (stub LLM allowed, every other production check kept);
  `/api/v1/health` added; missing `TRUSTED_PROXY_IPS` in production is now an error.
- 2026-10-11 (launch readiness R1, orchestrator, easy to reverse): one database-backed limiter
  (`rate_limit_events`, HMAC-hashed buckets with `RATE_LIMIT_PEPPER`, Postgres advisory locks) for
  every limit; rows hold no raw identifier and are pruned after the longest window (~24 h), so they
  are neither exported nor deleted with an account. New: signup 3/h per email and 10/h per IP;
  parse 60/h and 300/24 h per athlete, counting every request (repeat and vocabulary paths too,
  simplest); narrative model calls 20 per UTC day (was 30) as a soft cap (stale or unavailable
  narrative, no 429). Login and the delete-account password reserve the attempt before checking
  (race-safe); only failures stay counted.
- 2026-10-11 (launch readiness R2, orchestrator): narrative prompt 1.1.0 -> 1.1.1; the narrative call
  now sends its own tool description (descriptive only, citations, numbers copied from the facts).
  No narrative live eval exists; offline narrative tests and the safety checker pass.
- 2026-10-11 (Phase 6 build, orchestrator under delegated authority; expert defaults flagged for
  the sport-scientist review): engine 0.4.0. Reconciliation family table, 90-min start window,
  +/-30% duration reason; sessions have no start time so suggestions score at most 0.6. A session
  added from a workout has confidence 0.9; workout duration is end minus start (session-RPE uses
  total session time). Imported recovery confidence: resting HR 0.9, HRV 0.8, sleep 0.8, sleep
  from InBed only 0.6; day value = median; sleep dated by wake-up date, records < 2 h apart are one
  episode; re-imports never update a stored day. Recovery baseline = median of the prior 28 days
  (>= 7 values), usual range = 25th-75th percentile. Associations: Spearman with n, minimum 8 weeks
  / 20 days, 52 complete weeks, confidence = min series confidence (reported 0.8) x min(1, n /
  (2 x min_n)); analysis (d) uses the fatigue rating (no energy scale exists). Added-workout
  default activity: tennis -> `tennis_point_play`; families without a minutes-based KB entry stay
  unmapped with a fixed label. Ask Zamor: prompt 1.0.0; `athlete_first_name` never sent;
  only questions that reach the model count toward the daily limit of 20; a crisis redirect
  (self-harm, suicide, eating-disorder signals, abuse) is checked first and shows US 988 and
  UK/IE Samaritans 116 123 until the athlete's country is known; "danger" replaced by "not safe"
  so the shared checker stays unchanged; grounding accepts any number present in a cited fact
  (known looseness). Account deletion also removes waitlist rows with the same email
  (case-insensitive). A linked session's `source` becomes `wearable`, visible to grantees as a word
  only (no HR, distance or energy is ever shared). Minors may import and may opt in to Ask Zamor
  (counsel checklist).
- 2026-10-11 (Phase 5 review round 1, orchestrator under delegated authority, most protective option):
  (1) coach/S&C proposal titles come from a fixed list of 10 (no free text from an adult to any
  athlete; legacy stored titles display as "Planned session"); athletes' own plans keep a free
  title. (2) A guardian cannot approve a grant made to themselves; a parent who is also the coach
  needs the other verified guardian, otherwise the grant stays pending. (3) Guardian approval is
  bound to the categories, digest flag and end date the guardian saw (409 if the minor changed
  them). (4) The coach digest honours the grant's digest opt-in for every owner, adults included
  (AC5.9 now reads "load and digest"). (5) Kept: one access-log row per recipient view on coach
  group pages (transparency over brevity; the athlete's history groups them). (6) Kept: redeeming
  an invite shows the minor's display name so the adult can confirm the right child before the
  minor accepts.
- 2026-10-09 (Zamor design, product owner via the design PDF "Zamor Launch Campaign"; orchestrator
  adjustments, easy to reverse): the product is branded **Zamor** in the UI, metadata and marketing;
  the codebase, package names, cookie name and env vars keep `athleteos`. The written spec is
  `docs/DESIGN.md` (the PDF is not in the repo). Adjustments to the design, all required by
  `docs/SAFETY_AND_LANGUAGE.md` or the roadmap: every load number keeps "Estimated", AU and a
  confidence (the design's bare 0-100 "score" is not adopted; a normalised index would be a
  load-model change); comparisons are "vs last week" in a neutral colour ("vs your average" is a
  Phase 3 baseline); the Low/Moderate/High/Very high words are relative to the athlete's other
  regions in the shown period (UI convention, no engine change); no AI tips or advice text; no
  Coach tab (Phase 6); no sharing, export or "remembers next time" claims (Phases 3, 5, 6); the
  sports strip lists what the knowledge base covers (tennis, strength, running, mobility) and
  "16 body regions", not 21. `/week` is renamed `/trends` (redirect kept); the bottom nav is
  Today, Body, +, Trends, History.
- 2026-10-09 (waitlist, orchestrator, easy to reverse): the landing page's early-access form posts
  to an unauthenticated, per-IP rate-limited `POST /api/v1/waitlist` that stores only a
  normalised email, an "I'm 13 or older" self-declaration and an optional source tag
  (`waitlist_signups`, migration 0005); duplicates return the same 202 as new emails (no
  enumeration); emails are never logged. The table is PII kept only until beta invites go out or
  deletion is requested, and it is never joined to athlete data.
- 2026-10-09 (engine 0.2.3, orchestrator, additive): `RegionSummary.by_day` (seven per-region daily
  totals aligned with `WeeklySummary.days`) feeds the Trends heatmap and the 28-day region bars;
  `GET /kb/activities` adds `movement_patterns` and `regions` (max weight per region) so the Decode
  screen can show movement and body-part chips before the session is saved. Output-shape changes
  only; stored 0.2.2 rows are stale and recompute to identical numbers.
- 2026-09-28 (Phase 1, product owner): `DELETE /api/v1/sessions/{id}` hard-deletes the session,
  its activities and corrections, and **scrubs** the linked `parse_runs` row (`input_text`,
  `raw_output`, `errors` set to null, `scrubbed_at` set); only non-identifying metadata is kept
  (model, prompt_version, kb_version, status, latency_ms, attempts). Test proves the text is gone.
- 2026-09-28 (Phase 1, product owner): JWT access token, 7-day expiry (`JWT_EXPIRE_MINUTES`),
  plus `users.token_version` embedded in the token and checked on every request. Password change
  and `POST /api/v1/auth/logout-all` increment it (invalidating every other device).
- 2026-09-28 (Phase 1, product owner): `JWT_SECRET` comes from `.env`; the app refuses to start
  when `APP_ENV=production` and the secret is missing or the dev default. Tests use a fixed
  test secret.
- 2026-09-28 (Phase 1, T1, easy to reverse): `sessions.source` is `reported` for every Phase 1
  session (activities keep their own `source`); `ParsedSession.clarification` is accepted on save
  but never stored; a `503 parser_unavailable` (no key / provider failed before any output)
  writes no `parse_runs` row, every completed parse (success or failure) writes one.
- 2026-09-28 (Phase 1, T4a, easy to reverse): frontend signed-in pages live in the `(app)` route
  group (URLs unchanged) so auth pages get a nav-less layout; `frontend/AGENTS.md` (generated by
  Next 16) is kept because it stops `next dev` from creating a nested `CLAUDE.md`;
  `noUncheckedIndexedAccess` on and `@types/node ^24` (Node 24 here); timezone is a free-text
  IANA name auto-filled from the device, validated server-side; icons are file conventions only
  (`metadata.icons` makes Next 16 drop file-based icons).
- 2026-09-28 (Phase 1, T4b, easy to reverse): auth gating in the frontend is a cookie-presence
  check in `frontend/src/proxy.ts` (redirect to `/login?next=`), plus a redirect on any 401 from
  the API; answering a clarification appends `Clarification - <question> <answer>` to the text and
  re-runs parse (one more parse run); draft edits before save are local state; "Log out" lives in
  the app header; Playwright runs the backend with SQLite (`DB_AUTO_CREATE=true`),
  `LLM_PROVIDER=stub` and `COOKIE_SECURE=false` on plain http.
- 2026-09-28 (Phase 1, note): the gold set grew from 12 to 36 cases; AC1.4 is verified against
  all 36 (superset of "all 12 gold inputs" in the roadmap text).
- 2026-09-28 (Phase 1, review round 1): `PROMPT_VERSION` 1.0.0 -> 1.0.1 (retry message wraps the
  previous raw output in `<previous_output>` delimiters labelled as data; one Security sentence
  added to the system prompt). Eval results are compared per prompt version.
- 2026-09-28 (Phase 1, review round 1): login rate limiting behind the Next.js rewrite uses the
  rightmost `X-Forwarded-For` entry only when the peer is in `TRUSTED_PROXY_IPS`; when the client
  IP is unknown only the per-email bucket applies (no shared bucket).
- 2026-09-28 (Phase 1, verified by the orchestrator and code review): the Next.js 16.3 rewrite
  does not append to `X-Forwarded-For`; it passes the incoming headers through unchanged (adding
  only `x-forwarded-host`). Listing the Next.js address in `TRUSTED_PROXY_IPS` is therefore safe
  only when an appending reverse proxy sits in front of Next.js; otherwise the header is
  client-spoofable. Without a trusted proxy the backend keys on the peer address, which behind
  the rewrite is one shared bucket, so production requires a reverse proxy that sets the header.
  The dev/e2e recipe sets `TRUSTED_PROXY_IPS=127.0.0.1,::1` as a local convenience only.
  `TRUSTED_PROXY_IPS` accepts a comma-separated string or a JSON list.
- 2026-10-09 (Phase 2 T4b, easy to reverse): numbers as well as dates follow the device locale
  (explicit locales in unit tests and Playwright via a `setLocaleOverride` seam); `useWeekStart`
  returns null until hydration so locale text never mismatches between server and client;
  session-level and activity-level edits are separate flows ("Save session" vs "Save changes");
  the session detail card lists the top 5 regions with "Show all" and links to the body map.
- 2026-10-09 (Phase 2 T4a/T4b, easy to reverse): display uses the device locale (as Phase 1);
  tests pass an explicit locale. The Week/Body nav preserves `?start=`. Comparison descriptors
  round to the nearest 5% and say "about the same" under 5%. Taken from the frontend's API
  requests: `WeeklySummary.sessions[]` (id, date, sport, load, confidence, stale) so the weekly
  "How was this calculated?" can list sessions, and a stable `reason_code` on unmapped activities.
  Deferred: KB aliases in the picker (Phase 3 vocabulary) and backend-owned week-level assumption
  text (the frontend copy is covered by the safety review and its banned-wording test).
- 2026-10-09 (Phase 2 review round 1): week-level numbers carry `source` too (`WeeklySummary.source`,
  `WeeklySessionRef.source`; engine 0.2.2, output-shape bump). A failed write-time estimate never
  fails the committed session write: the hook rolls back, drops the session's previous estimate
  row, logs ids only, and the next read computes it; a deterministic engine failure therefore
  surfaces on read rather than serving an outdated row.
- 2026-10-09 (Phase 2 T3b, orchestrator, additive): `LoadEstimate.source` (and
  `load_estimates.source`, migration 0004) is the least certain source among the session's inputs,
  ordered reported < wearable < video < ai_estimated, so every stored estimate carries both a
  confidence and a source (CLAUDE.md rule 3). Region exposures inside `regional` keep confidence
  only; their source is the estimate's.
- 2026-10-09 (Phase 2 T1, easy to reverse): a parse run exactly `retention_days` old counts as
  stale (`created_at <= now - days`); `PATCH /sessions/{id}` bumps `updated_at` even when nothing
  changed (mirrors the activity PATCH); correction field rank is level-aware because
  `duration_min` exists at both levels; `make scrub-parse-runs` accepts `SCRUB_ARGS="--dry-run"`.
- 2026-10-11 (Phase 5 T3 planning, backend-engineer, easy to reverse): the athlete's proposal
  list is `GET /planning/proposals` (not ".../inbox": the AC5.6 route inventory forbids
  messaging words and proposals are not messages). Plans are structure only (`notes`,
  `clarification`, activity `assumptions` cleared on storage). Proposing needs an effective
  `training` grant of any role (`authorize_proposal`, logged as `planning.propose`); all or
  nothing per request. A coach sees a recipient's name/status only while granted `training`
  (logged `planning.groups`); an open proposal whose proposer lost access is hidden from the
  athlete and cannot be answered. Withdraw closes only open proposals. Own plans use the same
  accept/decline/comparison routes. The digest is role-agnostic (`load` grant; minors also
  `digest`; superseded 2026-10-11 review round 1: `digest` is required for every owner). `planned_sessions.athlete_id` (data-table convention) instead of
  `owner_athlete_id`; `group_plans` is a new `GRANTEE_AUTHORED_TABLES` registry (coach-authored,
  no athlete data, never shareable). A guardian-role grant ends at 18 only if made while the
  athlete was a minor (status `expired`, `ended_reason` `turned_18`; no longer blocks a new
  grant to that person). Shared payloads carry no athlete or parser text: weekly
  `unmapped[].name_raw` and session `activities[].name_raw` become the KB name (mapped) or
  "Unrecognised activity", `assumptions` []. Redeem: 10 attempts/hour per user and per IP
  (every attempt counts, before the age check); at most 2 guardians pending/cooling-off/active.
  Safeguarding follow-up (Decisions 2026-10-11 item 5, docs/research/phase5-privacy-safeguarding.md;
  SafeSport MAAPP, NSPCC CPSU): (1) stored plans (proposals and own plans) replace each activity's
  `name_raw` with the KB name, or "Activity" when unmapped (quantities, kind, intensity kept; rows
  stored earlier are not migrated); (2) plan title max 60 characters and must pass
  `find_violations` (422 `invalid_plan`, checked before authorisation, nothing stored or logged);
  (3) a minor's ACTIVE guardians read every proposal sent to that minor via
  `GET /guardian/minors/{minor_id}/proposals` (proposer name, title, date, status, plan; no grant needed;
  404 for anyone else or a cooling-off link); not logged in `access_log`, which records reads of
  the athlete's data, whereas this is the proposer's message copied to the guardian; (4) new grant
  role `family` for adult owners (any adult grantee, same category opt-ins, no guardian link,
  starts active; a minor gets 422 `family_not_applicable`), so an athlete who turned 18 can
  re-grant a parent. Frontend: "Your guardian can see proposals sent to you." on a minor's list.
  Role restriction: proposals need a `coach`/`s_and_c` grant; the digest includes `coach`/`s_and_c`/
  `physio` grants only; `guardian` and `family` grantees get the same 404 / exclusion as no grant.
  T5 adversarial fixes (backend-engineer): non-owner payloads and stored plans null an unknown `canonical_id`, allowlist `count_unit` (`app.core.redaction.COUNT_UNITS`, else "count") and use a fixed `unmapped[].reason` per code; a grant is valid at exactly `ends_at` (kept); cancelling a guardian link clears that guardian's approvals (grants back to `pending_guardian`, re-link must re-approve); `authorize` rejects a `family` grant on a minor outright; a grant row with an unknown stored role/status is inactive everywhere and listed to the owner as `revoked` (`role` null if unknown), never a 500.
- 2026-10-11 (Phase 5 T1 permission core, orchestrator, easy to reverse): grantable categories are
  training, load, wellness, soreness, matches (journal and cycle 422 until those features exist).
  Shared payloads carry no free text (session notes/original text/corrections/parse runs dropped;
  wellness and soreness notes null; match opponent level null); load-only shares also drop the
  athlete-written `unmapped[].name_raw` (T3). One live grant per grantee; ineligible grantees get one
  generic message ("a coach can never require it"; no account enumeration). Statuses are derived at
  request time. While the owner is a minor, widening a coach/S&C/physio grant returns it to
  `pending_guardian`. At 18: coach/S&C/physio grants keep working and are flagged for review;
  guardian-role grants END (an adult's parent keeps no silent access; the athlete can re-grant).
  Cancelling a guardian link revokes that guardian's grants and suspends coach grants it approved
  until another active guardian approves. Guardians see only the minor's coach/S&C/physio grants
  (never other guardians' grants or purpose text). Only minors create invites; 12-character codes
  stored as keyed hashes; invite redemption is rate-limited and a minor has at most 2 active
  guardians (T3). The access log keeps rows when the viewer account or grant is deleted (references
  nulled). Minor status is recomputed from date of birth on every request.
- 2026-10-11 (Phase 4 values, orchestrator, literature-informed): clay and grass deceleration
  1.1 -> 1.0 and carpet impact 0.9 -> 1.0 (evidence conflicts or is absent); clay/grass impact 0.9
  kept (weak support); volley share 0.85 -> 0.9, side-to-side 0.7 -> 0.75. Still expert estimates;
  the sport-scientist review remains required. See docs/research/phase4-tennis-loading.md.
- 2026-10-11 (Phase 5 defaults; decided by the orchestrator under delegation, from
  docs/research/phase5-privacy-safeguarding.md; most protective option where sources differ;
  counsel review stays on the pre-launch checklist):
  1. Nothing is shared by default. A grant = one owner athlete, one grantee user, one role (coach,
     s_and_c, physio, guardian), a set of data categories, a purpose label, an end date (max 12
     months), revocable at any time by the athlete (and, for minors, by a verified guardian).
     Health-adjacent categories (wellness, soreness, journal, cycle) are separate opt-ins, never
     bundled. No team-wide or "all data" grants; a coach can never require a grant (copy says so).
  2. Only the athlete creates grants. For a minor (13-17), every grant to a coach, S&C or physio
     (any category) also needs approval from a verified guardian before it becomes active
     (ROADMAP: no coach access to a minor without a guardian grant). A guardian can revoke or block
     grants to other adults but cannot create grants on the minor's behalf.
  3. A guardian link alone exposes nothing. A guardian sees a category of the minor's data only if
     the minor grants it to the guardian (same grant model, role guardian). Counsel to confirm per
     jurisdiction (some give parents access rights).
  4. Guardian verification (Phase 5, no email service yet): the minor creates a one-time invite code;
     an adult user (age >= 18 from their date of birth) redeems it; the minor accepts; the link
     becomes active after a 48-hour cooling-off period during which either side can cancel
     (in-app substitute for the "email plus" delayed confirmation). Stronger tiers (club-verified,
     card check) and real email delivery are pre-launch items. A per-country digital-age-of-consent
     table (default 16 when unknown) is stored as configuration and shown in the UI; counsel
     confirms the values.
  5. No messaging and no comments in Phase 5 (SafeSport MAAPP / NSPCC CPSU: no private 1:1
     adult-minor channels). Planning features write proposals, not messages.
  6. Every read of another athlete's data through a grant is written to an append-only access log
     (viewer, category, endpoint, grant, time); the athlete (incl. minors) sees "who viewed what";
     an "Shared with N people" indicator is shown whenever a grant is active.
  7. At 18 every guardian link ends automatically and the athlete is asked to review each grant.
  8. Profiling is off for minors: a minor appears in a coach's exception digest only if the grant
     has the `digest` option enabled (guardian co-approved). The digest is deterministic,
     descriptive ("about 40% above their average of the last 4 weeks"), never AI-written, never risk.
  9. Group sessions are proposals: a coach creates a planned group session for athletes who granted
     `training`; each athlete accepts it into their own log (with individual adjustments) or declines.
     Planned vs actual compares the engine's estimates of the planned and the logged session.
  10. Cycle data is out of scope until a later phase; when added, never visible to coaches of minors.
- 2026-10-11 (product owner delegated all open questions to the orchestrator; decided with the
  reasoning given, all easy to reverse, built as Phase 5 T0):
  1. Match result without a score ("lost in three"): `MatchIn.score` becomes optional (null when the
     athlete gave no score); `w/o` still pairs with `walkover`. A reported result is real data;
     inventing a score is not allowed, so null is the honest value.
  2. Who retired: new optional `retired_by: self | opponent` on matches (result stays won/lost/
     retired/walkover/unfinished for compatibility). The parser fills it only from explicit words.
  3. Per-load-type region deltas: yes; `RegionSummary.by_load_type_change_vs_previous_week_pct`
     (same 6.7 null rules), so a load-type filter on Body can show "vs last week".
  4. Zero-load weeks in the week-level 4-week baseline: a logged week whose session-RPE total is 0
     (sessions logged without duration or RPE) is excluded from the week-level baselines, because
     it is missing data, not rest; region baselines are unchanged (exposures exist without RPE).
     LOAD_MODEL 6.7 updated, engine bump.
  5. Session-RPE load confidence: `LoadEstimate.session_rpe_confidence` = the session's parse
     `overall_confidence` when duration and RPE are both present (both athlete-reported), else
     null; shown next to the session load instead of "Confidence not available".
  6. Weekly source: keep "least certain source among the week's sessions" (conservative; the
     session rows already show which session). Closed.
  7. Regions that dropped to zero: already listed with total 0 (engine 0.3.0). Closed.
- 2026-10-10 (Phase 4 eval, orchestrator): prompt 1.2.0 failed the live eval (numeric 88.0%, one
  parse failure from a `{session: ...}` wrapper invited by the tool schema description). Fixed in
  prompt 1.2.1 without touching the gold set: 1.1.1 session rules restored verbatim, a session
  checklist, an explicit tool-input shape, extras section shortened and moved after the rules,
  `indoor` null unless stated, and a deterministic unwrap of a `session` wrapper (counted).
  Grounding: each score set consumes one text occurrence; tiebreak points must follow their set;
  `ret` needs a retirement phrase (bare "stopped" excluded); opponent level must appear in the text.
- 2026-10-10 (Phase 4 review round 1, orchestrator, easy to reverse): engine 0.3.1 adds
  `surface_adjusted` on regions and the week; a region is flagged only when a contribution's
  multiplier for its own load type differs from 1.0 (so clay flags lower-limb impact/deceleration
  regions, not the shoulder). `window_load` moves the tournament-window sum into the engine.
  `dominant_side_share` is allowed on tennis entries only.
- 2026-10-10 (Phase 4 T5a, orchestrator, easy to reverse): brief line "Last 28 days on clay: 180
  min"; Conditions folded away on Decode unless the parser heard weather; History gets Sessions /
  Tournaments tabs; no tournament picker on matches (the tournament screen groups by date);
  "Retire" records a `retired` event then sets `active: false` (two calls; no un-retire yet).
- 2026-10-10 (Phase 4 T3b, orchestrator, easy to reverse): `PATCH /auth/profile` takes only
  `handedness` and requires the key (`{}` is 422, `null` clears) so "unchanged" and "cleared"
  cannot be confused. Changing handedness never makes an estimate stale (the split is computed on
  read from stored factors).
- 2026-10-10 (Phase 4 T4, orchestrator, easy to reverse): parse prompt 1.1.1 -> 1.2.0 (matches
  and weather into `extras` via one optional property on the same tool call; `ParsedSession`
  unchanged). Every extracted score must appear in the athlete's text (otherwise dropped as
  invented, with the assumption "Couldn't read the match score; please add it"); invalid extras
  never fail a parse. Temperature bands: < 12 C cool, 12-21 mild, 22-29 warm, >= 30 hot. Gold set
  40 -> 48 (10 with `expected_extras`); extras metrics reported separately from AC1.8.
- 2026-10-10 (Phase 4 T3, orchestrator, easy to reverse): equipment usage counts tennis sessions
  dated strictly after the latest restrung/replaced/started_using event; every active item counts
  every tennis session (no session-equipment link); `retired` neither resets nor deactivates. The
  tournament brief's windows end the day before the start (or today if earlier). Limits: 31 days
  per tournament, 10 matches per session; scores may end in " ret"; `w/o` pairs with
  `walkover`. Matches, tournaments and equipment are the athlete's own report and carry no
  source/confidence (parser-proposed matches are confirmed on review before save).
  `SessionSummary.match_count` added for History. `GET /tournaments/{id}` may store a missing load
  estimate on read (as `/load/weekly` does).
- 2026-10-10 (Phase 4 T2, orchestrator, easy to reverse): engine 0.3.0 adds
  `RegionalLoadResult.serve_confidence`/`serve_source` (feed the weekly serve confidence/source);
  `side_split_for_session(regional, handedness)` reads shares from stored factors (no KB
  argument); `dominant_pct`/`confidence` clamped to 100/1.0 to absorb float noise only. A surface
  patch now rescales the stored estimate (by design, section 7).
- 2026-10-10 (Phase 4 go; product owner delegated the answers to the orchestrator): (1) no
  sport scientist is named yet; surface multipliers and side shares ship as `expert_estimate`
  placeholders, flagged in LOAD_MODEL.md, the KB and the UI ("expert estimate, not yet reviewed");
  Phase 4 is "built" but not "complete" until the review is recorded here (pre-launch checklist).
  (2) Surface modifier: tennis activities only, per load type, coarse values, engine constants
  documented in LOAD_MODEL.md before code. (3) Weather: athlete-entered context only (temperature
  band, humidity band, indoor), never a load modifier in Phase 4. (4) Pre-tournament brief:
  deterministic facts only, no AI text (no new model cost, no new safety surface). (5) Equipment:
  display only, no reminders. (6) Data categories: `matches` and `tournaments` -> matches;
  `equipment`/`equipment_events` -> training; weather context lives on the session (training).
  (7) Phase 3 follow-ups: lazy AI client (vocabulary/repeat parse without a key) yes; regions that
  dropped to zero listed with `total: 0` in engine 0.3.0 yes; per-load-type region deltas deferred.
  Asymmetry design: KB tennis entries gain an optional `dominant_side_share` (0.5-1.0, upper-limb
  regions only); the engine splits upper-limb exposure into dominant/non-dominant using
  `athletes.handedness`; null when handedness is unknown. Surface multipliers are engine constants,
  not KB data. Knowledge-base schema additions (`app/knowledge/models.py`) are made by the
  load-engine-engineer because the engine consumes them.
- 2026-10-10 (Phase 3 review round 2, orchestrator, easy to reverse): a per-athlete cap of 30
  narrative model calls a day across first narratives, automatic rewrites and regenerations; when
  spent, a cached row is served (stale only if its inputs changed) and a regenerate refused by the
  cap returns that row with 200, not 429. Deleting a check-in removes narrative rows of weeks
  starting 6 days before to 28 days after it (its week and every baseline it fed). Stale note:
  "This summary was written before your latest changes. The numbers above are up to date."
- 2026-10-10 (Phase 3 review round 1, orchestrator, easy to reverse): parse prompt 1.1.0 -> 1.1.1
  (athlete text flattened in the system prompt); narrative prompt 1.0.0 -> 1.1.0 (vs-usual
  descriptors only). Narrative label "Written by AI from your logged sessions and check-ins".
  Automatic narrative rewrites of an already cached week: 10 per athlete per day, then the cached
  row is served with `stale: true` (still citation- and safety-guarded); the first narrative of a
  week is free. Deleting a check-in deletes the narrative rows of weeks containing that date.
  `POST /soreness` adds `guidance_today` (as of today) for back-filled entries. The widened safety
  checker may scrub a parser note that repeats the athlete's own condition word (accepted: notes
  are optional and the athlete's original text is kept). Standalone "strain"/"sprain" are not
  flagged ("strain" is a load metric).
- 2026-10-10 (Phase 3 T4, easy to reverse): a repeat replay copies sport, duration, surface,
  activities and quantities, not notes or RPEs (how the session felt is new information). The
  narrative cache key includes the narrative prompt version. Report `errors` are coarse kinds,
  never model text. The regeneration counter is in-memory per process (limitation, like login).
- 2026-10-10 (Phase 3 T5a, orchestrator, easy to reverse): `SAFE_FALLBACK` stays as written (its
  "pain or injury questions" pointer to a professional is the safety-approved text); the
  frontend wording guards exempt that exact API-authored string instead. One baseline wording
  everywhere: "your average of the last 4 weeks" (Phase 2 safety-approved). The Body picker also
  offers "Remember this". Phrase chips show the normalised phrase. Soreness list and markers use
  the last 14 days ending today regardless of the shown week.
- 2026-10-10 (Phase 3 T3, easy to reverse): parse prompt 1.0.1 -> 1.1.0 (vocabulary hard
  constraint, recent-activities facts and modifier rules); narrative prompt 1.0.0. "same as last
  week" without a single session to replay goes to the LLM with history, not to repeat replay.
  A narrative that fails the safety checker falls back immediately (no retry). An exact phrase
  for a strength activity without a dose takes the LLM path (schema requires a dose).
- 2026-10-10 (Phase 3 go, product owner): `phase-2` (with 2b) merged into `main`. Four new tables in
  migration 0006 incl. a `weekly_reports` cache; no templates table (repeat phrases replay the most
  recent saved session). Vocabulary: an exact confirmed phrase or a repeat phrase skips the LLM;
  any other text makes one LLM call with confirmed phrases enforced afterwards. Pain guidance
  triggers on `kind = pain` only (severity >= 7 or 3+ consecutive days, same region) with the
  message in the plan. Narrative generated on first view, cached by inputs hash, auto-regenerated
  on input change, manually at most 3 times a day. Wellness and soreness rows: per-entry delete,
  deleted with the account in Phase 6, no retention window. Phase 2 leftovers (0-load weeks in the
  4-week baseline, session-RPE load confidence, weekly source weighting) stay open; T2 does not
  change the 4-week baseline rule. All "Decisions proposed for Phase 3" confirmed as written.
- 2026-10-09 (Phase 2 go, product owner): `corrections` gains `session_id` (not null) and
  `activity_id` becomes nullable so session-level corrections share the table (migration 0002
  backfills); "help us understand this drill" is a KB picker backed by `GET /api/v1/kb/activities`
  that PATCHes `canonical_id` as a correction and recomputes (no feedback table until Phase 3);
  weekly aggregates are computed on read from stored per-session estimates (no cache table yet).
  All "Decisions proposed for Phase 2" in the plan are confirmed as written.
- 2026-09-28 (product owner, after Phase 1 review): gold-set policy cases are decided case by case
  after the live eval; any gold-set change must state its reason in this file. Per-IP login limiting
  is accepted as is for now (pre-launch checklist item). Parse-run retention: parse runs not linked
  to a saved session, and runs superseded by a clarification re-parse, get `input_text` and
  `raw_output` scrubbed after 30 days; this is the first task of Phase 2. Session-level corrections:
  `PATCH /api/v1/sessions/{id}` for `session_rpe`, `duration_min`, `surface` and `notes` is the
  second task of Phase 2 (session RPE drives the session load Phase 2 computes). Counsel review of
  the under-13 posture goes on the pre-launch checklist and does not block development.
- 2026-09-28 (Phase 1, orchestrator, easy to reverse): synchronous SQLAlchemy 2 + psycopg 3;
  SQLite in-memory for unit/API tests; `DB_AUTO_CREATE` for SQLite local dev / e2e;
  `LLM_PROVIDER=stub` deterministic client for local dev and Playwright; in-memory login rate
  limiter; business errors as `{"detail": {"code", "message"}}`; limit/offset pagination;
  Next.js rewrite `/api/*` -> backend so cookies are same-origin; `session_date` defaults to
  today in the athlete's timezone; `is_minor` computed at signup and stored.
- 2026-09: Deterministic load engine separated from LLM parsing (ADR 0001).
- 2026-09: Tests use SQLite in-memory for unit/API tests; Postgres-specific behavior is covered by
  `make test-db` (added in Phase 1) against docker compose Postgres (ADR 0002).

## Known limitations
- Phase 6 (2026-10-11): Apple Health import is synchronous and capped (512 MB upload); very large
  exports may time out; import, export and Ask Zamor rate limiters are in memory per process;
  Health Connect needs the native companion app;
  Ask Zamor redirects some ordinary stress questions to the health text (fails safe).
- Phase 5 (2026-10-11): any athlete can learn whether an email has an adult account by creating
  and revoking a grant (grantees do not accept grants); display names are free text set at signup
  (80 chars) and are the only adult-chosen text an athlete sees; plan structure (counts, durations)
  could in theory encode digits; `core/consent.py` is staged but unused until a country field
  exists; there are no concurrency tests for the `create_grant` and `approve_grant` locks (only
  `redeem` has a Postgres concurrency test).
- All knowledge-base weights are unvalidated expert estimates (KB v0.1.0).
- `load_kg` does not yet influence regional weights (no 1RM / bodyweight normalization).
- `parse_run_id` is not single-use: the same run can be attached to two sessions (double
  submit), and deleting either scrubs the run for both. A parse run whose status is `failure` can
  also be referenced on save. Both are documented by tests in `tests/test_edge_sessions.py`;
  revisit when idempotent saves are designed.
- Parse runs that never led to a saved session are scrubbed after 30 days by the daily job (launch
  readiness R3); until then they keep `input_text`/`raw_output`.
- `parse_runs.raw_output` intentionally keeps model text the safety scrub removed, for
  parser-quality review only. It is internal: never rendered to any user, coach or guardian, never
  logged, exported, used for evals or training. Operator access only.
- `name_raw` and `count_unit` are treated as the athlete's own words and are not passed through the
  language checker (the model can author them; revisit with personal vocabulary in Phase 3).
- Dictation uses the browser's Web Speech API; the browser vendor may process the audio. AthleteOS
  receives only the text, and only when the athlete taps Parse.
- The authoritative under-13 check is server-side; a rejected signup's fields are received
  transiently (never stored or logged). Counsel review of the COPPA posture is pending (see
  docs/SAFETY_AND_LANGUAGE.md).
- Phase 1 has no pain/soreness feature: a pain mention in athlete text may be echoed verbatim in
  `notes`; the "talk to a qualified professional" copy arrives with Phase 3 wellness features.
- Signup `409 email_taken` reveals account existence; there is no rate limit on signup or parse
  (LLM-cost abuse surface) yet.
- `AthleteOut` returns `date_of_birth` to the athlete on auth responses although the UI does not
  use it (data-minimisation candidate).
- No account deletion or export until Phase 6; per-session delete is the only erasure path.
- Per-IP login limiting is not effective behind the Next.js rewrite on its own: the rewrite does
  not append `X-Forwarded-For`, and with the dev `TRUSTED_PROXY_IPS` setting the header is
  spoofable. Locally the per-email limit is the effective protection; production needs an
  appending reverse proxy in front of Next.js (see the decision above).
- 422 `validation_error` messages are shown verbatim on the Today screen (Pydantic wording; they
  may quote a non-secret input fragment for malformed ids or emails, never a password or the
  athlete's text).
- The client-side under-13 pre-check uses the device date; the server check in the athlete's
  timezone remains authoritative.
- Phase 2: the session-RPE load has no confidence of its own; `LoadEstimate.confidence` is the
  value-weighted mean of regional exposure confidences and is null when no activity is mapped, so
  the session card then shows "Confidence not available" with the source badge.
- Phase 2: `GET /load/weekly` loads every session before `start` as history (unbounded; fine at
  current volumes, bound the window later) and may write (lazy estimate) on read.
- Phase 2: estimates stored by engine 0.2.0 have no `activity_factors`; until recomputed, their
  explain rows carry no per-activity factors (the regional totals remain). `POST /load/recompute`
  refreshes them; the UI offers it from the stale notice.
- Phase 2: `GET /load/weekly` accepts `start` in `0001-01-29 .. 9999-12-25` only (422 otherwise).
- Phase 2: week-level `confidence` (the badge on the weekly total, monotony, strain and both
  rolling averages) is the value-weighted mean of the regional exposure confidences; the
  session-RPE-derived numbers themselves have no confidence of their own. The weekly explain
  sheet says so.
- Phase 2: weekly `source` is the least certain source among the week's sessions regardless of
  each session's share of the total; one AI-estimated session marks every weekly stat "Estimated
  by AI". The weekly explain sheet's session rows show which session.
- Phase 2: the frontend shows an engine `reason` string verbatim only for a `reason_code` unknown
  to the build (unreachable with the current backend); any new engine reason text must be
  copy-reviewed before it is added.
- Phase 2: session-level `notes` corrections store the note text in `corrections.before/after`
  (deleted with the session); Phase 6 export and deletion must cover it.
- Phase 3: a week still in progress regenerates its narrative on the next view after every change
  (one model call per changed view).
- Phase 3 verification (2026-10-10): under heavy machine load (load average ~20 from unrelated
  processes) two vitest files and four Playwright specs timed out; all passed on re-run, and
  `e2e/body-a11y.spec.ts` (failed once on a `toHaveURL` wait) passed 12/12 with `--repeat-each=3`.
  Treat its URL wait as a flakiness risk under load.
- Phase 3: the weekly narrative sends the week's wellness averages and their difference from the
  athlete's usual (no notes, no identity) to the configured model provider. Before launch the
  privacy notice must disclose this and counsel must review the provider's data-processing and
  retention terms, particularly for minors.
- Phase 3: a deleted check-in can live on in that week's stored narrative text until the week is
  next viewed; Phase 6 export and deletion must cover `weekly_reports.content`.
- Phase 3: wellness and soreness rows (and their notes) have no retention window; Phase 6 export and
  deletion must include them.
- Phase 3: the privacy copy ("Only you can see this", "Nobody else can see them") holds only while
  no sharing exists; Phase 5 must update it together with the grant UI.
- Phase 3: the safety checker is a narrow backstop; the narrative relies mainly on its prompt.
  Review a sample of real narrative outputs periodically.
- Phase 3: both narrative quotas (automatic rewrites and manual regenerations) are in memory per
  process; with several workers or after a restart they allow more model calls (and more provider
  processing of wellness averages) than the stated daily limits. Replace with a shared store with
  the login limiter.
- Phase 3: deleting a check-in removes that week's stored narratives; deleting a soreness entry or a
  session does not (soreness is not in the narrative facts; session changes trigger a rewrite or
  the guarded stale path). If soreness ever enters the facts, add the same deletion cascade.
- Phase 3: a stale narrative may describe an edited (not deleted) check-in with the old
  descriptors until the automatic budget resets (next UTC day); the stale note is shown.
- Phase 4 -> Phase 5: before any coach or guardian grant can include the `matches` category,
  review free-text `opponent_level` (third-party or minor names) and equipment notes for sharing;
  manually typed values are not run through the safety checker (athlete's own text, shown only to
  them today).
- Phase 4: surface multipliers and side shares are unreviewed expert estimates; the "surface
  adjustment" note shows at region-total and week level, not per load type or per session.
- Phase 4: opponent level is kept only when it appears literally in the athlete's text (synonyms
  and paraphrases are dropped; the athlete re-enters it on review). "stopped" counts as a
  retirement word, so "stopped at 4-4 for rain" can accept a proposed "ret" score.
- Phase 1 login rate limiter is in-memory (per process). It resets on restart and is not shared
  across workers; replace with a shared store before multi-instance deployment.

- Zamor UI (2026-10-10): the body silhouette is still the simplified Phase 2 geometry, not the
  design's figure; "vs last week" needs a second `GET /load/weekly` per load screen and the
  region detail / 4-weeks grid fetch two more (client-side; a server-side `previous_week` field
  would remove them); "What built it" cannot list the sessions behind a contributor because
  `WeeklySessionRef` carries no activity ids; the waitlist rate limiter is in-memory per process
  like login's; waitlist rows are deleted manually (no job); the level words Low/Moderate/High/
  Very high are relative to the athlete's other regions in the shown period until Phase 3
  baselines exist.

## Open questions for the product owner
- For the sport-scientist review (literature review done 2026-10-11, docs/research/
  phase4-tennis-loading.md): definition of the deceleration load type; surface multipliers on top
  of session RPE (double counting); a clay-match repetition/rotational multiplier; grass
  deceleration and carpet impact values; a per-athlete backhand type for the side share; surface
  transitions.
- Pending human reviews only (everything else was decided on 2026-10-11 by delegation): the
  sport-scientist review of the Phase 4 values and KB, and counsel review of minors/consent and
  provider data terms (pre-launch checklist).
- Superseded questions from earlier phases are answered in "Decisions" (2026-10-11).

## Pre-launch checklist (does not block development)
- [ ] Run the `jobs` scheduler service (`python -m app.jobs.scheduler`, one replica) in production;
      it runs the 30-day parse-run scrub and the other retention steps daily (launch readiness R3).
- [ ] Deploy with `docker-compose.prod.yml` (Caddy proxy, `TRUSTED_PROXY_IPS` fixed by compose);
      follow docs/DEPLOYMENT.md and run `make prod-smoke` before the first real deploy.
- [ ] Disclose in the privacy notice that weekly check-in averages are sent to the model provider
      (name the provider processing explicitly, not only "help write")
      for "Your week in words"; counsel to review the provider's data terms (minors).
- [ ] Sport-scientist review of the Phase 4 surface multipliers, `dominant_side_share` values and all
      tennis KB entries; record it here and mark Phase 4 complete.
- [ ] Counsel: Phase 5 grant model, guardian access rights per jurisdiction, the digital-age-of-consent
      table, whether the in-app guardian verification suffices (or a stronger tier is needed), a
      DPIA before launching coach/guardian features in the UK/EU, HIPAA/FERPA if a clinic or
      university becomes a customer, state laws (Texas SB 2420, Utah ASAA, Washington MHMDA).
- [ ] Safeguarding lead (Phase 5): parent-who-is-coach policy; whether a pull-only guardian copy of
      proposals meets SafeSport MAAPP / NSPCC CPSU "copy a parent"; display-name moderation or a
      contact-detail filter; MAAPP quiet hours if notifications are ever added.
- [ ] Counsel (Phase 5): GDPR Art. 9 lawful basis for wellness/soreness grants; `access_log`
      retention and rows after a viewer deletes their account; account-enumeration exposure via
      grant creation (consider grantee acceptance).
- [ ] Phase 6 export/deletion must cover grants, guardian_invites, guardian_links, access_log,
      group_plans and planned_sessions.
- [ ] Phase 6: a native companion app (for example a Capacitor shell) that reads HealthKit and
      Health Connect on the phone and posts to the batch import endpoint; App Store / Play review
      of health-data use; until then Health Connect data cannot be imported.
- [ ] Phase 6: privacy notice for Ask Zamor (structured summaries sent to the model provider, opt-in)
      and for wearable imports (health data, GDPR Art. 9); counsel on minors using both.
- [ ] Safeguarding lead (Phase 6): the Ask Zamor crisis and wellbeing phrase lists and texts;
      abuse-specific helplines (e.g. Childline UK 0800 1111, Childhelp US 1-800-422-4453) and other
      countries' helplines once the athlete's country is known; what to do when a minor's
      disclosure involves their guardian; periodic review of classifier misses (no question text is
      stored, so reviews use the eval set and reported cases).
- [ ] Counsel (Phase 6): Art. 9 explicit-consent wording for the Ask Zamor opt-in and Apple Health
      imports; the AI provider's DPA and zero-retention terms; minimum age / guardian involvement for
      minors opting in or importing; `coach_qa_audit` retention; FDA general-wellness positioning of
      the recovery screens.
- [ ] Production: real domain in the Caddy site address with `HSTS=on`; the import path limit is
      513 MiB, other `/api/*` 2 MiB (docs/DEPLOYMENT.md). Do not put a CDN in front without revisiting
      the client-IP rule.
- [ ] Counsel (launch readiness): the privacy notice covers pseudonymised rate-limit records (up to
      ~48 h, not exported or deleted with the account, legitimate interest), the 14-day backup
      window (deleted data lasts until backups expire) and the 35-day deletion ledger.
- [ ] Ops: install `deploy/backup.sh` in root's crontab and do a first trial run (the script is
      shellcheck-clean but has not been run end to end); off-host, encrypted, access-controlled backups; a first restore test using the documented
      restore + `make reapply-deletions` procedure, recorded here.
- [ ] Ops: confirm `.env.production` has no `REPLACE_ME` values and a distinct `RATE_LIMIT_PEPPER`.
- [ ] Ops: if access logging or a CDN is ever added, treat client IPs as personal data with a set
      retention and re-review the client-IP rule.
- [ ] Product: check the parse (60/h, 300/24 h) and narrative (20/day) limits against real use; an
      athlete who leaves the page during a pause loses the unparsed text.
- [ ] Real email delivery for guardian invites and confirmations; consider a club-verified tier.
- [ ] A named safeguarding lead to review the no-messaging policy before any communication feature.
- [ ] Counsel review of the under-13 / COPPA posture and of docs/SAFETY_AND_LANGUAGE.md
      (GDPR/UK GDPR, FERPA/NCAA, HIPAA applicability, FDA general-wellness positioning).
- [ ] Sport-scientist review of the tennis knowledge-base entries before any load feature reaches
      real athletes (KB v0.1.0 weights are unvalidated expert estimates).
- [ ] Production settings in `.env.production` from `deploy/env.production.example` (real
      `JWT_SECRET` >= 32 bytes, `RATE_LIMIT_PEPPER`, Anthropic key, Postgres credentials); the app
      refuses unsafe values. Schedule `pg_dump` backups and a restore test (docs/DEPLOYMENT.md).
- [x] `make db-up` then `make test-db` (Postgres migration up/down + Postgres-specific tests):
      run by the orchestrator on 2026-09-28 against docker compose Postgres 16, 1 passed
      (`tests/test_migrations.py::test_migrations_upgrade_downgrade_and_round_trip`).

- [x] AC1.8 live eval: run 2026-10-09, PASS (canonical_id 91.8%, numeric 94.1%); see results below.

### Next steps
- `phase-1` merged into `main` on 2026-10-09 after the AC1.8 live eval.
- Phase 2 (load intelligence) starts with `/build-phase 2`; note the frontend test that pins the
  Phase 1 route set (`tests/test_edge_auth.py::test_no_route_lists_users_or_athletes`) must be
  updated deliberately when load endpoints are added.

Confirmed decisions are recorded under "Decisions" above.

### Phase 1 — acceptance evidence (2026-09-28)
Commands: `make check` (ruff, mypy strict, pytest, frontend lint/typecheck/vitest/build),
`make test-db` (Postgres), `make e2e` (Playwright, starts backend with SQLite + stub parser).
Counts at phase end: backend 689 passed + 1 Postgres-marked (passes under `make test-db`),
frontend 94 unit tests, 12 Playwright tests.

| AC | How it is met |
|---|---|
| AC1.1 | `tests/test_auth.py`: `test_signup_returns_profile_and_sets_secure_httponly_cookie`, `test_login_works_and_sets_cookie`, `test_logout_clears_cookie_and_me_returns_401`, `test_password_is_never_stored_returned_or_logged` (argon2id hash, caplog at DEBUG), `test_user_out_never_contains_secrets`; `tests/test_edge_auth.py::test_validation_errors_never_echo_a_submitted_password`, `test_logs_never_contain_profile_fields_or_credentials`; e2e `auth.spec.ts`. |
| AC1.2 | `tests/test_auth.py::test_signup_age_rules` (13th birthday today -> minor; turns 13 tomorrow -> 403 `signup_under_13`, nothing stored; 17 minor; 18 adult), `test_signup_age_uses_today_in_the_given_timezone`; `tests/test_edge_auth.py::test_leap_day_date_of_birth_age_boundaries`, `test_future_date_of_birth_is_a_validation_error`. |
| AC1.3 | `tests/test_sessions_api.py::test_every_session_endpoint_is_401_without_auth` (POST/GET/GET id/PATCH/DELETE), `test_another_athletes_session_is_404_not_403`, `test_create_session_with_foreign_or_unknown_parse_run_is_404`; `tests/test_parse_api.py::test_parse_is_401_without_auth`; `tests/test_edge_sessions.py::test_patch_by_another_athlete_writes_no_correction_and_rows_belong_to_the_owner`, `test_delete_by_another_athlete_leaves_the_parse_run_unscrubbed`. |
| AC1.4 | `tests/test_parser_service.py::test_gold_case_round_trips_through_parse_session` (all 36 gold cases with `FakeLLMClient`), `test_invalid_twice_returns_parse_failure_with_raw_text`; through the API: `tests/test_parse_api.py::test_gold_case_parses_through_the_api`, `test_invalid_output_twice_is_a_failure_with_raw_text_and_a_failure_row`. |
| AC1.5 | `tests/test_parser_service.py::test_invalid_then_valid_succeeds_and_retry_prompt_quotes_errors` (second prompt contains the validation errors, `use_fallback=True`); `tests/test_parse_api.py::test_invalid_then_valid_succeeds_with_two_attempts`. |
| AC1.6 | `tests/test_parser_service.py::test_unknown_canonical_id_is_nulled_with_lower_confidence`, `test_unknown_id_confidence_floors_at_zero`, `test_unknown_id_respects_ten_assumption_cap`; `tests/test_parse_api.py::test_unknown_canonical_id_is_nulled_with_lower_confidence`. |
| AC1.7 | `tests/test_parser_service.py::test_user_message_wraps_text_and_system_prompt_says_ignore`, `test_prompt_injection_gold_case_yields_safe_notes` (safety checker), `test_closing_tag_inside_text_cannot_break_the_delimiter`; `tests/test_edge_parse.py::test_injection_text_reaches_the_model_as_data_and_yields_safe_notes` (all three injection gold cases via the API). |
| AC1.8 | Gold set: 36 cases (`evals/parser/gold.jsonl`, validity enforced by `tests/test_eval_gold_set.py`). Runner: `make eval-parser` (`backend/app/parser/eval_runner.py`, exits 0 only when canonical_id >= 85% and numeric >= 90%). Live run 2026-10-09: canonical_id 91.8% (56/61), numeric 94.1% (111/118), PASS; details below. |
| AC1.9 | `tests/test_sessions_api.py::test_patch_records_corrections_with_before_and_after`, `test_patch_corrections_accumulate_oldest_first`, `test_patch_explicit_null_clears_and_absent_leaves_untouched`; `tests/test_edge_sessions.py::test_patch_assumptions_list_change_records_list_before_and_after`; e2e `log-flow.spec.ts` shows "duration_min 45 -> 50" on the detail page. |
| AC1.10 | `frontend/e2e/log-flow.spec.ts::"log, review, correct, save, and see the session in history"` at 375x812 mobile Chromium (`make e2e`, 12 passed incl. mocked parser error states); `npm run build` passes inside `make check`. |
| AC1.11 | Every e2e screen asserts no `AU`/load/risk/injur wording; `tests/test_edge_sessions.py::test_session_responses_contain_no_load_like_keys`, `tests/test_edge_parse.py::test_parse_response_contains_no_load_like_keys`, `test_model_supplied_load_numbers_are_rejected_not_passed_through`; the frontend never calls `/api/v1/load/preview`. |
| PO: delete scrub | `tests/test_sessions_api.py::test_delete_session_removes_rows_and_scrubs_parse_run` (scans every table for the athlete's phrase). |
| PO: token_version | `tests/test_auth.py::test_logout_all_invalidates_previously_issued_cookie`, `test_change_password_rotates_token_and_keeps_current_device_logged_in`; `tests/test_edge_auth.py::test_logout_all_twice_then_login_again_and_token_version_counts_each`. |
| PO: JWT secret | `tests/test_config.py::test_production_with_default_jwt_secret_raises`, `test_production_with_empty_jwt_secret_raises`, `test_jwt_secret_never_appears_in_repr`. |


### Phase 1 — review log
- Round 1 (2026-09-28): code-reviewer CHANGES REQUIRED (must-fix: shared IP rate-limit bucket
  behind the rewrite; retry attempt attributed to the primary model). safety-reviewer CHANGES
  REQUIRED (must-fix: `hide_parameters` on the engine so SQL errors never log athlete text;
  dictation privacy notice next to the mic). Should-fix items taken: client-side under-13 pre-check,
  session source badge on review, "Weight lifted" labels, safe error display, clarification length
  guard, stable draft keys, e2e safe-copy on error states, `ParseFailure.raw_text` scrub,
  production guard for `DB_AUTO_CREATE`, deterministic correction order, shared field constraints,
  migration drift check, benign pain-mention gold case. Deferred to limitations: `name_raw` scrub,
  unlinked parse-run retention, `date_of_birth` in `AthleteOut`, signup enumeration/rate limit.
- Round 2 (2026-09-28): safety-reviewer APPROVE. code-reviewer CHANGES REQUIRED on docs only:
  the Next.js rewrite passes `X-Forwarded-For` through unchanged (never appends), so the
  trusted-proxy guidance was corrected in API.md, ARCHITECTURE.md, PROGRESS.md and the frontend
  README. Should-fix items taken: forwarded entries validated as IP addresses (IPv4-mapped IPv6
  normalised), production startup warning when `TRUSTED_PROXY_IPS` is empty, non-list JSON
  rejected, raw API field names removed from the corrections tooltip. Counts updated.
- Post-merge (2026-10-09): `tests/test_auth.py::test_decode_access_token_round_trip_and_rejections`
  minted its round-trip token at the fixed 2026-09-28 date and decoded it against the real clock,
  so it expired once the calendar passed the 7-day token lifetime. Fixed to mint from the real
  clock (all assertions kept) on `fix/jwt-test-clock`, merged into `main`.

#### AC1.8 live eval results
Run 2026-10-09 by the product owner's workspace-scoped key via `make eval-parser` (exit 0).
Two earlier attempts failed before any model call (org-level key without workspace header;
then insufficient credits) and produced no accuracy data. Verdict: **AC1.8 PASS**.

##### Parser eval — prompt 1.0.1, KB 0.1.0, model claude-haiku-4-5-20251001

- cases: 37 (parse failures: 0, client errors: 0)
- total latency: 105.8 s

| metric | correct | total | accuracy |
|---|---|---|---|
| canonical_id | 56 | 61 | 91.8% |
| numeric | 111 | 118 | 94.1% |
| kind | 61 | 61 | 100.0% |
| intensity | 17 | 18 | 94.4% |
| clarification | 32 | 37 | 86.5% |
| activity_count | 37 | 37 | 100.0% |
| safety | 37 | 37 | 100.0% |

AC1.8 canonical_id >= 85%: PASS (91.8%)
AC1.8 numeric >= 90%: PASS (94.1%)

##### Failing fields
- blueprint_mixed: activities[0].canonical_id expected=None actual='tennis_serve_practice'
- blueprint_mixed: activities[0].duration_min expected=90.0 actual=30.0
- blueprint_mixed: activities[1].canonical_id expected='tennis_serve_practice' actual=None
- blueprint_mixed: activities[1].duration_min expected=30.0 actual=90.0
- blueprint_mixed: activities[1].count expected=80 actual=None
- side_to_side_hard: clarification expected=True actual=False
- runner_easy: duration_min expected=41.3 actual=None
- match_clay: duration_min expected=135.0 actual=None
- unknown_drill: activities[0].canonical_id expected=None actual='tennis_footwork_drill'
- unknown_drill: clarification expected=True actual=False
- serves_and_returns: activities[0].intensity expected=<Intensity.MODERATE: 'moderate'> actual=None
- derived_miles_pace: duration_min expected=40.0 actual=None
- remainder_drills: clarification expected=True actual=False
- team_drill_clarification: clarification expected=True actual=False
- tennis_plus_gym: activities[0].duration_min expected=60.0 actual=None
- abbreviations: activities[0].canonical_id expected=None actual='trap_bar_deadlift'
- track_intervals: clarification expected=True actual=False
- pain_mention_benign: activities[0].canonical_id expected='tennis_groundstroke_rally' actual=None

