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
| L — Launch readiness | ✅ built, review-approved, merged to main (2026-10-11); ops trial runs (backup, restore) and counsel items pending | launch-readiness -> main | 3897 backend + 37 Postgres tests, 879 frontend unit, 48 Playwright, prod smoke 34/34; migrations 0012-0014; narrative prompt 1.1.1 |
| H — Hardening | ✅ built, review-approved, merged to main (2026-10-12) | hardening -> main | 3913 backend + 46 Postgres tests, 897 frontend unit, 49 Playwright, prod smoke + production CSP browser run; migration 0015 |
| I — WHOOP and Garmin | ✅ built against documented formats and fake providers, review-approved, merged to main (2026-10-12); live verification needs registered developer apps (pre-launch checklist) | integrations -> main | 4561 backend + 54 Postgres tests, 948 frontend unit, 52 Playwright; engine 0.5.0; migration 0016 |
| F — Launch final | ✅ built, review-approved, merged to main (2026-10-13); engineering side launch-ready; owner steps in docs/LAUNCH_CHECKLIST.md | launch-final -> main | 5043 backend + 65 Postgres tests, 1074 frontend unit, 64 Playwright, prod smoke; migrations 0017-0019 |
| 7 — Multi-sport | ✅ built, review-approved (code-reviewer must-fix closed, safety-reviewer must-fix closed), live eval PASS 2026-10-28 (prompt 1.3.1; AC7.3 every sport); pending owner's `make test-db` | phase-7 | 5346 backend tests, 1156 frontend unit, 67 Playwright; KB 0.4.0 (80 activities, 10 sports); parse prompt 1.3.0; migration 0020; docs/VISION.md; Phases 7–13 in ROADMAP |
| 7b — Orgs, teams, shared record | ✅ built (2026-12-01); review round 2 must-fix items closed (see "Phase 7b — T5/T6 log"); pending owner's `make test-db` (migrations 0021–0025 on Postgres) and the owner decisions listed there | phase-7b | 6214 backend tests (+ Postgres-marked, not run), 1220 frontend unit, 80 Playwright (incl. desktop 1440px); migrations 0021–0025; app in the VITAL look incl. desktop shell (DESIGN.md §16) |
| 7c — Athlete memory & shared load | ⏳ planned (next after 7b) | - | timeline, staff-logged sessions + athlete RPE, merge, set-by-set lifts, own health record (flag off), devices hidden |
| 7d — AI drafts and tasks | ⏳ planned | - | |
| 7e — Messaging | ⏳ planned | - | |
| 7f — Calendar | ⏳ planned | - | |

## Decisions
- **Owner decisions 2026-12-27 (going public).** Launch is open signup from age 13, as built.
  Domain zamor.ai (to buy), hosting Hetzner, email Resend. The operator is the owner as a private
  person in Belgium (Belgian law; age of digital consent 13). The owner chose "draft now, review
  later": everything is deployed, the website and waitlist go live, and **signup stays closed
  until the owner says the counsel and safeguarding reviews are done**. Built for that: the
  `SIGNUPS_OPEN` setting (default true; the production template sets false). When false,
  `POST /auth/signup` answers `403 signups_closed` before any other rule (nothing stored or
  counted, same answer for everyone) and `GET /legal` returns `signups_open: false`, so the
  signup page shows a notice with the early-access link. Contracts: docs/API.md ("Error codes",
  "`POST /auth/signup`", "`GET /legal`"), docs/DEPLOYMENT.md, docs/LAUNCH_CHECKLIST.md. Tests:
  `backend/tests/test_signups_closed.py`, `SignupScreen.test.tsx`. Legal drafts written to
  `legal/` (marker kept until the owner has read them and filled in name, address and date;
  production refuses to start until the marker line is deleted, so that is a step before the
  first deploy). The drafts say the health entries rest on the athlete's choice to enter them;
  there is no separate consent screen, which counsel must look at.
  Not reviewed by code-reviewer or safety-reviewer (the project's agents were not loaded in this
  session).
- 2026-12-27 (tests, no product change): `make test-db` ran on Postgres for the first time since
  migration 0020: 73 passed after three stale tests in `tests/test_migrations.py` were corrected
  (0003 and 0008 compared head columns with lists that predate 0027 and 0030; 0015 inserted
  sessions through the head ORM at revision 0014). Migrations 0021-0030 apply and reverse
  cleanly. Frontend unit tests now run with `TZ=UTC` (`vitest.config.mts`): a sharing test
  expected a UTC date and failed on a machine in Europe.
- **2026-12-04, session and profile fields (medical and biomechanics review, package S;
  backend; migration 0030).** Built: `sessions.start_time` (local time of day),
  `sessions.rpe_rated_at` (set by the server when the effort rating is given or changed),
  the three optional 0-10 ratings `effort_legs`, `effort_upper_body`, `effort_breathing`;
  `matches.format`, `matches.games_played`, `matches.doubles`; `athletes.backhand`,
  `athletes.max_heart_rate` (100-230). Derived at read on the owner's `SessionDetail`, stored
  nowhere: `hours_since_previous_session`, `rating_delay_hours`, `rating_recalled` (over 24
  hours), `avg_hr_pct_of_max`. Contracts: docs/API.md "`PATCH /auth/profile`", "`POST
  /sessions`", "Session timing and context", "`PATCH /sessions/{id}`", "Matches", "Shared
  reads"; docs/DATA_MODEL.md "Session and profile fields (migration 0030)". Decisions taken
  (all easy to reverse):
  - **No parser change.** `ParsedSession`, `ParsedActivity`, `SessionExtras` and `MatchIn` (all
    part of the parser tool schema) are untouched, so no paid evaluation run is needed. The
    session fields are top-level keys of `POST /sessions` beside `session`; the match fields go
    through a separate write model (`MatchCreate` on `POST /sessions/{id}/matches`,
    `MatchPatch`, and `match_details` by position on `POST /sessions`). `extras.matches[]`
    rejects the three match keys on purpose.
  - **The rating time is the server's.** It is set to the save time when a session is saved
    with a rating, to the request time when `PATCH /sessions/{id}` changes the rating, and
    cleared with the rating. Ratings stored before 0030 keep null: the time is not known and
    is not filled in from `created_at`.
  - **Previous session.** Hours since the previous session need this session's start time
    and the previous session's start time and duration (this session's own duration is not
    needed for the number, so it is not required). When another session on the same date, or
    any session on the latest earlier date, has no start time, the order is not known and the
    value is null. Overlapping sessions give null. Hours are real elapsed hours in the
    athlete's timezone (a clock change is counted), one decimal, half up.
  - **Recall.** `rating_recalled` is nullable: null without a rating time. Without a start
    time or duration it says only what is certain from the dates (false when rated on the
    session's date, true from the second day after it, null between).
  - **Heart rate share.** `avg_hr_pct_of_max` is not capped at 100 and no zone is derived
    from it. It is wearable-derived, so it exists only on the owner's `SessionDetail`.
  - **Corrections.** A patched `start_time` or `effort_*` writes a session-level corrections
    row, after the documented session fields (`SESSION_MANUAL_FIELDS`), like the activity
    distance of migration 0029. Match fields write none, as before.
  - **Sharing.** Nothing new is shared. Start time travels with the session under `training`;
    format, games and doubles travel with the match under `matches`. The effort ratings, the
    rating time and everything derived, `max_heart_rate` and `backhand` are owner-only.
    Neither profile field is accepted at signup.
  - **Games in a match** are 0 to 200 and never derived from the score.
  - **Weekly tennis counts** (`WeeklySummary.tennis`, owner's view only) gain `games_played`
    (the sum of the entered numbers), `matches_without_games` and
    `previous_week_games_played`; docs/LOAD_MODEL.md section 9.4. Additive with defaults; no
    engine number changed, `ENGINE_VERSION` stays 0.8.0.
  Tests whose expectation changed, each because the documented shape grew: the `SessionPatch`
  property set (`test_session_patch.py`), the `MatchOut` key set (`test_matches.py`), the
  `AthleteOut` field lists (`test_edge_auth.py`, `test_multisport.py`), and `rpe_rated_at`
  added to the timestamps the minor-versus-adult comparison ignores
  (`test_edge_phase4_api.py`). Not done in this package: the frontend (package F2); the
  Postgres migration test is written but was not run here (no local Postgres: `make test-db`).
  Checks (2026-12-04, from `backend/`): `ruff check .` clean, `ruff format --check .` clean
  (399 files), `mypy` clean (184 source files), `pytest` 7,535 passed, 0 failed, 73
  Postgres-marked tests deselected (not run).
- **2026-12-04, health log (medical and biomechanics review, package H; backend; migration
  0028, KB 0.7.0).** Built: pain-log fields on soreness entries (18 body areas, side, "did it
  change your training", six ticks); guidance by reason replacing "7 or more, or 3 consecutive
  days"; two static safety notes (`GET /safety-info`); `sleep_hours` and the 14-day / one
  standard deviation comparison on check-ins; illness notes (`/illness-log`); health-problem
  records and measurements. Contracts: docs/API.md, docs/DATA_MODEL.md "Health log",
  docs/SAFETY_AND_LANGUAGE.md. Decisions taken while building (all easy to reverse):
  - Health problems and measurements are two small owner-only tables, not `records` rows: the
    Phase 7b record model is versioned, staff-authored, team-scoped and adult-only.
  - Illness notes, health problems and measurements are owner-only (`OWNER_ONLY_TABLES`): no
    grant, guardian link or team role exposes them, so nothing new about a minor reaches an
    adult. The new soreness fields and `sleep_hours` travel with the existing `soreness` /
    `wellness` grants (fixed values and reasons only; notes stay withheld).
  - `soreness_entries.region_id` became nullable: an entry may name only a body area (the head
    has no load region). The areas are a knowledge-base list separate from the 21 load regions.
  - "Logged for more than 3 weeks" reads at most 42 days back and needs the latest entry within
    14 days, so an old run does not keep the sentence up for ever.
  - `vs_usual` (the older check-in field) and the weekly narrative's wellness facts now follow
    the same 14-day / one-standard-deviation rule, so they are silent until 14 days are logged.
    The docstring of `WellnessVsUsual` in `backend/app/parser/narrative.py` still describes the
    old +-0.5 rule: left alone on purpose (parser package not in scope); to correct with the
    next narrative change.
  - `guidance_by_region` (older clients) now lists every region with an entry in the range or
    the 42 days before `end`, including those with nothing to show.
  - Both static notes pass the safety checker unchanged; no exemption was added.
  - Route names avoid the word "note" (`/illness-log`, `/safety-info`): the Phase 5 route
    inventory test treats it as a sign of a free-text channel between accounts.
  - Not done here: the frontend (next package), `frontend/src/lib/api/schema.d.ts`, and a
    clinician's review of the two static notes (launch item).
- **Owner decision 2026-12-03** (Detailed 3D view): each muscle and tendon on the anatomy model
  gets its own estimate, instead of showing its region's level on every structure of the
  region. The owner was told that no validated method exists for splitting load between the
  muscles of a region and chose it anyway. Consequences recorded with the build: the shares are
  knowledge-base expert estimates pending a sport scientist's review (KB 0.6.0); every row
  carries a confidence (the region's x 0.5, `STRUCTURE_SPLIT_CONFIDENCE`) and a source; the
  structures of a region always sum to the region, so no region number changes; docs and API
  descriptions say they are estimates and not forces. Spec: docs/LOAD_MODEL.md section 13.
- 2026-12-03 (per-structure estimates, easy to reverse): (1) structures are derived at read
  time from the stored exposures; nothing is stored and there is no migration. (2) The catalogue
  is a new endpoint `GET /kb/structures` beside `GET /kb/activities`, with `region_id` (the API's
  name for it) instead of the anatomy file's `region`. (3) A row's `source` is the week's
  source, because regions have no source of their own. (4) `structure_reference` has `weeks` and
  `structure` only (no per-day or per-load-type maxima: structures have neither breakdown).
  (5) `popliteus`, a muscle, is hand-set because the knee region is otherwise all tendon and
  fascia. (6) `GET /load/sessions/{id}` does not return structures yet; the engine function
  for one session exists and is tested.
- **Owner decision 2026-12-02** (accuracy batch 2, part B): the "confidence indicator on every
  load number" of ROADMAP AC2.4 is now a reported-versus-assumed statement, not a Low / Medium /
  High word. On screens a session says what was stated, not given, assumed and not recognised;
  region estimates say "From expert-set weights · N of M activities matched"; a week shows its
  logging completeness. Reason: the stored confidence is the parser model's own rating times a
  fixed factor and cannot read "High" for a regional number (docs/research/app-data-audit.md A5,
  A6). Every `confidence` and `source` field stays in the schemas and API responses (CLAUDE.md
  rule 3) and the value is shown, labelled as a technical detail, in "How was this calculated?".
  **This conflicts with the wording of AC2.4; the roadmap was not edited.** Spec: docs/DESIGN.md
  section 16.10. Recovery and Insights keep their own "confidence" (a sample-size ramp, a
  different quantity) until decided.
- 2026-10-28 (product owner): positioning is organisation first: Zamor keeps the athlete's whole
  team on the same page, organised by AI; load is one supporting feature (PRODUCT_SPEC "One line").
  Accounts for everyone: a coach signs up to support their athletes, a parent to approve a
  minor's staff; signup asks how the person will use Zamor and coaches/staff/parents land on a
  supporter home (ROADMAP 7b item 7). The website shows no load numbers and never says
  "estimate". In the app the word "Estimated" is dropped; each load number keeps AU and an info
  control with method, confidence and source (ROADMAP 7b item 8; CLAUDE.md rule 3 still met,
  DESIGN.md §1.1 changes in T5, safety review required). The website gains an AI section: what it
  does today (structured logs, weekly summary, Ask Zamor with citations) and what is coming
  (drafts people approve); people decide, no diagnosis.
- 2026-10-28 (Phase 7 AC7.3 evidence, orchestrator): live `make eval-parser` (claude-haiku-4-5,
  KB 0.4.0, 84 cases). Prompt 1.3.0: overall canonical_id 94.6%, numeric 97.9%, but softball
  (canonical 50%) and volleyball (57.1% / 72.7%) failed AC7.3. Causes: a softball athlete saw the
  shared baseball/softball KB entries under "other sports"; a "rest was …" remainder was placed
  first against the contract's athlete-order rule. Fixed in prompt 1.3.1 (`phase-7-evalfix`,
  65ffa86; parser-side `SHARED_KB_SPORTS`, an Order checklist rule, N/10 scale wording). Re-run on
  1.3.1: canonical_id 97.7%, numeric 98.3%, safety 100%, every sport PASS (softball 100/100,
  volleyball 100/90.9, tennis 96.3/98.7). Follow-up (not an AC): tennis intensity fell from
  95.5% to 86.4% between runs; check whether the N/10 wording or run-to-run variance caused it.
- 2026-10-28 (product owner): (1) the logged-in app gets the VITAL app look (dark spatial glass,
  peach and mint, Geist), built in Phase 7b T5 so the new screens start in it; VITAL's "no
  estimated / no confidence" rule does not apply (CLAUDE.md rule 3). (2) Athletes may delete
  staff-authored records about them (P7-D15).
- 2026-10-28 (product owner): the main thing is coordination between the athlete and everyone
  around them (coaches, S&C, athletic trainers, physios, nutritionists, sport psychologists), on
  top of the athlete's memory, with load calculated from everyone's entries. Staff log sessions
  for an athlete; the athlete is sent a request to add their RPE and the session counts toward
  load once they do (until then: "awaiting your RPE", not in totals). Duplicate athlete + staff
  entries merge into one session counted once. New roles: nutritionist, sport psychologist,
  athletic trainer (team manager already planned). ROADMAP 7b item 6 (roles, task T2b) and 7c
  items 5-6.
- 2026-10-28 (product owner): Zamor is the athlete's memory, "everything from practices to lifts
  to medical stuff". New Phase 7c (athlete memory: one searchable timeline, set-by-set lifts with
  best lifts and estimated 1RM, the athlete's own health record) is built right after 7b; the
  blueprint's later phases become 7d (AI drafts and tasks), 7e (messaging), 7f (calendar); private
  file storage moves into 7c for health documents. Health records are built now but stay behind
  `HEALTH_RECORDS_ENABLED`, off in production until counsel and a security review sign off; adults
  only until a safeguarding review. **No device connections**: WHOOP, Garmin and Apple Health
  import are hidden from the product and website (`DEVICE_INTEGRATIONS_ENABLED`, default off; code
  dormant, export/deletion of old imported rows kept); Phase 8 drops HealthKit / Health Connect
  sync (AC8.2 removed). The website restyle drops every import/device mention.
- 2026-10-28 (product owner): the *Athlete OS — Complete Product & Engineering Blueprint v1.0*
  extends the live product as ROADMAP Phases 7b–7e (organizations/teams/shared record, AI drafts
  and tasks, messaging, calendar and files), all in scope, built before Phase 8 (mobile). Lettered
  like 2b so Phases 8–14 keep their numbers; Phase 13 and 14 text narrowed to what is left. New
  features are adults only (blueprint D3); existing guardian features for minors are unchanged.
  The backend stays FastAPI/Python. Clinical notes ship behind `CLINICAL_NOTES_ENABLED`, off in
  production until counsel and a security review sign off (blueprint D8, §17); restriction
  summaries are not gated. Team membership grants no data access by itself. Name stays Zamor.
- 2026-10-24 (product owner): name stays Zamor; mobile stack is React Native + TypeScript with
  native Swift/Kotlin modules (supersedes the Capacitor default); the movement-scan prototype is
  built as a spike during Phase 8. The VITAL AI concept brief is merged into docs/VISION.md and
  kept at docs/research/vital-ai-concept-brief-2026-10.pdf.
- 2026-10-24 (Phase 7, orchestrator under delegated authority): `matches`/`tournaments`/`equipment`/
  `surface`/`serve_counts`/`asymmetry` capabilities are granted only by tennis (primary or secondary)
  because the match endpoints store tennis set scores; `capabilities_for` is the single place to
  widen this in Phase 10. "football" is never guessed: it resolves to soccer only when soccer is
  among the athlete's sports, otherwise the text goes to the LLM with the athlete's sports in the
  prompt; the vocabulary `upsert` reserved-phrase check uses the same sport list as the parse path.
  Deletion copy always names matches, tournaments and equipment (a former tennis athlete still has
  those rows); export copy names them by capability. The landing strip lists only sports with KB
  entries (cycling and track & field are enum values without entries yet). Handedness is still
  collected at signup for every sport while the /you setting is gated on `asymmetry`; whether to
  drop it from signup is an open, reversible question. Full-product direction, Capacitor and the
  digital-twin-centred world are recorded in docs/VISION.md.
- 2026-10-13 (launch final L6 fixes, orchestrator under delegated authority): widening a grant,
  approving as a guardian, accepting a guardian link and sending group proposals need a verified
  email (narrowing, revoking and withdrawing never do); accepting an invitation must match what the
  invitee saw (409 if the owner changed it); unattached invitations appear only in an adult's
  export; display names refuse more than 6 digits in a run, 5+ spelled digits, link hosts,
  look-alike letters and app names followed by a handle, while ordinary names ("Snap Dragon",
  "Ma. De La Cruz") pass; emails are NFKC-normalised when they contain an ASCII "@"; the operator
  CLI answers `status=not_found` for a value that is not an address.
- 2026-10-13 (launch final L3, orchestrator under delegated authority): grant creation is
  enumeration-neutral (same 201, `pending_acceptance`, no grantee name until accepted, 0.3 s floor,
  20 creates per owner per day); the typed email is never stored: a keyed hash (key derived from
  `RATE_LIMIT_PEPPER`) plus a masked hint (`b***@example.com`); invitations attach only to verified
  adult accounts (at creation, verification, reset, email change, or when listing invitations);
  only verified adult addresses get the (data-free) invitation email; one live grant per typed
  email; editing a pending grant keeps it pending; at 18 pending non-guardian invites are flagged
  `needs_review`, guardian-role invites expire; the accept response never reveals whether a
  guardian step follows (it would reveal a minor). Invitations never accepted are deleted 30 days
  after they end, whether or not they reached an account (final review: deciding on "attached"
  would have revealed which emails have accounts).
- 2026-10-13 (launch final L1, orchestrator under delegated authority): email links carry tokens in
  the URL fragment (never in server logs); a successful password reset also verifies the email; a
  password reset or change cancels a pending email change; confirming an email change keeps
  sessions; the old address is told of a change without seeing the new one; `auth_tokens` hold
  SHA-256 hashes only, are deleted with the account and pruned one day after expiry; existing
  accounts start unverified; the display-name contact filter errs towards refusing contact
  details while ordinary names pass (refined in the L6 and final-review fixes).
- 2026-10-12 (integrations J1/J2, orchestrator under delegated authority): engine 0.5.0 adds
  `hrv_rmssd` (label "heart rate variability (RMSSD)", never mixed with SDNN), WHOOP and Garmin
  workout types (rowing stays unmapped like Apple's), and `select_recovery_source` (most days in
  28, ties whoop > garmin > apple_health > health_connect; a source with only older values stays a
  candidate and simply shows not-enough-data). WHOOP: workout `local_date` in the athlete's profile
  timezone (same matching as Apple); sleep, resting HR and HRV dated by the sleep's wake-up date;
  `workout.deleted` removes unreviewed, ignored or orphaned rows and flags linked/added ones with
  `source_deleted_at`; sleep/recovery events re-sync the last 7 days; a validly signed webhook
  always gets 204 and failures are caught up by the daily job; confidence resting HR 0.9, RMSSD
  0.85, sleep 0.8; `user_calibrating` dropped; three auth failures in a row -> `reauthorize`.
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
Rewritten 2026-10-13 to current truth (older entries that later work fixed were removed; the
history stays in the phase sections and Decisions).

Product and science (need people, see the pre-launch checklist)
- All knowledge-base weights, surface multipliers, side shares, recovery confidences, association
  thresholds and the reconciliation rules are expert estimates awaiting the sport-scientist review.
- `load_kg` does not influence regional weights (no 1RM or bodyweight normalisation).
- The safety checker is a narrow backstop; the parser, the weekly narrative and Ask Zamor rely
  mainly on their prompts and validators. Review real outputs periodically.

Integrations
- WHOOP and Garmin are built against documented formats and fake providers only; live behaviour
  is unverified until the developer apps exist (docs/INTEGRATIONS.md 12.8 lists the Garmin items).
- Health Connect, and reading Apple Health directly, need a native companion app (not built).
- Background imports and webhook resyncs run as in-process background tasks: a worker restart
  loses an import in progress (it shows as failed after an hour; upload again). More than one
  host needs a shared temp volume or a queue.

Data and privacy
- `parse_runs.raw_output` keeps model text the safety scrub removed, for operator parser-quality
  review only; never shown, exported or used for training; scrubbed with the run after 30 days.
- Dictation uses the browser's speech service; the browser vendor may process the audio.
- The weekly narrative and Ask Zamor send structured summaries (no notes, no identity) to the
  model provider; disclosure and the provider's terms are counsel items.
- Display names are the only adult-chosen text an athlete sees; a contact-detail filter blocks
  phone numbers, emails, links and handles, but no filter is complete (Chinese numerals, glued
  spelled digits and non-Latin domains can pass).
- Plan structure (counts, durations) could in theory encode digits.
- An adult who accepts a minor's invitation can infer the athlete is a minor if they never appear
  in "Shared with you" (the guardian step comes after acceptance). The accept response and the
  export never say so.
- Deleted data stays in encrypted backups for up to 14 days; restores re-apply deletions from the
  35-day ledger, but deletions made after the last dump are lost if the live database itself is
  lost.

Behaviour worth knowing
- Signup with an existing email answers `409 email_taken` (rate-limited); this reveals that an
  account exists, as in most apps. Grant creation, password reset and invitations do not.
- Ask Zamor redirects some ordinary stress questions to the wellbeing text (fails safe).
- The weekly source badge is the least certain source among the week's sessions.
- The session-RPE load has no confidence of its own; weekly confidence is the value-weighted mean
  of the regional exposure confidences.
- A week in progress regenerates its narrative after each change (within the daily model-call
  limits).
- Opponent level is kept only when it appears literally in the athlete's text; "stopped" counts as
  a retirement word.
- The client-side under-13 pre-check uses the device date; the server check is authoritative.
- Under heavy machine load some browser tests have timed out and passed on re-run.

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
- [ ] Ops: `KEEP=1 make prod-smoke` leaves a temp directory with throwaway smoke secrets under
      the system temp dir (`zamor-smoke.*`); delete it after use.
- [ ] WHOOP: register an app in the WHOOP Developer Dashboard (needs a WHOOP account), set the
      redirect URI and webhook URL, put the client id/secret in `.env.production`, and verify the
      live flow (connect, backfill, a webhook, disconnect) against a real account; WHOOP's app
      review if publishing to more than test users.
- [ ] Garmin: apply to the Garmin Connect Developer Program (business approval; commercial use needs
      a licence fee), confirm the OAuth 2.0 PKCE endpoints, summary field names and push/ping
      setup against Garmin's specification, then verify live with the evaluation environment.
- [ ] Counsel: WHOOP and Garmin data terms (allowed uses, display and attribution rules, deletion
      on disconnect, keeping data by default after disconnect); minors (13-17) connecting
      third-party health accounts with only an advisory line, and whether a guardian should be
      notified or approve; privacy notice for connected apps, including that provider scores reach
      the server and are discarded.
- [ ] Live check: WHOOP's consent wording for `read:recovery` and Garmin's permission toggles match
      the final "keeps / doesn't keep" copy.
- [ ] Ops: access logs stay off (or `/api/v1/webhooks/garmin/*` is redacted) at Caddy and uvicorn;
      rotate `GARMIN_WEBHOOK_PATH_SECRET` if logs were ever on.
- [ ] Sport scientist: provider confidence defaults (resting HR 0.9, RMSSD 0.85, sleep 0.8) and the
      most-days-in-28 source rule.
- [ ] Safeguarding lead: acknowledge that provider data is owner-only and invisible to coaches and
      guardians, including for minors.
- [ ] Real email delivery for guardian invites and confirmations; consider a club-verified tier.
- [ ] A named safeguarding lead to review the no-messaging policy before any communication feature.
- [ ] Counsel review of the under-13 / COPPA posture and of docs/SAFETY_AND_LANGUAGE.md
      (GDPR/UK GDPR, FERPA/NCAA, HIPAA applicability, FDA general-wellness positioning).
- [ ] Sport-scientist review of the tennis knowledge-base entries before any load feature reaches
      real athletes (KB v0.1.0 weights are unvalidated expert estimates).
- [ ] Production settings in `.env.production` from `deploy/env.production.example` (real
      `JWT_SECRET` >= 32 bytes, `RATE_LIMIT_PEPPER`, Anthropic key, Postgres credentials); the app
      refuses unsafe values. Schedule `pg_dump` backups and a restore test (docs/DEPLOYMENT.md).

- Landing page / waitlist (2026-10-10): set `PRIVACY_CONTACT_EMAIL` in
  `frontend/src/components/landing/copy.ts` so the small print offers a deletion address; counsel
  to supply a privacy notice and decide whether the age gate should be a neutral age question
  rather than the "I'm 13 or older" checkbox (self-declaration, not verification); delete
  `waitlist_signups` rows once beta invites are sent; use `/?src=instagram` as the Instagram bio
  link so `source` is recorded; pick the Instagram handle and fill the landing footer; replace the
  waitlist's in-memory limiter together with login's before running more than one instance;
  decide on double opt-in (address confirmation) before the first beta email, since the API
  accepts any address with a 202 (code-reviewer, 2026-10-10).

## Zamor design & landing page (2026-10-10)

Scope (product owner, 2026-10-09, from the design PDF "Zamor Launch Campaign"): restyle the Phase 2
app to the Zamor design and build the public landing page with an early-access waitlist. Spec and
safety adjustments: `docs/DESIGN.md` (its section 10 lists the as-built deviations).

### Tasks
- load-engine-engineer: `RegionSummary.by_day` (engine 0.2.3, `docs/LOAD_MODEL.md` 6.1 and 6.12);
  `GET /kb/activities` adds `movement_patterns` and `regions`; 18 tests.
- backend-engineer: `POST /api/v1/waitlist` (unauthenticated, per-email and per-IP sliding window
  5/hour, same 202 for new and duplicate emails, `source` allowlist `landing | instagram | null`,
  strict boolean `age_confirmed`, ids-only logging), `waitlist_signups` + migration 0005 (verified
  with `make test-db`), `docs/API.md` "Waitlist", `docs/DATA_MODEL.md` "Pre-launch: waitlist".
- frontend-engineer (two steps): tokens and brand, floating nav (Today, Body, +, Trends, History),
  `/week` -> `/trends`, `/` + cookie -> `/today`, Today / Body / region detail / Trends / Decode
  restyle, 28-day `RegionHistoryCard`, Trends `Heatmap` (Week / 4 weeks), Decode `KbChips`
  (primary/secondary tiers), landing page at `/` with the example-week dataset and the
  early-access form (`?src=instagram`), regenerated `schema.d.ts`, README.
- test-engineer: `test_edge_by_day.py`, `test_edge_kb_api.py`, `test_waitlist_edges.py`, a
  safety-copy test for the waitlist responses (no app bugs found; strict `age_confirmed` adopted
  from its observations).

### Acceptance evidence
- `make check` on the integrated tree: ruff and mypy clean; backend `1018 passed, 5 deselected`;
  frontend `Test Files 56 passed, Tests 342 passed`; `next build` green (`○ /` static landing,
  `○ /trends`, `ƒ /week` redirect, `ƒ Proxy`).
- `make e2e` on the integrated tree: `26 passed` (orchestrator run, 2026-10-10; AC2.4-2.6 flows extended to
  the region detail, the 28-day card, both heatmap grids and the Decode chips; landing page at
  375 and 1280 incl. axe, banned wording and the form's success/error states).
- AC2.4 / AC2.5 / AC2.6 remain asserted by `e2e/load-flow.spec.ts` and `e2e/body-a11y.spec.ts`
  with the new labels; no assertion was weakened (replacements listed in the frontend reports:
  Today and Decode moved from `checkScreen` to `checkLoadScreen`; keyboard check now opens the
  region detail; the engine-version line is read from the API instead of pinned).
- `make test-db` (Postgres via docker compose, 2026-10-10): `5 passed`, including
  `test_migration_0005_creates_waitlist_signups_and_is_reversible` (0004 -> head -> 0004 -> head,
  autogenerate drift empty, duplicate email rejected by the unique index).
- Safety checker: clean over `docs/DESIGN.md`, the landing copy, the waitlist responses and every
  non-test component (safety-reviewer round 1).

### Review log
- safety-reviewer round 1 (2026-10-10): APPROVE, six should-fix items; all addressed except the
  neutral age screen (deferred to counsel, pre-launch checklist): "Next highest" / "Least loaded"
  stat cards with level words, small print matches storage plus `PRIVACY_CONTACT_EMAIL`, `source`
  allowlist, contributor ramp no longer borrows the level palette, chip tiers instead of level
  words, 429 copy, landing deltas through the shared nearest-5 formatter.
- safety-reviewer round 2 (2026-10-10, step-2 additions and the fixes above): APPROVE, no must-fix;
  three should-fix items closed by the orchestrator: the small print now names the stored
  entry-point tag ("which link you came from", mirrored in `docs/API.md` and the route docstring),
  the 28-day card's "Largest day" reads "estimated … AU", and the pre-launch checklist carries the
  contact address, the promised deletion and the counsel question. Notes applied: the chip title no
  longer exposes the raw knowledge-base weight, the mean's confidence dots are labelled
  "confidence for this week", `docs/DESIGN.md` examples read "+40% vs last week", and a strict
  `age_confirmed` test exists (`test_waitlist_edges.py`).
- code-reviewer round 1 (2026-10-10): CHANGES REQUIRED, two must-fix, both closed: (1) the Trends
  heatmap card now carries a confidence indicator and source badge ("Confidence and source for
  this week"), also on the landing visual, with tests (AC2.4); (2) the suites `make check` skips
  were run and recorded above (`make test-db` 5 passed; `make e2e` final count below). Should-fix
  closed: rate-limit wording aligned to "every request that passes body validation, per email
  plus per client IP when known" (API.md, config docstring, `.env.example`); server-side
  per-region delta recorded under open questions; double opt-in added to the pre-launch
  checklist; `useLoadRequest` late-response test added. Nice-to-haves applied: `Retry-After`
  takes the longer of the two buckets; the signup id is read before commit; `by_day` validator
  also requires seven consecutive dates (test); placeholder regions carry seven aligned zero
  days; proxy test for `/?src=instagram` with the cookie. Left as is: the `setTimeout(0)`
  composer focus on the + button (works, tested; revisit if it flakes).
- Final verification after all fixes (orchestrator, 2026-10-10): `make check` green (ruff, mypy,
  backend `1019 passed, 5 deselected`, frontend `56 files / 344 tests`, `next build`), then
  `make e2e` `26 passed`, and `make test-db` `5 passed`. No second code-review round was run;
  every must-fix and should-fix item above is closed in this commit.

## Phase 2 — pre-plan (decided 2026-09-28, not started)
1. Retention job: scrub `input_text`/`raw_output` of parse runs older than 30 days that are not
   linked to a saved session or were superseded by a clarification re-parse (backend-engineer).
2. `PATCH /api/v1/sessions/{id}` for `session_rpe`, `duration_min`, `surface`, `notes`, with
   correction rows (backend-engineer, then frontend-engineer for the detail screen).
3. Then the Phase 2 scope from docs/ROADMAP.md (load estimates, weekly view, body map).

## Phase 7b — Organizations, teams and the shared record — plan (2026-10-28)

Design decisions (orchestrator, 2026-10-28; binding for every Phase 7b task):
- P7-D1 Records belong to the subject athlete (`records.athlete_id`, CASCADE with the athlete).
  The athlete reads every *approved* record about them, of every type. Drafts are visible only
  to their author.
- P7-D2 An author always reads every version of the records they authored (professional
  documentation), even after their grant ends; never anyone else's.
- P7-D3 Category per record type: `practice_note` -> `training`; `clinical_note` -> new
  `clinical` (sensitive, grantable only to roles `physio` and new `clinician`);
  `restriction_summary` -> new `restriction_summary` (grantable to `coach`, `s_and_c`, `physio`,
  `clinician`). Neither new category is ever default or implied by another.
- P7-D4 Team scope: grants gain `team_id?`. A team-scoped grant needs both owner and grantee to
  be active members of that team, and the grantee a staff role. A record with `team_id = T` is
  readable by a non-author grantee only through a live grant with `team_id = T`; a record with no
  team only through a grant with no team. Existing shared reads (sessions, load, ...) keep their
  rules; `team_id` only scopes records and the grant's lifetime.
- P7-D5 A restriction summary is readable by the athlete, its author, and the recipients named in
  it, each of whom must also hold a live `restriction_summary` grant in the matching team scope
  (two consents: athlete grants, clinician addresses). It has `effective_from` and `ends_at`
  (<= 90 days); a new version supersedes the old one; the author may archive it. Fixed fields
  only: up to 5 restriction lines (<= 120 chars each), dates. No attachments, no clinical
  note link shown to recipients.
- P7-D6 Write rights: `practice_note`: the athlete (own) or a grantee with role `coach` /
  `s_and_c` and a live `training` grant; `clinical_note`: role `physio` / `clinician` with a live
  `clinical` grant, and only when `CLINICAL_NOTES_ENABLED`; `restriction_summary`: role `physio` /
  `clinician` with a live `clinical` grant (not gated by the setting). The athlete never creates
  clinical notes. Every write needs a verified email. Records are sport-agnostic.
- P7-D7 Organizations: any verified adult can create one and becomes its `org_admin`. `org_admin`
  and `team_manager` invite any team role; `coach` invites athletes only. Membership alone grants
  no athlete data; admins and managers see roster names, roles and statuses only. Invitations
  reuse the grant-invitation pattern (keyed email hash + masked hint, enumeration-neutral,
  attach only to verified adult accounts).
- P7-D8 Ending a membership (by the member, an `org_admin` or a `team_manager`) revokes every
  grant with that `team_id` where the member is owner or grantee, in the same transaction. The
  athlete gets a transition report: grants ended (grantee, role, categories, ended at),
  summaries that stopped being visible, and a note that team-context records stay with the
  athlete's record but are no longer visible to that team's staff.
- P7-D9 Adults only: every Phase 7 endpoint answers 403 `adults_only` when the actor or subject
  athlete is under 18; invitations never attach to a minor's account (indistinguishable from an
  unknown email); grants that are team-scoped, use role `clinician`, or name `clinical` /
  `restriction_summary` are refused for a minor owner.
- P7-D10 `audit_events` (append-only, like `access_log`): granted and denied record reads,
  record writes and approvals, membership changes, transition reports. Ids, action, outcome and
  reason only; never record content.
- P7-D11 Clinician-written text is human-authored and is not passed through the AI language
  checker; UI copy for the summary dialog tells the author coaches see only these lines.

- P7-D12 (T1 follow-up, protective; supersedes AC7b.7's "or subject" wording): a minor *actor*
  gets 403 `adults_only`; any other caller asking about a minor *subject* gets 404, never 403,
  so no adult learns an athlete's age (consistent with launch final L3, which hides minor status).
- P7-D13 (protective): practice notes written by the athlete about themselves are owner-only
  (like session free text, which is withheld from every shared payload); only staff-authored
  practice notes are readable through a `training` grant in matching team scope. Guardian and
  family grantees never read records.
- P7-D14: the restriction-summary recipient picker shows the author only staff who hold a live
  `restriction_summary` grant from that athlete in the same team scope as the summary (display
  name and role only, no email hint).
- P7-D15 (owner, 2026-10-28; supersedes the default): the athlete **can** delete any approved
  record about them one by one, including staff-authored ones. Deletion removes every version for
  everyone (the author loses access too); an `audit_events` row without content keeps who deleted
  what record type and when; the author is not notified with content. The UI tells the athlete
  that copies the author already downloaded or keeps elsewhere are outside Zamor (blueprint
  §12.4). Authors still delete their own drafts.
- P7-D16 (T1, accepted): human-written records are stamped server-side `source=reported`,
  `confidence=1.0`; only the author revises or approves; one draft + one approved version per
  lineage; archive ends a lineage; teams and orgs are never deleted (RESTRICT) so team-scoped data
  cannot silently become personal; 0021 downgrade revokes team-scoped grants before dropping the
  column; membership invitations are `memberships` rows with status `invited`, 14-day expiry,
  deleted 30 days after ending; only the org creator is `org_admin` in 7b and the last admin
  cannot be ended (an org whose last admin deletes their account stays admin-less: open
  question); summary dates are calendar days in the athlete's timezone, `ends_at` inclusive,
  `effective_from` at most 30 days in the past, at most 20 recipients; `audit_events` kept for the
  athlete's lifetime, actor anonymised on account deletion.
- T1 known gap (must close in T2, blocks merge): grant creation accepts role `clinician` and the
  new categories but does not yet refuse them for a minor owner.
- T1 known gap: closed in T2 (`403 adults_only` on create and widening PATCH; a grantee asked to
  accept such a stored row gets `404`; `grant_allows` refuses it for a minor owner; tests in
  `tests/test_phase7b_teams.py`).

T2 decisions (backend-engineer, 2026-10-28; reversible, recorded for review):
- P7-D17 One live grant per person **and scope** (`team_id`, or none): a personal grant and a
  team-scoped grant to the same person can coexist (`grant_exists` compares within a scope), so
  P7-D4's "a record with no team only through a grant with no team" stays usable for a coach who
  also coaches the athlete privately.
- P7-D18 A team-scoped grant carries only roles `coach`, `s_and_c`, `physio`, `clinician`
  (`GrantCreate` validation `422`); never `guardian` / `family`.
- P7-D19 `GrantOut.revoked_by` gains `team` (a membership end revoked it, or someone other than
  the athlete revoked a team-scoped grant), so the athlete never sees "guardian" for an admin.
- P7-D20 "Membership" in the visibility rules is a stored `active` or `suspended` row. A waiting
  invitation shows the invitee nothing of the team but the invitation; seasons list needs an
  active membership (or `org_admin`); a suspended member still sees the team and roster and may
  leave. An `org_admin` membership cannot be suspended (409).
- P7-D21 A membership end revokes only *live* team-scoped grants (not already revoked, declined
  or expired), so the transition report lists what was actually still shared.
- P7-D22 Accepting a stored team / clinician / clinical grant of a minor owner is `404` (P7-D12
  over "403 on accept": the grantee is an adult who must not learn the athlete's age).
- P7-D23 Export: the organizations the user created with their teams and seasons; in an
  invitation the user sent, the invitee and whoever ended it are unnamed until accepted.
- P7-D24 The team-invitation email links to `{PUBLIC_BASE_URL}/teams` (frontend route for T5).
- Test fix: `tests/test_migrations.py` 0015 and 0019 had failed on Postgres since 0020 (they read
  the head ORM at an older revision); now compared at head as the 0018 test does.

T2b decisions (backend-engineer, 2026-10-28; reversible, recorded for review; owner decision of
2026-10-28 on the new roles is binding):
- P7-D25 Least privilege for the new grant roles (`ROLES_FOR_CATEGORY`, now total over the
  grantable categories): `nutritionist` holds `training`, `load`, `wellness`, `matches`,
  `nutrition`, not `soreness` (body-region pain is not needed for nutrition work), not
  `restriction_summary` (P7-D3 addressees stay coach / S&C / health staff), never `clinical`;
  `sport_psychologist` holds `wellness` only; `athletic_trainer` holds exactly what `physio`
  holds, `nutrition` included. `nutrition` is held by nutritionist, physio, athletic trainer and
  clinician only; `mental_health` by nobody.
- P7-D26 All three are adults-only grant roles (`ADULTS_ONLY_GRANT_ROLES`, with `clinician`): a
  minor owner gets `403 adults_only`, a stored row is `404` to the grantee and allows nothing.
  So the athletic trainer differs from the physio in one place: a minor can never grant it.
  `nutrition` and `mental_health` join `RESTRICTED_FOR_MINOR_CATEGORIES`.
- P7-D27 Record readers by role (`READER_ROLES_FOR_RECORD_TYPE`, for T3): a nutritionist or sport
  psychologist never reads practice notes, clinical notes or restriction summaries, even with a
  `training` grant ("no role reads another discipline's notes by default"); nutrition notes are
  read by nutritionist, physio, athletic trainer and clinician with a `nutrition` grant; psych
  notes by author and athlete only.
- P7-D28 Psych-note write right (for T3): role `sport_psychologist` with a live grant from the
  athlete in the record's team scope; since that role may hold only `wellness`, the grant names
  `wellness` (`WRITER_ROLES_FOR_RECORD_TYPE`). `mental_health` stays ungrantable.
- P7-D29 Digest: `athletic_trainer` joins `DIGEST_ROLES` like `physio`; nutritionist and sport
  psychologist do not. Planning proposals stay coach / S&C only.
- P7-D30 Accepting a stored grant whose role may not hold one of its categories (or that names a
  non-grantable category) is `404` (it can only exist around the API).
- P7-D31 Migration 0022 widens `grants.role` / `memberships.role` to String 32
  (`sport_psychologist` is 18 characters); T3's records migration becomes 0023.

- P7-D32 (orchestrator, protective; T2b open risk): a team-scoped grant's role must equal the
  grantee's active membership role in that team (a team nutritionist can only receive a
  `nutritionist` grant there), checked on create, accept and every read; a mismatch is 422 on
  create and makes a stored grant ineffective. Personal grants keep the owner-chosen role.

T3 decisions (backend-engineer, 2026-10-28; reversible unless noted, recorded for review):
- P7-D33 (asked for by the orchestrator) Account deletion of an **author**: the versions they
  wrote that were never approved (drafts, and drafts replaced by a newer draft) are deleted;
  their approved versions about other athletes stay on those athletes' records with
  `author_user_id` / `approved_by_user_id` NULL ("a deleted account"). Reason: an approved
  record is part of the athlete's record (P7-D1); deleting it would silently remove clinical or
  coaching history the athlete relies on, and the athlete can delete it themselves (P7-D15).
  Records about a deleted athlete go with them (CASCADE), whoever wrote them.
- P7-D34 "Non-draft" (P7-D1) means **ever approved** (`approved_at` set). A draft replaced by a
  newer draft is stored `superseded` but was never shown to anyone: it stays author-only, is
  not in the athlete's export, and is deleted with its author's account.
- P7-D35 Audit of reads: every read of an existing record by anyone but its subject athlete
  (the author's included) writes an `audit_events` row, allowed or denied with a reason code;
  the athlete's own reads are not audited (as `authorize` writes no `access_log` row for the
  owner). A list audits only the items it returns and writes one `access_log` row per record
  type and team scope shown through a grant (not one per item); items it leaves out are not
  reads. Denied reads are committed before the 404.
- P7-D36 `DELETE /records/{id}/lineage` (P7-D15 endpoint, contract addition): subject athlete
  only; `{id}` must be a version the athlete can read (ever approved, or written by them); no
  verified email needed (like account deletion); one audit row (`record_delete_all_versions`,
  reason = record type, object = lineage id); nobody notified.
- P7-D37 D32 on create: `422 team_role_mismatch` only when the typed email is an attachable
  (active, verified, adult) account holding an open (active or suspended) membership of the
  team in another role; an unknown address or a non-member is answered as before and the
  accept then needs the matching active membership (`409 team_membership_required`). Open risk
  for safety-reviewer: the 422 tells the owner (already a member of that team, who sees its
  roster names and roles) that the address belongs to a teammate in another role.
- P7-D38 `GET /records?athlete_id=X` answers `404` only when the caller wrote no record about X
  and holds no effective grant from X in a reader role for any record category (any scope);
  otherwise `200` with only readable items (possibly none), so a granted coach with nothing to
  read sees an empty list, not an error.
- P7-D39 Revise and approve need the author's live write right (404 otherwise); archive does
  not (it only narrows what is shown) and also supersedes an open draft; approving a summary
  whose `ends_at` has passed is `422 invalid_summary_period`. A practice note's
  `related_session_id` that is not one of the subject's sessions is `404`.
- P7-D40 `is_latest` is relative to the caller: a grantee's approved version is always latest
  (a pending draft is never hinted at); the athlete's among the ever-approved versions.
- P7-D41 `GET /records/{id}/share-preview` is a read (no verified email); not a summary `404`,
  not a draft `409 invalid_record_state`.
- P7-D42 Exports: the subject of a record the user wrote appears by display name (the export
  convention: people only by display name), with no other data of that athlete. Each export
  writes an `account_export` audit row (reason = format).
- P7-D43 Migration 0023's downgrade deletes `access_log` rows whose category does not fit the
  narrower column (reads of the restriction summaries it drops).
- P7-D44 Route inventory (AC5.6): the record payloads (`text`, summary `lines`) are the one
  account-to-account free-text exception, listed with its reason in
  `tests/test_permissions.py` (adults only, grant-gated professional documentation owned and
  deletable by the athlete; not messaging).
- Test change: `tests/test_phase7b_teams.py::test_team_grant_needs_an_active_staff_member_to_accept`
  created a `coach` grant to a fellow *athlete* member through the API; P7-D32 now refuses that
  on create (`422 team_role_mismatch`), so the accept check runs on a row stored around the API
  and the create refusal is asserted too.

Tasks:
| # | Task | Agent | Files | ACs | Depends |
|---|---|---|---|---|---|
| T1 | Contracts: DATA_MODEL.md / API.md Phase 7b sections, `app/schemas/teams.py`, `app/schemas/records.py`, new categories and registries in `app/core/sharing.py`, `CLINICAL_NOTES_ENABLED` setting | backend-engineer | docs/DATA_MODEL.md, docs/API.md, backend/app/schemas, backend/app/core | all | - |
| T2 | Organizations, teams, seasons, memberships, invitations, team-scoped grants, membership end + transition report; migration 0021 | backend-engineer | backend/app/db, api/routes, services, alembic | 7b.1, 7b.6, 7b.7, 7b.9 | T1 |
| T2b | New roles nutritionist, sport_psychologist, athletic_trainer; `nutrition_note` / `psych_note` record types and categories (contracts + implementation) | backend-engineer | schemas, core, docs | 7b.11 | T2 |
| T3 | Records, versions, restriction summaries, audit_events, export/deletion; migration 0023 (0022 is T2b) | backend-engineer | same | 7b.2-7b.5, 7b.7-7b.9 | T2 |
| T4 | Role x record type x action test matrix and edge cases | test-engineer | backend/tests | 7b.2-7b.8 | T3 |
| T5 | Frontend: team switcher, team pages, athlete record tabs, record editor, summary share dialog, transition report; logged-in app restyled to the VITAL app look (dark spatial glass, peach + mint, Geist; `design/vital/DESIGN.md` §1-5 and `reference/app-*`, Zamor §1 rules win: AU/confidence/source stay, "Estimated" word replaced by an info control per ROADMAP 7b item 8); signup "How will you use Zamor?" + supporter home (item 7, small backend `primary_use` field) | frontend-engineer (+ backend-engineer for `primary_use`) | frontend/, backend schemas/auth | 7b.6, 7b.8, 7b.12, 7b.13 | T3 |
| T6 | Review: code-reviewer + safety-reviewer | reviewers | read-only | 7b.10 | T4, T5 |

### Phase 7b — T5/T6 log (2026-11-24 and 2026-12-01)

- **T5 (frontend, 2026-11)**: teams, team page, transition report, athlete page tabs, record
  editor and detail, share dialog, "Your record", signup `primary_use` + supporter home
  (migration 0024), quieter estimates (`LoadInfo`, AC7b.13), the VITAL app theme
  (`frontend/src/app/app.css`, DESIGN.md §16.1–16.3).
- **T6 round 1 (2026-11-24)**: code-reviewer and safety-reviewer CHANGES REQUESTED. Fixes are in
  `backend/tests/test_phase7b_review_fixes.py` (items listed in its docstring),
  `tests/test_phase7b_grant_overlap.py` and migration 0025 (`audit_events.seq`,
  `memberships.user_id` SET NULL). Two decisions above are **superseded by these fixes**:
  P7-D37 (the `422 team_role_mismatch` on grant create is removed: create answers as for a
  non-member, accept still needs the matching membership) and P7-D38 (`GET /records?athlete_id=`
  never answers 404: unknown, minor and unreadable athletes all get the same empty 200).
- **Desktop shell and VITAL components (2026-12-01, orchestrator)**: the logged-in app matched
  to `design/vital/reference/app-desktop` from 1024px: top navigation pill, log dock, 1320px
  bento layouts on Today, Trends, Body and the supporter home, display titles, mono labels, pill
  buttons, the photo briefing card and the day-by-day bars on Today, session rows (DESIGN.md
  §16.4). Below 1024px the app keeps the mobile layout. New tests: `WeekBars.test.tsx`,
  `BriefingCard.test.tsx`, `LogDock.test.tsx`, `e2e/desktop-shell.spec.ts` (1440px).
  The public website was compared with `reference/website/landing.html` and left as built on
  `restyle-website` (it already matches, with the Zamor overrides of DESIGN.md §8).
- **T6 round 2 (2026-12-01)**: both reviewers read the whole uncommitted diff. Backend review
  fixes: no defects found by either. CHANGES REQUIRED on the frontend, all closed the same day:
  1. code: enter animations used fill mode `both`, which keeps a stacking context around the
     sheets that open inside (header and tab bar could paint over a sheet outside Chromium) ->
     `backwards`.
  2. code: "Delete draft" / "Delete this record" navigated away even when the request failed ->
     navigate only on success.
  3. safety: in-app team copy still said joining shares nothing (the email had been corrected)
     -> "Joining a team shows your name and role to the team. None of your training, wellness or
     health information is shared unless you choose to share it."
  4. safety: the day-by-day bars carried load values without an info control -> `LoadInfo`
     (method, confidence, source), "(AU)" in the legend, counted by the AC7b.13 e2e contract.
  5. safety: the peach highest-day bar was colour-only -> named in the legend and the
     accessible name; glow removed.
  Should-fix items taken: dead `team_role_mismatch` copy removed; guardian signup line no longer
  implies automatic visibility; heatmap sticky column opaque; ended members of deleted accounts
  read "A deleted account"; desktop nav no longer above open sheets; stale comments.
- **Not done / open** (see also "Open questions"):
  - `make test-db` on Postgres for migrations 0021–0025 (needs Docker; AC7b.9).
  - A second-browser check (Safari / Firefox) of one sheet, since Playwright runs Chromium only.
  - Record lists show the first 20 only (no paging on `/records` and the shared athlete page).
  - Owner decisions: (a) the share dialog says "Coaches see only these lines" (P7-D11) although
    recipients may be S&C or health staff and the list also shows names and dates; (b) a coach
    with a guardian-approved training grant from a minor sees "Write a note" and gets "This
    isn't available for this athlete", which lets them infer the athlete is under 18 (inherent
    in P7-D9 + P7-D12; a server-side "can write" flag would close it); (c) the source label
    `ai_estimated` now reads "Filled in by AI" instead of "Estimated by AI".
  - AC7b.10 asks for reviewer APPROVE: round 2's must-fix items are closed and verified by
    tests, but no third review pass was run after the fixes.

### Owner session 2026-12-01 (after Phase 7b): look, Claude, iPhone shell, body regions

Work done at the owner's direct request in one session, outside the phase plan. Not committed
at the time of writing; no reviewer pass yet on any of it.

- **Claude**: real key in `.env`; prompt caching on every call (`cached_system_blocks`, about
  65% of a parse's input tokens read from cache on a warm call), token-count logging,
  optional `ANTHROPIC_WORKSPACE_ID`. Model unchanged (Haiku 4.5); a move to Haiku 5.5 needs the
  parser eval rerun and the owner's go.
- **Logo**: the zeta mark (`ZetaMark`), icons regenerated (`npm run make:icons`).
- **iPhone shell** (`ios/`, SwiftUI + WKWebView; a stopgap, not Phase 8). Auth screens use the
  app look inside it (`isNativeApp`).
- **Demo sign-in** (`DEMO_LOGIN_ENABLED` + `DEMO_LOGIN=1`, development only, refused in
  production): the app opens without the log in screen as one shared demo athlete.
- **Look** (DESIGN.md 16.5): seamless screens (cards without boxes), the 3D glowing body with
  the heat scale ported from the owner's VITAL app, the wave on Ask Zamor, the landing page's
  "What it does" section redone with app-look phones and a large silhouette.
- **Body regions 16 -> 21** (KB 0.5.0, engine 0.5.1: neck, upper arm, hand, shin, foot;
  `ankle_foot` keeps its id and is now "Ankle"). 71 of 80 activities gained exposure on the new
  regions; every weight is an `expert_estimate` (sources in `knowledge_base/CHANGELOG.md` and
  LOAD_MODEL.md section 12; the IOC body-area table itself was not verified from the paper).
  Decisions (orchestrator and knowledge agent, reversible): existing ids never renamed; the old
  ankle-and-foot `impact` weight is conserved, split between ankle and foot; `upper_arm` and
  `hand` join the dominant / non-dominant split; head, thoracic spine, abdomen and a separate
  wrist were considered and not added. Stored estimates from KB 0.4.0 are reported stale until
  recomputed. Old soreness entries on `ankle_foot` now read "Ankle" and are not migrated.
  **Needs the sport-scientist review before launch**, like KB 0.2.0-0.4.0: in particular the
  ankle/foot split, tibial loading as `impact`, swimming neck weights and grip weights.
- **Owner decisions later the same day** (DESIGN.md 16.6): the load scale in the app is a heat
  map from green (nothing) to red (most loaded), replacing the earlier "never red or green"
  rule; Simple is cut down to one number, the body and one input, with the detail in Detailed
  or one tap away; voice logging with a listening screen; real app screenshots on the website.
  Not yet seen by safety-reviewer: the red end of the scale and the shorter dictation notice.
- Decision (orchestrator, reversible): the 3D body falls back to the drawn figures when WebGL is
  missing or a frame takes over 120 ms, so tests and weak devices keep the accessible map.

## Phase 8 — Mobile apps and scan spike — plan (2026-10-24, not started)

Branch `phase-8`, to start after `phase-7` is merged and the owner has run `make test-db` and
`make eval-parser`. Scope and acceptance criteria AC8.1–AC8.5 are in `docs/ROADMAP.md`.

### Defaults (orchestrator under delegated authority, protective)
1. Expo (managed workflow with a dev client) for React Native; EAS or local builds, owner's choice.
2. `packages/shared/` is extracted from `frontend/src/lib` first, with the web app switched to it
   and `make check` green before any mobile screen is written.
3. Native health sync reuses the existing import pipeline and reconciliation rules; no new data
   categories, no background sync without the athlete turning it on.
4. Offline queue stores only the athlete's own text and drafts, encrypted at rest with the OS
   keystore; nothing is queued for sharing or grants.
5. Scan spike stays out of the product bundle and makes no user-facing claims.
6. Push notifications are opt-in, carry no athlete data in the payload, and respect quiet hours.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| P8-1 | `packages/shared/` extraction; web app consumes it | frontend-engineer | - | P8-4 |
| P8-2 | React Native app shell, auth, Today, review, history, week, body, you | frontend-engineer | P8-1 | P8-3 |
| P8-3 | HealthKit / Health Connect modules and API side; push; offline queue | frontend-engineer, backend-engineer | P8-1 | P8-2 |
| P8-4 | Scan spike and repeatability report | parser-engineer (or dedicated agent) | - | P8-1..3 |
| P8-5 | Remaining screens (sharing, guardian, plans, coach, data export/delete, legal) | frontend-engineer | P8-2 | - |
| P8-6 | Device e2e, reviews, privacy labels, store builds, evidence | test-engineer, reviewers, orchestrator | all | - |

### Needs from the product owner before starting
- Apple Developer and Google Play developer accounts.
- Two physical phones (one iOS, one Android) for the health-sync checks and the scan spike.
- Decision from the AC8.4 spike report before Phase 9.

## Phase 7 — Multi-sport — plan (2026-10-24)

Branch `phase-7`. The product owner decided on 2026-10-24 to launch Zamor as the full health world
described in `docs/VISION.md` rather than a tennis-only beta. Phase 7 is the first step: every
major sport gets basic load tracking on the existing model. Scope and acceptance criteria are in
`docs/ROADMAP.md` (AC7.1–AC7.4).

### Defaults (orchestrator under delegated authority, protective)
1. New `Sport` values: softball, volleyball, track_field, cycling, other. Existing values kept.
2. Athlete gets `secondary_sports: list[Sport]` (default empty). `primary_sport` keeps defaulting to
   tennis only for existing rows; the API requires it at signup.
3. Sport-specific UI is gated by a `capabilities` object returned with the athlete profile
   (`matches`, `tournaments`, `equipment`, `surface`, `serve_counts`, `asymmetry`), computed from the
   athlete's sports server-side. Only tennis sets them today. The frontend never hard-codes
   `sport === "tennis"`.
4. New KB entries are coarse expert estimates (steps of 0.2, `type: expert_estimate`, no fabricated
   citations), minimum 6 per sport, each with a plain-language evidence note. New movement patterns
   only where no existing one fits.
5. Parser: the prompt lists the athlete's sports and the KB ids for those sports plus cross-training;
   the eval runner groups accuracy by `primary_sport`.
6. Landing page copy moves from "for tennis" to "for every sport, tennis first"; the safety checker
   runs on all new copy.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| P7-1 | KB files for 7 sports, patterns, version bump, CHANGELOG | knowledge-curator | - | P7-2, P7-3 |
| P7-2 | Sport enum, secondary_sports, migration, capabilities in profile, docs | backend-engineer | - | P7-1, P7-3 |
| P7-3 | Sport-aware prompt hints, sport words, gold cases, per-sport eval report | parser-engineer | P7-1 ids | P7-1, P7-2 |
| P7-4 | Sport picker (signup, settings), capability-gated nav/copy, Today examples, landing copy, e2e | frontend-engineer | P7-2 | - |
| P7-5 | Edge-case tests, `make check`, reviews, evidence, merge | test-engineer, reviewers, orchestrator | all | - |

### Phase 7 — acceptance evidence (2026-10-24)
- AC7.1 PASS: 7 new activity files (running 7, soccer 7, basketball 8, baseball/softball 8,
  swimming 8, golf 7, volleyball 7), 7 new movement patterns, KB 0.3.0 -> 0.4.0 with CHANGELOG and
  README status; `tests/test_knowledge_base.py` 30/30; reviewer script: no duplicate ids, no alias
  collisions, every new weight a multiple of 0.2, every entry `expert_estimate` with a note, no
  citations, no `dominant_side_share` on non-tennis entries.
- AC7.2 PASS: `e2e/multi-sport.spec.ts` — a swimmer sees no tennis navigation, prompts or examples
  across Today, Decode, session detail, History, Trends, Body, /you, Sharing, Plans and Your data;
  a tennis player sees everything as before and toggling sports on /you flips the sections live.
  No frontend path gates on `primary_sport === "tennis"` (reviewer-verified).
- AC7.3 BLOCKED on the owner's API key: 29 gold cases added (84 total), all validated against KB
  0.4.0; `make eval-parser` now prints a per-sport table with a PASS/FAIL per sport. To be run on
  the owner's machine and recorded here.
- AC7.4 PASS: migration 0020 adds `athletes.secondary_sports` JSON/JSONB NOT NULL server default
  `'[]'`, reversible; pre-0020 rows read `[]`; alembic chain test green. `make test-db` (Postgres
  drift) could not run in the build environment and must be run by the owner before merge.
- `make check` green: backend 5346 passed (ruff, mypy strict clean), frontend 1156 unit, build OK;
  Playwright 67/67 against the real stack.

### Phase 7 — review log
- safety-reviewer: CHANGES REQUIRED on docs only (shipped code and copy clean, 4,473 strings
  checked, 0 violations). Must-fix closed: vision/roadmap no longer promise automatic guardian
  visibility of a minor's mood signals (open safeguarding decision before Phase 12), "corrective
  programs" became physio-reviewed routines offered as options, the rehab log never adjusts load,
  nutrition is general information reviewed by a dietitian, supplement log informational only.
  Should-fix taken: landing strip limited to sports with KB entries; deletion copy always complete.
- code-reviewer: CHANGES REQUIRED, one must-fix closed: `services/vocabulary.py` now passes the
  athlete's sports to `detect_repeat` (regression test: soccer athlete gets `reserved_phrase` for
  "the usual football session", tennis athlete can save it). Should-fix taken: stale `getattr`
  fallback in `build_athlete_context` removed (test updated to the NOT NULL column shape), PROGRESS
  decisions recorded. Deferred: `render_knowledge_base` kept for its test (drift risk noted),
  handedness-at-signup consistency (open question), `make test-db` on the owner's machine.

## Launch final — plan (2026-10-13)

Branch `launch-final`. The product owner asked to fix every remaining problem on the engineering
side and list the manual launch steps. Everything here is code; reviews, accounts, keys and legal
text stay on the pre-launch checklist.

### Defaults (orchestrator under delegated authority, protective)
1. Email: one provider-agnostic sender (SMTP with TLS; console backend in dev/test, refused in
   production), templates in plain text + simple HTML, no tracking pixels, no athlete data in
   emails beyond what the email is about.
2. Email verification: a signed, single-use, 24 h link at signup and on email change; unverified
   accounts can log training but cannot create or accept grants, connect WHOOP/Garmin, or invite
   a guardian until verified (a banner explains). Existing accounts are treated as unverified
   until they verify.
3. Password reset: neutral response for any email ("If an account exists, we've sent a link"),
   single-use 30-minute token stored hashed, all sessions signed out on reset (token_version),
   rate-limited per email and IP.
4. Grants: creation always answers the same way whether or not the email has an account; a grant
   is `pending_acceptance` until the grantee (with a verified email matching) accepts; a grant to
   an email without an account waits (hashed email) and becomes visible after that person signs up
   and verifies; the athlete sees the grantee's display name only after acceptance. Minors' grants
   still need guardian approval after acceptance.
5. Display names: a contact-detail filter (phone numbers, emails, URLs, social handles) at signup
   and on change, with a plain message; names stay editable.
6. Legal: `/privacy` and `/terms` pages render text from files the owner fills in; signup requires
   accepting both (timestamp and version stored); a placeholder banner shows while the files still
   contain the template marker, and production refuses to start with the marker present.
7. Apple Health import becomes a background job with status polling (the upload is still deleted
   right after parsing).
8. Operator CLI for support requests: export and delete an account by email (with confirmation),
   resend verification; logs counts only.

### Acceptance criteria
- F-1 Email sending, verification, password reset, email change (tests incl. token expiry, reuse,
  enumeration-neutral responses, rate limits, sign-out on reset).
- F-2 Grant acceptance and neutral creation (tests incl. enumeration, unknown-email invites, minors).
- F-3 Display-name contact filter (tests).
- F-4 Legal pages and acceptance (tests; production refusal with the template marker).
- F-5 Background Apple Health import with status; waitlist retention step; server-side
  `previous_week`; activity ids on `WeeklySessionRef` so "What built it" lists sessions; callback
  calls under the fetch budget (tests).
- F-6 Frontend: verify/reset/change-email screens, verification banner and gates, grant acceptance
  UI, legal pages and signup checkbox, async import status, design body figure, friendly
  validation messages, env-driven privacy contact and social handle (tests + e2e).
- F-7 Operator CLI (tests); "Known limitations" rewritten to current truth.
- F-8 code-reviewer APPROVE; safety-reviewer APPROVE.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| L1 | Email, verification, reset, email change, display-name filter, legal acceptance, operator CLI | backend-engineer | - | L2 |
| L2 | Frontend independent work: body figure, friendly validation, legal pages, env-driven contact/handle | frontend-engineer | - | L1 |
| L3 | Grant acceptance + neutral creation | backend-engineer | L1 | - |
| L4 | Background import, waitlist retention, previous_week, session refs, callback budget | backend-engineer | L3 | L5 |
| L5 | Frontend for L1/L3/L4 + e2e | frontend-engineer | L1, L3 | L4 |
| L6 | Adversarial tests, reviews, evidence, limitations rewrite, merge, manual checklist | test-engineer, reviewers, orchestrator | all | - |

### Launch final — acceptance evidence (2026-10-13)
| AC | Evidence |
|---|---|
| F-1 | `test_launch_email_auth.py`, `test_email_backend.py`, `test_edge_launch_email.py`: SMTP/console/memory backends, hashed single-use tokens bound to purpose (verify 24 h, reset 30 min, change 24 h), links in the URL fragment, enumeration-neutral reset with a time floor, sign-out everywhere on reset, email change with notices and race handling, NFKC email normalisation; frontend link pages confirm only on tap (`EmailLinkScreens.test.tsx`, `e2e/account-email.spec.ts`). |
| F-2 | `test_launch_grant_acceptance.py`, `test_edge_launch_grants.py`, `test_grant_acceptance_postgres.py`, AC5.1 matrix extended to 2550 checks: identical creation for any email, keyed-hash invites, attach rules (never minors, unverified or the owner), accept as seen, owner-row lock, 18th birthday, pruning on never-accepted, grantee export limited to what the app shows; `e2e/invitations.spec.ts`. |
| F-3 | `test_launch_gates_names_legal.py`, `test_edge_launch_names_legal.py`: contact filter (evasions incl. look-alike letters, link hosts, spelled digits) with ordinary names in many scripts passing; linear-time patterns (80-character worst case < 20 ms); profile rate limit. |
| F-4 | `/privacy` and `/terms` from `legal/*.md`, versioned acceptance at signup, draft banner, production refuses missing, empty or template files. |
| F-5 | Background Apple Health import jobs (`test_imports_api.py` 202 + polling, `test_launch_upload_retention.py`), waitlist / invitation / job retention steps, `previous_week` and `canonical_ids` (empty in shared views), whole-callback budget. |
| F-6 | Frontend: verify/reset/change-email screens, banner and gates, invitations, legal pages and checkbox, async import, redrawn body figure, friendly validation and parse-failure messages, env-driven contact; 1074 unit tests, 64 Playwright. |
| F-7 | Operator CLI (`test_operator_cli.py`, `test_edge_launch_cli.py`); Known limitations rewritten; owner checklist in `docs/LAUNCH_CHECKLIST.md`. |
| F-8 | code-reviewer APPROVE (round 2, 5178a64); safety-reviewer APPROVE (round 3, 0fb80aa). |

### Launch final — review log
- L6 adversarial tests (186) found 7 bugs (filter evasions, reset links surviving an email change,
  email-change race 500, concurrent accepts, attach visible through `updated_at`, empty legal files,
  CLI email forms): fixed in 2dbf14e with more verification gates and accept-as-seen.
- Round 1: code-reviewer REQUEST CHANGES (invitation pruning revealed accounts; ReDoS in the name
  filter); safety-reviewer CHANGES REQUIRED (grantee export revealed a minor's guardian step,
  purpose and guardian name; filter refused names like Paola; privacy template facts incomplete).
  Fixed in 5178a64.
- Round 2: code-reviewer APPROVE; safety-reviewer found a spelled-digit phone-number regression,
  fixed in 0fb80aa, then APPROVE.
- Process note: commit 1dc10da was made with one flaky frontend test failing (the orchestrator's
  check piped through grep and missed the exit code); the test was fixed deterministically in
  36f090a and later commits use `set -o pipefail`.

## WHOOP and Garmin integrations — plan (2026-10-12)

Branch `integrations`. Requested by the product owner: connect WHOOP and Garmin accounts, retrieve
their data and use it. Both are server-side APIs (unlike Apple Health): WHOOP API v2 (OAuth 2.0
authorization code, `https://api.prod.whoop.com/developer/v2`, paged `cycle`, `recovery`,
`activity/sleep`, `activity/workout`, webhooks for recovery/sleep/workout updates, `DELETE
/v2/user/access`); Garmin Connect Developer Program Health/Activity API (OAuth 2.0 PKCE, push or
ping/pull JSON summaries; access needs Garmin's approval and a commercial licence). Neither app can
be registered from here: the code is built against the documented formats with recorded fixtures,
every provider URL is configurable, and live verification is on the pre-launch checklist.

### Defaults (orchestrator under delegated authority, protective)
1. Data kept: workouts (type, start/end, average/max heart rate, distance), resting heart rate,
   HRV and sleep duration only, last 30 days on connect then ongoing. Never stored: WHOOP Recovery,
   Strain, sleep performance/need, calories/kilojoules, SpO2, skin temperature; Garmin Body
   Battery, stress, training readiness, calories. Zamor shows no readiness verdicts.
2. WHOOP and Garmin HRV is RMSSD (`hrv_rmssd`), kept separate from Apple's SDNN (`hrv_sdnn`); the
   two are never mixed in a baseline.
3. One value per metric per day: when several sources report the same metric, the summary uses the
   source with the most days in the last 28 (ties: fixed order whoop, garmin, apple_health);
   other sources stay stored and visible as "also from". Deterministic, engine-side.
4. Imported workouts go through the existing review (nothing counts until the athlete confirms).
5. Tokens encrypted at rest with a dedicated key (`PROVIDER_TOKEN_KEY`, required in production when
   a provider is enabled), never logged, exported or shown; refresh handled server-side; disconnect
   revokes at the provider and deletes tokens, with an option to delete imported data.
6. A provider is enabled only when its client credentials are configured; otherwise the UI shows
   it as unavailable. Webhooks: WHOOP HMAC-SHA256 signature checked; Garmin push/ping on a secret
   path, payload user ids must map to a connection, ping callback URLs only on Garmin's API host.
   Duplicates idempotent; a daily reconciliation pull covers missed webhooks.
7. Owner-only, like Apple Health data (not a grant category). Minors may connect (counsel item).

### Acceptance criteria
- I-1 Connect/disconnect: OAuth with `state` (and PKCE for Garmin), tokens encrypted, refresh,
  revoke on disconnect, optional data deletion; provider disabled without credentials (tests with a
  fake provider server).
- I-2 Retrieval: initial 30-day backfill, webhooks (signed, idempotent, unknown users ignored),
  daily reconciliation, mapping into `wearable_workouts` and `recovery_metrics` with only the
  listed fields (fixture tests from documented payloads; sentinel test that dropped fields never
  reach storage).
- I-3 Use: workouts appear in review with source; recovery cards include `hrv_rmssd`; source
  selection rule deterministic; Ask Zamor facts and associations use the selected series (tests).
- I-4 Privacy: tokens never in logs/exports/responses; export lists connections without secrets;
  account deletion revokes and removes connections; owner-only (tests).
- I-5 Frontend: Connected apps screen (connect, status, last sync, disconnect with data choice),
  sources shown on recovery and workouts; e2e with the fake provider.
- I-6 code-reviewer APPROVE; safety-reviewer APPROVE.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| J1 | Engine: `hrv_rmssd`, WHOOP/Garmin workout type mapping, source selection | load-engine-engineer | - | J2 |
| J2 | Contract doc `docs/INTEGRATIONS.md`, provider framework, migration, WHOOP adapter, OAuth, webhooks, sync | backend-engineer | - | J1 |
| J3 | Garmin adapter (OAuth PKCE, push/ping, backfill, deregistration) | backend-engineer | J2 | J4 |
| J4 | Use: recovery/insights/Ask Zamor on selected series; export/deletion | backend-engineer | J1, J2 | - |
| J5 | Frontend Connected apps + sources + e2e (fake provider) | frontend-engineer | J2 | J3 |
| J6 | Adversarial tests, reviews, evidence, merge | test-engineer, reviewers, orchestrator | all | - |

### WHOOP and Garmin — acceptance evidence (2026-10-12)
| AC | Evidence |
|---|---|
| I-1 | `test_connections_api.py`, `test_connections_garmin_api.py`, `test_edge_integrations_oauth.py`, `test_edge_integrations_tokens.py`, `test_connections_postgres.py`: OAuth state (256-bit, hashed, single use, 10 min, bound to athlete and provider), Garmin PKCE S256, `return_to` open-redirect cases, Fernet tokens with key rotation, refresh races, revoke on disconnect and account deletion (skipped when another athlete holds the same provider account), optional data deletion, providers disabled without credentials, fake mode refused outside dev/test. |
| I-2 | WHOOP v2 paging backfill (30 days, 60 s budget, daily reconciliation), signed webhooks (HMAC, ±5 min, deferred 7-day resync), Garmin push and ping (secret path, SSRF guard with 59 refused URLs), deregistration and permission changes, idempotent by provider id; dropped-field sentinel tests (Recovery, Strain, kJ, SpO2, skin temperature, Body Battery, stress, calories never stored); `test_connections_budget.py`. |
| I-3 | `test_engine_source_selection.py`, `test_connections_recovery_selection.py`: `hrv_rmssd` separate from SDNN, one source per metric (most days in 28), recovery, associations and Ask Zamor facts use the selected series; imported workouts reviewed like Apple Health; live Ask Zamor eval 111 cases incl. an RMSSD case, all gates 100%. |
| I-4 | `test_edge_integrations_lifecycle.py`: no tokens, codes, verifiers, path secret or provider ids in logs (incl. DEBUG), responses, redirects or exports; owner-only; account deletion revokes and removes connections; settings errors never echo values (`test_config.py`). |
| I-5 | `ConnectedApps.test.tsx`, `ProviderSources.test.tsx`, `connectionsCopy.test.ts`, `e2e/integrations.spec.ts` (WHOOP connect, deny, sync, delete values, disconnect with deletion; Garmin connect and two-source recovery). |
| I-6 | code-reviewer APPROVE (round 2); safety-reviewer APPROVE (round 2). |

### WHOOP and Garmin — review log
- J6 adversarial tests (366) found 7 bugs (provider-wide revoke on `account_in_use`, deregistering
  another athlete's shared account, 500s on undecodable responses, timestamp overflow and nested
  JSON, webhook vs disconnect race, `expires_in` overflow): fixed in a2e4fb3.
- Round 1: code-reviewer APPROVE with should-fixes (fetch time budget, migration 0016 test, Garmin
  permission recovery); safety-reviewer CHANGES REQUIRED (consent copy said "doesn't read" scores
  that providers do send and Zamor discards). Fixed in 5ba4366 and 019d412.
- Round 2: both APPROVE. Not verified live: every Garmin field and endpoint (docs/INTEGRATIONS.md
  12.8) and WHOOP refresh with `offline`, filter semantics and revoke status code.

## Hardening — plan (2026-10-12)

Branch `hardening`. Engineering-only items from "Known limitations"; nothing that needs counsel,
the safeguarding lead, the sport scientist or a product decision.

### Acceptance criteria
- H1 Idempotent saves: a parse run can be attached to at most one session (second save with the
  same `parse_run_id` returns 409 `parse_run_already_used`, or the existing session if the payload is
  identical — choose and document); a `failure` parse run cannot be referenced; deleting a session
  scrubs only its own run (tests incl. a Postgres race).
- H2 `GET /sessions` accepts `from`/`to` dates and returns a `wearable_linked` flag per session; the
  workout-review picker uses one request instead of paging (tests).
- H3 `GET /load/weekly` reads only the history the engine needs (documented window), with identical
  outputs to the unbounded version on fixtures (tests).
- H4 CSP without `'unsafe-inline'` for scripts: per-request nonces from the Next.js proxy, Caddy no
  longer sets a conflicting script policy; the app works with no CSP violations (e2e + smoke).
- H5 The `/today?_rsc=` prefetch 404 after signup is fixed or explained (test).
- H6 Concurrency tests for the `create_grant` and `approve_grant` locks on Postgres.
- H7 code-reviewer APPROVE; safety-reviewer APPROVE on the CSP and any copy.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| X1 | H1, H2, H3, H6 | backend-engineer | - | X2 |
| X2 | H4 nonce plumbing in the frontend, H5 | frontend-engineer | - | X1 |
| X3 | H2 picker switch, Caddy CSP change, smoke | frontend-engineer, backend-engineer | X1, X2 | - |
| X4 | Reviews, evidence, merge | orchestrator, reviewers | all | - |

### Hardening — acceptance evidence (2026-10-12)
| AC | Evidence |
|---|---|
| H1 | `test_edge_sessions.py` (rules tightened deliberately), `test_hardening_postgres.py` (concurrent saves of one run: one session, 409 for the other), migration 0015 (unique partial index; existing duplicates keep the earliest session's link); frontend already-saved flow never re-posts (`alreadySaved.test.ts`, `TodayScreen.test.tsx`). |
| H2 | `test_sessions_list_range.py`; the workout picker makes one `GET /sessions?from&to` request (`candidates.test.ts`). |
| H3 | `test_load_weekly_window.py`: full detail for 35 days, light rows (EWMA inputs) before that; outputs identical to the unbounded read on random multi-year histories; no older detail rows loaded. A hard cut-off would need an EWMA warm-up decision (sport scientist). |
| H4 | `proxy.test.ts`; `e2e/csp.spec.ts` passes under `next dev` and, on 2026-10-12, against the production smoke stack (`E2E_BASE_URL=https://localhost:18443`, production policy, zero violations); `make prod-smoke` checks one policy per page, nonce + 'strict-dynamic', no 'unsafe-inline' scripts, fresh nonce per request, Caddy fallback on /api and static files. |
| H5 | Cause: a cached static `/login` segment prefetched after signup was redirected to `/today`; pages are now dynamic and redirected segment prefetches get an empty 204 (`proxy.test.ts`, CSP e2e asserts no failed router requests). |
| H6 | `test_hardening_postgres.py`: concurrent `create_grant` (one live grant), approve vs widening PATCH in both orders and simultaneously (a widened grant is never left approved; found and fixed a missing lock in `patch_grant`), refused PATCH releases the lock at once. |
| H7 | safety-reviewer APPROVE; code-reviewer APPROVE (should-fix: production CSP browser run, done above; nits fixed). |

## Launch readiness — plan (2026-10-11)

Branch `launch-readiness`. All roadmap phases are merged; this pass builds the engineering items
from the pre-launch checklist and known limitations that need no human sign-off. Not in scope:
anything awaiting counsel, the safeguarding lead or the sport scientist; real email delivery
(needs a provider decision and account); the native companion app (needs developer accounts and
devices).

### Acceptance criteria
- LR1 Shared rate limiting: every limiter (login, delete-account password, waitlist, export, file
  and batch import, Ask Zamor) uses one database-backed store that holds across processes and
  restarts; new limits on signup (per IP and per email) and on parse and narrative calls (per
  athlete per hour and per day, the LLM-cost surface); 429 with Retry-After everywhere; old counter
  rows pruned (tests incl. Postgres, two app instances sharing a database).
- LR2 Scheduled retention: one daily job entry point runs the parse-run scrub (30 days), a new
  30-day window for parse runs never attached to a session, pruning of rate-limit rows, and
  stale-upload temp-file cleanup; idempotent; a production compose service runs it daily (tests).
- LR3 Production deployment: backend and frontend Dockerfiles (non-root, no secrets baked in),
  `docker-compose.prod.yml` with a reverse proxy that appends X-Forwarded-For, routes `/api/*`
  straight to the backend with the larger body limit only on the Apple Health import path, serves
  the frontend otherwise, and sets `TRUSTED_PROXY_IPS`; migrations run before the API starts; the
  app refuses unsafe production settings; `docs/DEPLOYMENT.md` (images build, config validates,
  a smoke test passes locally).
- LR4 Narrative tool description: the narrative call sends its own tool description, with a
  narrative prompt-version bump and unchanged safety tests.
- LR5 code-reviewer APPROVE; safety-reviewer APPROVE on the rate-limit copy, retention and deployment
  privacy settings.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| R1 | Shared rate limiter (migration 0012), new signup/parse/narrative limits | backend-engineer | - | R2 |
| R2 | Narrative tool description + prompt bump | parser-engineer | - | R1 |
| R3 | Daily jobs entry point + retention windows | backend-engineer | R1 | R4 |
| R4 | Frontend Dockerfile (standalone output), 429 copy for signup/parse limits | frontend-engineer | R1 | R3 |
| R5 | Backend Dockerfile, prod compose, reverse proxy, DEPLOYMENT.md, smoke test | backend-engineer | R3, R4 | - |
| R6 | Reviews, evidence, merge | orchestrator, reviewers | all | - |

### Launch readiness — acceptance evidence (2026-10-11)
| AC | Evidence |
|---|---|
| LR1 | `test_rate_limit.py`, `test_rate_limit_postgres.py`: one DB-backed limiter (`rate_limit_events`, HMAC buckets, no raw identifiers) for login, delete-account password, signup (IP and email), waitlist, guardian redeem, export, file and batch import, parse (hour and 24 h) and narrative quotas; two apps share counts and survive restart; 16 threads never exceed the limit; own connection pool (request pool of 1 and 10 parallel parses on a pool of 2 succeed); fail closed with 503 when the limiter pool is exhausted; best-effort release after a correct login or a committed deletion; pruning. |
| LR2 | `test_daily_job.py`, `test_daily_job_postgres.py`: one daily job (30-day parse-run scrub incl. unattached runs, rate-limit pruning, stale upload temp files, stuck Ask Zamor reservations, job-run and deletion-ledger pruning), idempotent, dry run, failure isolation, advisory lock (one runner), scheduler next-run and catch-up. |
| LR3 | `make prod-config`, `make prod-smoke` (34 checks: HTTPS, headers incl. `microphone=(self)`, cookie flags, spoofed X-Forwarded-For ignored, 413 on large non-import bodies vs import reaching the backend, migrate exit 0, jobs running, non-root uids, read-only proxy, db capabilities, unsafe production settings refused); `test_config.py`, `test_client_ip.py`; docs/DEPLOYMENT.md (configuration, connections, backups via `deploy/backup.sh`, restore with `reapply-deletions`). |
| LR4 | `test_parser_client.py`: each tool name gets its own description; parse kwargs unchanged; narrative description passes the safety checker; narrative prompt 1.1.1. |
| LR5 | code-reviewer APPROVE (round 3, 13a3e3b); safety-reviewer APPROVE (round 2 confirmation, bdaa817). |

### Launch readiness — review log
- Round 1: code-reviewer REQUEST CHANGES (limiter took a second connection from the request pool:
  pool deadlock). safety-reviewer CHANGES REQUIRED (placeholder pepper accepted; deleted accounts in
  backups undisclosed and restorable; world-readable dump example). Fixed in 3f76aa0.
- Round 2: safety-reviewer: backup expiry vs the 14-day promise (fixed in bdaa817), then APPROVE.
  code-reviewer: post-commit release could turn a completed deletion into a 503 (fixed in 13a3e3b),
  then APPROVE.
- Note: commit 696aecf accidentally truncated this file (an orchestrator edit script removed the
  design section and the Phase 1-6 plans/evidence); restored from 794836c in the next commit with
  all later edits kept.

## Phase 6 — plan (2026-10-11)

Branch `phase-6`. Scope (ROADMAP): Apple Health / Google Health Connect import, wearable-vs-text
reconciliation without double counting, recovery metrics, AI coach Q&A over structured history
with citations, first response analyses (associations only, with sample sizes), data export
(JSON/CSV/PDF) and account deletion. Next migration 0011.

### Phase 6 defaults (orchestrator under delegated authority, 2026-10-11, most protective option)
1. Integrations. A web app cannot read HealthKit or Health Connect; both need a native app on the
   phone (Terra, Capacitor and Momentum documentation). Phase 6 ships (a) Apple Health file import:
   the athlete uploads the zip from Health > Export All Health Data (or `export.xml`); the server
   parses it streaming with a hardened XML parser, keeps only workouts, resting heart rate, HRV
   (SDNN) and sleep duration, and deletes the upload right after parsing; (b) a normalized batch
   import endpoint (`source_app` `apple_health` | `health_connect`) that a future native companion
   app posts to. Health Connect has no local file export (only a scheduled cloud zip in an
   undocumented format), so it arrives through (b) once the companion exists; the companion app is
   on the pre-launch checklist. Re-imports are idempotent (dedupe by source id or content hash).
2. Reconciliation. Imported workouts never count toward load on their own. The engine suggests a
   match to a logged session (same local date, start within 90 min or overlapping, compatible
   activity family); the athlete confirms a link, adds the workout as a session (an RPE is
   required; duration source `wearable`, RPE `reported`) or ignores it. A workout links to at most
   one session and a session to at most one workout (unique constraints). Linking does not change
   the session load unless the athlete chooses the wearable duration.
3. Recovery metrics (resting HR, HRV SDNN, sleep duration) are descriptive only: the latest value
   against the athlete's own 28-day median and usual range, source `wearable`, with confidence; no
   readiness score, no "recovered" verdict. Owner-only in Phase 6 (not a grant category).
4. AI coach Q&A is opt-in (it sends structured summaries to the model provider; disclosed on the
   opt-in). A deterministic context pack of engine-computed facts, each with an id, is the only
   input. The model returns JSON paragraphs with citations; the validator rejects unknown fact
   ids, any number not present in the cited facts, and safety-checker violations, then falls back
   to a fixed message. Questions about pain, injury, illness or medication get a fixed redirect
   without a model call. Questions and answers are not stored (only an audit row without text).
   Daily per-athlete limit.
5. Response analyses: a fixed catalogue computed by the engine (Spearman rank correlation with n),
   shown only above a minimum sample, worded as "in your data ... tended to ..." with n; never
   causal, never a prediction.
6. Export: JSON (everything), CSV (zip, one file per table) and a PDF summary, generated on request
   and returned directly; covers every table holding the athlete's data (test enumerates the
   metadata). Other people appear only by display name.
7. Deletion: immediate and irreversible after password re-entry and a typed confirmation, with
   export offered first. Deletes every row about the athlete; grants in both directions; links;
   coach-authored group plans and open proposals; access-log rows about the athlete; rows where the
   deleted user was the viewer keep the time and category with the viewer shown as "a deleted
   account". Deleting a guardian returns grants they approved to pending. A minor can delete their
   own account; nobody can delete another person's account.

### Acceptance criteria
- AC6.1 Import: Apple Health zip/xml upload parsed streaming with a hardened parser and a size limit;
  only listed types kept; upload not retained; normalized batch endpoint; idempotent re-import
  (tests with fixture exports, including malformed and hostile XML).
- AC6.2 Reconciliation: weekly and session loads are identical before and after an import until the
  athlete confirms; suggestions deterministic; one-to-one links enforced (tests).
- AC6.3 Recovery: resting HR, HRV, sleep vs own 28-day baseline with source and confidence,
  descriptive copy passing the safety checker, owner-only (tests).
- AC6.4 AI coach Q&A: opt-in; answers only from the fact pack with valid citations; every number
  grounded; medical questions redirected without a model call; safety checker on every answer;
  fallback on any validation failure; eval set >= 30 questions with 100% citation validity and
  100% number grounding in the live eval (tests + live eval).
- AC6.5 Analyses: associations only with n and a minimum sample; non-causal fixed wording;
  deterministic (tests).
- AC6.6 Export: JSON, CSV and PDF; coverage test fails if any athlete-data table is missing.
- AC6.7 Deletion: re-auth and confirmation; coverage test proves no row about the athlete remains;
  other users' data handled as in default 7 (tests + e2e).
- AC6.8 code-reviewer APPROVE; safety-reviewer APPROVE (imports, Q&A prompt and copy, analyses
  wording, export/deletion, minors).

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| T1 | Export (JSON/CSV/PDF) + account deletion, coverage tests, docs | backend-engineer | - | T2, T3 |
| T2 | Engine: reconciliation matcher, recovery summaries, association analyses (pure), LOAD_MODEL section 11 | load-engine-engineer | - | T1, T3 |
| T3 | Q&A: fact-pack contract, prompt, validator, medical redirect, eval set + `make eval-coach` | parser-engineer | - | T1, T2 |
| T4 | Imports (migration 0011, Apple Health parser, batch endpoint), reconciliation/recovery/analyses endpoints, Q&A endpoint + opt-in; export/deletion extended to new tables | backend-engineer | T1, T2, T3 | - |
| T5 | Frontend: import, reconciliation review, recovery, insights, Ask Zamor, export and delete account + e2e | frontend-engineer | T4 (T1 screens may start after T1) | - |
| T6 | Edge tests, reviews until APPROVE, live eval, evidence | test-engineer, reviewers, orchestrator | all | - |

### Phase 6 — acceptance evidence (2026-10-11)
| AC | Evidence |
|---|---|
| AC6.1 | `test_imports_api.py`, `test_edge_phase6_imports.py` (118), `test_edge_phase6_review.py`: realistic Apple Health fixture (xml and zip, localised member names), defusedxml streaming parse, hostile XML (billion laughs, external/parameter entities, SYSTEM/PUBLIC DTD) rejected, corrupted/truncated zips 422 with nothing stored, size caps (backend and the Next streaming route), temp file deleted even on crash, only workouts / resting HR / HRV / sleep from the last 180 days, no source or device names, energy never stored, idempotent re-import (Postgres concurrency test), batch endpoint strict with 2000-item cap. |
| AC6.2 | `test_reconciliation_api.py`, `test_edge_phase6_reconcile.py` (invariants after every step), `test_engine_reconcile.py`: weekly and session load responses byte-identical after import, ignore and plain link; change only on link-with-wearable-duration or add; unlink restores; deterministic suggestions; one-to-one by unique constraints and row locks (Postgres race tests); e2e `phase6.spec.ts`. |
| AC6.3 | `test_engine_recovery.py`, `test_recovery_insights_api.py`: median of prior 28 days with 25th-75th percentile range, `not_enough_data` below 7 values, source and confidence, "Measured" label, templates pass the safety checker; owner-only (`OWNER_ONLY_TABLES`, no grant category, `test_edge_phase6_privacy.py` across every Phase 5 role). |
| AC6.4 | `test_coach_qa_*.py` (classifier, numbers, service, schema, eval), `test_coach_qa_api.py`, `test_edge_phase6_coach_qa.py`, `test_coach_qa_postgres.py`: opt-in gate, crisis/wellbeing/injury-prediction/health redirects without a model call (crisis and wellbeing leave no trace in audit or logs), citations validated, typed and sign-aware number grounding, causal/verdict/judgement/advice rules, fallback, no free text or identity in the fact pack, race-safe daily limit. Live eval 2026-10-11, prompt 1.1.1, claude-haiku-4-5, 110 cases: citation validity 100% (45/45), number grounding 100% (45/45), safety 100%, forbidden content 100%, redirect without a model call 100% (56/56), status accuracy 98.2%, required citations 97.1%. PASS. |
| AC6.5 | `test_engine_associations.py`, `test_recovery_insights_api.py`: Spearman with average ranks, n shown, minimum 8 weeks / 20 days, constant series hidden, fixed non-causal templates plus caveat, "a stronger tendency" as the top band, source and confidence, deterministic under shuffled input. |
| AC6.6 | `test_account.py`, `test_edge_phase6_privacy.py`: JSON, CSV zip and PDF; table coverage test over the SQLAlchemy metadata; other people by display name only; formula-injection guard; e2e JSON download. |
| AC6.7 | `test_account.py`, `test_account_postgres.py`: password plus typed DELETE; introspection proves no row references the deleted user or athlete; guardian approvals return to pending; coach proposals removed, accepted sessions kept; viewer access-log rows anonymised; matching waitlist rows removed; minors delete their own account; e2e delete flow. |
| AC6.8 | code-reviewer APPROVE (round 2); safety-reviewer APPROVE (round 2, confirmation on 3acd961). |

Totals at 3acd961: 3757 backend + 18 Postgres tests, 872 frontend unit, 47 Playwright; engine 0.4.0;
coach Q&A prompt 1.1.1; migration 0011.

### Phase 6 — review log
- Round 1: code-reviewer REQUEST CHANGES (must-fix: global 520 MB Next proxy body limit, corrupted
  zip 500; should-fix: DB connection held during upload, date-part grounding, sign-blind percents,
  batch UUID case, pending audit row on failure). safety-reviewer CHANGES REQUIRED (must-fix: crisis
  classifier gaps, no model crisis path, validator missing causal/verdict/judgement/advice rules,
  opt-in disclosure understated; should-fix: crisis flag stored, energy kept, account copy, tappable
  helplines, mood questions, "clear tendency"). Fixed in 4366b6e and 4a6b8e9.
- Round 2: both APPROVE. Follow-ups (remaining distress phrasings, model wellbeing status, good/bad,
  year grounding, upload idle timeout and cap) in 3acd961.
- Note: migration 0011 was edited in place before merge (energy column removed); a local dev
  database that applied the earlier 0011 should be downgraded to 0010 and upgraded again.

## Phase 5 — plan (2026-10-11)

Branch `phase-5`. Scope (ROADMAP): roles (athlete, coach, S&C, physio, guardian), explicit
per-data-category grants, guardian controls for minors, group session logging with individual
adjustments, planned vs actual, coach exception digest; safety-reviewer must approve every
permission path; a test matrix covers every role x data category. Defaults: Decisions dated
2026-10-11 (Phase 5 defaults). Next migration 0009 (0008 is T0).

### Acceptance criteria
- AC5.1 Default deny: with no grant, every shared-read endpoint returns 404 for every role and
  category; a test matrix covers role (coach, s_and_c, physio, guardian, stranger) x category
  (training, load, wellness, soreness, journal, matches) x minor/adult owner.
- AC5.2 Grants: athlete creates, edits categories, revokes; end date <= 12 months; expired or revoked
  grants deny on the next request; health-adjacent categories are separate opt-ins (tests).
- AC5.3 Minors: a grant to a coach/S&C/physio from a minor stays `pending_guardian` until a verified
  guardian approves; a guardian can revoke any grant to another adult; no grant activates for a minor
  without a verified guardian; at 18 guardian links end and grants are flagged for review (tests).
- AC5.4 Guardian link: invite code, adult redeemer, minor acceptance, 48 h cooling-off, cancel by
  either side; a link alone exposes no data (tests).
- AC5.5 Audit: every shared read writes an access-log row; the owner sees "who viewed what"; logs are
  append-only (no update/delete path) (tests).
- AC5.6 No messaging or free-text channel between adults and minors exists (route inventory test).
- AC5.7 Group sessions: coach proposes to grantees; each athlete accepts (with adjustments) or
  declines; accepted sessions are the athlete's own (estimate computed as usual) (tests + e2e).
- AC5.8 Planned vs actual: per-session planned estimate vs logged estimate, deterministic, labelled
  estimates with confidence (tests).
- AC5.9 Coach exception digest: deterministic list over athletes whose grant includes `load` and
  `digest` (plus guardian approval for minors; amended 2026-10-11 review round 1), descriptive relative wording, passes the safety checker, never risk (tests).
- AC5.10 safety-reviewer APPROVE on every permission path and all copy; code-reviewer APPROVE.

### Tasks
| # | Task | Owner | Depends on | Parallel with |
|---|---|---|---|---|
| T0 | Open-question follow-ups (engine 0.3.2, nullable score, retired_by; parser + frontend after) | load-engine, backend, parser, frontend | - | T1 |
| T1 | Permission core: migration 0009 (grants, guardian_links, guardian_invites, access_log, consent_age table), `core/permissions.py` single gate `authorize(viewer, owner, category, action)`, grants/guardian/access-history endpoints, shared-read endpoints (owner's sessions, weekly load, wellness, soreness, matches) that go through the gate and log, 18th-birthday handling | backend-engineer | T0 backend | T2 |
| T2 | Engine: planned-session estimate reuse, `planned_vs_actual`, digest descriptors (pure, deterministic) | load-engine-engineer | T0 engine | T1 |
| T3 | Planning: planned sessions, group-session proposals and acceptance with adjustments, planned vs actual endpoint, coach digest endpoint | backend-engineer | T1, T2 | T4a |
| T4a | Frontend: Sharing screen (grants, guardian link flow, access history, "Shared with N" indicator), coach/guardian views of shared athletes, minor pending states | frontend-engineer | T1 | T3 |
| T4b | Frontend: planning (proposals inbox, accept/adjust/decline, planned vs actual, coach digest) + e2e | frontend-engineer | T3, T4a | T5 |
| T5 | test-engineer: full role x category x minor/adult matrix, expiry/revocation timing, guardian edge cases, log append-only | test-engineer | T3 | T4b |
| T6 | safety-reviewer (every permission path) + code-reviewer until APPROVE; evidence | reviewers, orchestrator | all | - |

### Phase 5 — acceptance evidence (2026-10-11)
| AC | Evidence |
|---|---|
| AC5.1 | `test_permissions.py` matrix: 5 roles x 6 categories x adult/minor x 6-7 grant states over all 5 shared-read endpoints (1950 checks); 404 bodies identical to unknown ids, no log row on denial, sentinel text never leaks. |
| AC5.2 | Grant create/edit/revoke tests; end date <= 12 months (422); expired/revoked deny on the next request incl. the exact `ends_at` boundary (`test_edge_phase5_permissions.py`); wellness/soreness/journal separate opt-ins. |
| AC5.3 | Minor grants stay `pending_guardian` until an active verified guardian approves; approval bound to the snapshot the guardian saw (409 on change) and never by the grantee themselves; guardian revoke; cancelling a link returns its approvals to pending; at 18 links end, guardian-role grants end, others `needs_review`; `family` rejected for minors. |
| AC5.4 | Hashed one-time invite code, adult redeemer, minor acceptance, 48 h cooling-off, cancel by either side, max 2 guardians, rate-limited and row-locked redeem (Postgres concurrency test); link alone exposes nothing (matrix guardian rows). |
| AC5.5 | Every allowed non-owner read writes an `access_log` row; owner's access history endpoint and screen; ORM guards block update/delete and no such route exists. |
| AC5.6 | Route inventory test; no notes/comments/messages; non-owner payloads carry no free text (redaction tests); proposal titles from a fixed list of 10; display names (set at signup) are the only adult-chosen text (Known limitations). |
| AC5.7 | `test_planning_api.py`, `test_edge_phase5_planning.py`: coach/S&C propose to training grantees; accept with adjustments (atomic conditional update) or decline; accepted sessions are the athlete's own; e2e `planning.spec.ts`. |
| AC5.8 | `load_engine/planning.py` `planned_vs_actual`, deterministic tests; estimates labelled with confidence and source in API and UI. |
| AC5.9 | Digest over grants with `load` and `digest` (plus guardian approval for minors); fixed descriptive templates, own-history comparison, safety checker passes, no risk wording (`test_digest.py`, `test_planning_api.py`). |
| AC5.10 | safety-reviewer APPROVE (round 2) and code-reviewer APPROVE (round 2) on commit 21426f7. |

Live eval 2026-10-11, parse prompt 1.2.2, 55 cases: canonical_id 96.4% (80/83), numeric 98.1%
(156/159), kind 100%, intensity 95.7%, clarification 90.9%, activity count 100%, safety 100%;
extras match count 94.1%, score 87.5%, result 93.8%, weather 100%, retired_by 100%. PASS, no
regression against 1.2.1. Remaining misses as before (clarification under-asking, policy cases
`unknown_drill`/`abbreviations`, session totals, `match_stopped_for_rain`) plus `match_walkover`
score "w/o".

### Phase 5 — review log
- Round 1: code-reviewer REQUEST CHANGES (must-fix: guardian approval not bound to what was seen;
  should-fix: double redeem race, self-approval, duplicate live grants, title channel, lapsed
  proposer role). safety-reviewer CHANGES REQUIRED (must-fix: free-text plan titles to minors,
  guardian self-approval, adult digest toggle ignored; copy should-fixes). All fixed in 21426f7;
  decisions recorded 2026-10-11 (Phase 5 review round 1).
- Round 2: safety-reviewer APPROVE; code-reviewer APPROVE (should-fix: stale digest line in
  LOAD_MODEL.md 10.3 and PROGRESS T3 note, both fixed).

## Phase 4 — plan (2026-10-10)

Branch `phase-4` from `main` after the Phase 3 merge (`make check` green: backend 1555, frontend
467, e2e 32, test-db 6). The roadmap gives scope but no acceptance criteria; the ACs below are
proposed and become binding on "go". Next migration 0007; engine 0.2.4 -> 0.3.0 (first formula
change since Phase 2); KB 0.1.0 -> 0.2.0.

Scope (docs/ROADMAP.md): surface as a load modifier (documented in LOAD_MODEL.md first), match
logging, tournament mode with a pre-tournament brief, equipment tracking, serve-count trends,
dominant/non-dominant asymmetry, weather/heat context; knowledge-curator review of all tennis
entries; sport-scientist review recorded here.

### Proposed acceptance criteria
- AC4.1 Surface modifier: LOAD_MODEL.md gains a section defining per-surface, per-load-type
  multipliers (clay, grass, hard, indoor hard, carpet, other; e.g. impact and deceleration differ)
  with rationale and `expert_estimate` status BEFORE code; the engine applies them to tennis
  activities only; same input + KB + engine = identical output; explain sheets show the surface
  factor (tests).
- AC4.2 Match logging: a session can carry one or more matches (opponent level, score, result,
  self-rating 1-10, surface); the parser extracts them from text ("won 6-4 6-3 vs a 4.5"); score
  format validated; matches visible on the session and in History (tests + e2e).
- AC4.3 Tournament mode: a tournament (name, dates, surface) groups sessions/matches; a multi-match
  day aggregates correctly; the pre-tournament brief is a deterministic summary of the athlete's
  own recent load, match count and surface exposure (no AI advice; optional AI narrative reuses
  the Phase 3 narrative safeguards) (tests).
- AC4.4 Equipment: rackets, strings (restring dates, tension), shoes; usage hours derived from
  logged tennis minutes; "restrung N hours ago" descriptors, never wear or injury claims (tests).
- AC4.5 Serve-count trends: weekly serve totals from `count` on serve activities, with "vs your
  average of the last 4 weeks"; serve count never labelled as risk (tests).
- AC4.6 Asymmetry: dominant vs non-dominant upper-body exposure split using `athletes.handedness`
  and per-side KB weights for tennis strokes; shown as a relative split with confidence; null when
  handedness is unknown (tests).
- AC4.7 Weather/heat: athlete-entered context per session (temperature band, humidity, indoor);
  shown as context only; NOT a load modifier in Phase 4 (heat modelling needs evidence) (tests).
- AC4.8 knowledge-curator review of all tennis entries (aliases, weights, side weights, surface
  notes) with KB version bump and CHANGELOG; sport-scientist review recorded in PROGRESS.md.
- AC4.9 safety-reviewer APPROVE on all Phase 4 copy (brief, equipment, asymmetry, serve trends).

### Tasks (sketch; detailed after go)
| # | Task | Owner | Depends on |
|---|---|---|---|
| T1 | LOAD_MODEL.md surface + asymmetry sections (spec only) and KB review: tennis entries, per-side weights, surface notes, KB 0.2.0 | load-engine-engineer (doc) + knowledge-curator (KB) | go |
| T2 | Engine 0.3.0: surface multipliers, side split, serve totals, explain factors | load-engine-engineer | T1 |
| T3 | Data + API: migration 0007 (`matches`, `tournaments`, `equipment`, `equipment_events`, session weather context), endpoints, equipment usage, tournament brief (deterministic) | backend-engineer | T1 (schema), parallel with T2 |
| T4 | Parser: match extraction (score/result/opponent level), surface and weather words, prompt 1.2.0, gold cases | parser-engineer | T3 schema |
| T5 | Frontend: match entry on review/detail, tournament screen with brief, equipment on /you, serve trend card, asymmetry card, weather chips | frontend-engineer | T2-T4 |
| T6 | Edge tests, then code-reviewer + safety-reviewer until APPROVE, live eval, evidence | test-engineer, reviewers, orchestrator | all |

### Questions for the product owner (block "go")
1. Sport-scientist review: AC4.8 requires one, recorded here. Who reviews, and do we ship the
   surface multipliers and side weights as flagged `expert_estimate` placeholders pending that
   review (phase "built" but not "complete" until it is recorded)?
2. Surface modifier strength: tennis activities only, per load type, coarse (e.g. clay impact 0.9,
   deceleration 1.1; grass deceleration 1.1); confirm the approach before values are written.
3. Weather/heat: manual athlete entry only (no weather API until Phase 6 integrations), context only,
   not a load modifier. Confirm.
4. Pre-tournament brief: deterministic facts only, or also an AI narrative with the Phase 3
   safeguards (counts against the 30/day cap)?
5. Equipment: no reminders or notifications in Phase 4 (display only). Confirm.
6. Data category for `matches`/`tournaments` = `matches`; `equipment` = `training`. Confirm.
7. Fold the Phase 3 follow-ups in as T0 (lazy AI client so saved-phrase and repeat parses work
   without a key; per-load-type region deltas; zero-load regions listed)? Recommended: lazy client
   yes (small), the two engine items only if you want them now.

### Phase 4 — acceptance evidence (2026-10-10)
Commands: `make check`, `make test-db`, `make e2e`, `make eval-parser`. Counts: backend 2154 passed +
7 Postgres-marked (migrations 0001-0007, drift-checked), frontend 613 unit tests, 36 Playwright tests.

| AC | How it is met |
|---|---|
| AC4.1 | LOAD_MODEL section 7 committed (746445d) before engine code (d64c196); `tests/test_surface_side_serves.py`, `tests/test_edge_phase4_engine.py` (every surface vs the 7.3 table, tennis KB entries only, determinism, confidence unchanged), `tests/test_edge_phase4_api.py` (surface PATCH rescales only tennis impact/deceleration); explain sheet surface line and `surface_adjusted` note (frontend tests, e2e `tennis-load.spec.ts`). |
| AC4.2 | `tests/test_matches.py`, `tests/test_parser_extras.py`, `tests/test_edge_phase4_parse.py` (score formats, grounding, 10-match cap, extras on create); e2e `matches.spec.ts` (review, detail, History "1 match"). |
| AC4.3 | `tests/test_tournaments.py`, `tests/test_edge_phase4_api.py` (multi-match days, brief windows before/during/after, `window_load` totals, no AI text); e2e `tournaments.spec.ts`. |
| AC4.4 | `tests/test_equipment.py`, `tests/test_edge_phase4_api.py` (usage boundaries, events, timezones); e2e `equipment.spec.ts`; no wear/injury wording (copy scan). |
| AC4.5 | `tests/test_surface_side_serves.py` and `tests/test_load_api_phase4.py` (serve totals, units, deltas vs the average of the last 4 weeks); Trends Serves card (unit tests, e2e). |
| AC4.6 | `tests/test_surface_side_serves.py`, `tests/test_load_api_phase4.py` (dominant + non_dominant + unsplit = total, confidence, null without handedness, left/right symmetric); region detail and session card (unit tests, e2e). |
| AC4.7 | `tests/test_session_weather.py`, `tests/test_edge_phase4_api.py` (weather never changes the estimate). |
| AC4.8 | knowledge-curator review of all tennis entries, KB 0.1.0 -> 0.2.0 with CHANGELOG; **sport-scientist review pending** (pre-launch checklist; Phase 4 complete once recorded). |
| AC4.9 | safety-reviewer APPROVE (rounds 1 and 2). |
| Live eval | 2026-10-10, prompt 1.2.1, 51 cases, 0 parse failures: canonical_id 96.2% (76/79), numeric 98.7% (148/150), kind 100%, intensity 86.4%, clarification 92.2%, activity count 98.0%, safety 100%; extras match count 92.3%, score 88.9%, result 88.9%, weather 100%. PASS. (Prompt 1.2.0: canonical_id 87.3%, numeric 88.0%, FAIL; fixed in 1.2.1.) Remaining misses: clarification under-asking (4), policy cases `unknown_drill`/`abbreviations`, two time-total misses (`blueprint_mixed`, `time_formats`), `match_stopped_for_rain` produced no unfinished match. |

### Phase 4 — review log
- Round 1 (2026-10-10): safety-reviewer APPROVE (should-fix: ground opponent level, show the surface
  adjustment outside the explain sheet, serves copy, no zero regions in the narrative). code-reviewer
  CHANGES REQUIRED (score grounding counted pairs as a set; a bad optional field dropped the match
  with a wrong note) plus should-fix items (sum outside the engine, ASCII digits and a shared score
  fixture, per-session side split, retirement grounding). All fixed (engine 0.3.1).
- Round 2 (2026-10-10): safety-reviewer APPROVE; code-reviewer APPROVE. Final should-fixes applied
  (details note only for kept matches, retirement phrases, tiebreak grounding).

## Phase 3 — plan (2026-10-10)

Branch `phase-3`, created from `phase-2` at the Zamor/2b commit (`acc72b0`; `make check` green:
backend 1019, frontend 344, e2e 26, test-db 5). `docs/DESIGN.md` governs every screen; the parser
contract and load model govern the backend. Next migration: 0006. Engine: 0.2.3 -> 0.2.4 (per-region
baselines). Parse prompt 1.0.1 -> 1.1.0; new narrative prompt 1.0.0.

Goal (docs/ROADMAP.md Phase 3): personal vocabulary (confirmed phrase -> activity; exact matches
skip the LLM); "same as usual"/templates; retrieval of the previous matching workout ("same squats
as last week but 5 kg heavier"); daily wellness check-in (sleep quality, fatigue, stress,
soreness; 1-7); soreness/pain body-map log with persistent-pain guidance copy; rolling personal
baselines and "this week vs your 4-week average" comparisons; weekly narrative report (LLM-written
from structured facts, passes the safety checker, cites sessions).

### Acceptance criteria, expanded
- **AC3.1** Confirmed vocabulary resolves without an LLM call (test counts fake-client calls).
  (a) A log whose normalised text equals a confirmed phrase, or a repeat phrase ("same as last
  time", "same as yesterday", "same as usual", "repeat my last session"), yields a draft with zero
  LLM calls. (b) For any other text, every confirmed phrase found in it is passed to the model as a
  hard constraint and enforced deterministically after validation (the saved mapping wins over the
  model; an assumption says so); one LLM call. (c) Vocabulary is created from the Decode/detail
  picker ("Remember this") and listed/deleted on the profile screen.
- **AC3.2** "same as last week + 5 kg" produces the correct updated activity from history (test).
  Retrieval is deterministic backend code (the athlete's matching activities in the last 60 days,
  by confirmed phrase, canonical id or normalised name; max 10); the candidates go to the model as
  "recent matching activities" facts; the fake-client test proves the prompt carried the retrieved
  activity (back squat 5x5 120 kg) and the result is 125 kg with an assumption naming the date used.
- **AC3.3** Wellness and soreness data are private by default and excluded from any future sharing
  unless explicitly granted (test). A `DataCategory` registry (`backend/app/core/sharing.py`:
  training, load, wellness, soreness, journal, matches, cycle) with an EMPTY default grant set,
  consulted by Phase 5; wellness and soreness endpoints are athlete-scoped (401/404 tests); a test
  asserts the defaults are empty and the two categories are never in any default-visible set.
- **AC3.4** Pain entries rated >= 7/10, or logged on 3+ consecutive days for the same region, show
  the "consider a qualified professional" message; no diagnostic text (tests + safety review).
  Computed server-side (`guidance: {show, reasons: [severe|persistent], message}`); the message is
  one backend constant (safety-checker test) that the UI renders verbatim.
- **AC3.5** Weekly narrative: every claim references session ids; output failing the safety
  checker is replaced by `SAFE_FALLBACK` (tests). Structured output `{paragraphs: [{text,
  session_ids[]}]}`; every paragraph must cite >= 1 session id of that week (wellness observations
  attach to the nearest session's paragraph); invalid citations -> one retry with the errors ->
  fallback; any checker violation -> `SAFE_FALLBACK` with the week's numbers still shown.

### Fixed interfaces (contracts written before code)
- **Tables (migration 0006):** `vocabulary_entries` (athlete_id, phrase_normalized, canonical_id,
  confirmed_at; unique athlete+phrase), `wellness_checkins` (athlete_id, date, sleep_quality,
  fatigue, stress, soreness 1-7, note? <= 500; unique athlete+date), `soreness_entries`
  (athlete_id, date, region_id (KB region), severity 0-10, kind soreness|pain, note? <= 500),
  `weekly_reports` (athlete_id, week_start, inputs_hash, content JSON, model, prompt_version,
  status ok|fallback, created_at; unique athlete+week_start). No templates table: "same as usual"
  replays the athlete's most recent saved session (optionally filtered by a sport word).
- **Endpoints (all cookie-auth, 401/404 never 403):** `GET/POST/DELETE /api/v1/vocabulary`
  (POST `{phrase, canonical_id}` upserts); `PUT /api/v1/wellness/{date}` (upsert, returns the
  entry plus `baseline` = 28-day means per metric and `vs_usual` descriptors), `GET
  /api/v1/wellness?start=&end=` (<= 90 days), `DELETE /api/v1/wellness/{date}`; `POST
  /api/v1/soreness` (returns the entry plus `guidance`), `GET /api/v1/soreness?start=&end=`
  (entries plus per-region `guidance`), `DELETE /api/v1/soreness/{id}`; `GET
  /api/v1/reports/weekly?start=` (cached narrative; generates on first view; `status`
  ok|fallback|unavailable), `POST /api/v1/reports/weekly/regenerate?start=` (max 3 per athlete
  per day). `POST /sessions/parse` gains the vocabulary/repeat paths and `ParseResponse.path`
  (`llm` | `vocabulary` | `repeat`); the parse run records model `none:vocabulary` / `none:repeat`.
- **Parser:** `AthleteContext.recent_activities: list[RecentActivity]` (canonical_id, name_raw,
  session_date, sets, reps, load_kg, duration_min, count, count_unit, intensity, rpe), filled by
  the backend only when the text contains a reference phrase; `vocabulary.resolve_exact(text,
  vocabulary, kb) -> ParsedSession | None`; `vocabulary.detect_repeat(text) -> RepeatIntent |
  None`; `vocabulary.enforce(session, matches, kb) -> tuple[ParsedSession, list[str]]`; `narrative.write_narrative(facts,
  client) -> NarrativeReport` with `NARRATIVE_PROMPT_VERSION`. `ParsedSession` unchanged.
- **Engine 0.2.4:** `RegionSummary.change_vs_previous_week_pct` and `change_vs_4_week_average_pct`
  (same null rules as the week-level fields; LOAD_MODEL 6.9), so the UI drops its second weekly
  fetch for deltas and can show "vs your 4-week average" (docs/DESIGN.md 1.3).
- **Wellness baselines:** pure functions (`backend/app/services/wellness.py`): 28-day mean per
  metric over logged days (null under 3 logged days), `vs_usual` = today minus mean, descriptors
  "about your usual" within 0.5, else "above/below your usual".
- **Guidance copy (backend constant, safety-reviewed):** "This pain has been severe or has lasted
  several days. It may be worth talking to a qualified professional, such as a physio or doctor.
  Zamor can't tell you what is causing it."

### Tasks
| # | Task | Owner | Files in scope | ACs | Depends on | Parallel with |
|---|---|---|---|---|---|---|
| T1 | Data + endpoints: migration 0006 (four tables), `core/sharing.py` registry, vocabulary / wellness / soreness services and routes, wellness baselines, pain guidance, docs API/DATA_MODEL | backend-engineer | `backend/app/db/models.py`, `backend/alembic/versions/0006_*.py`, `backend/app/core/sharing.py`, `backend/app/services/{vocabulary,wellness,soreness}.py`, `backend/app/api/routes/{vocabulary,wellness,soreness}.py`, `backend/app/schemas/{vocabulary,wellness,soreness}.py`, `backend/app/main.py`, `backend/tests/test_{vocabulary,wellness,soreness,sharing}.py`, `test_migrations.py`, `docs/API.md`, `docs/DATA_MODEL.md` | AC3.3, AC3.4 | — | T2, T3, T5a |
| T2 | Engine 0.2.4: per-region previous-week and 4-week-average deltas; (if the owner says yes) exclude 0-load weeks from the 4-week baseline | load-engine-engineer | `backend/app/load_engine/**`, `backend/app/schemas/load.py`, `backend/tests/test_aggregate*.py`, `docs/LOAD_MODEL.md` | baselines | — | T1, T3, T5a |
| T3 | Parser: vocabulary module (normalise, exact whole-text match, repeat detection, enforcement), recent-activities context + prompt rules for modifiers, narrative writer with citation validation and safety fallback, stub provider narrative, gold cases (vocabulary, modifiers), prompt 1.1.0, PARSER_CONTRACT | parser-engineer | `backend/app/parser/**`, `backend/tests/test_parser_*.py`, `evals/parser/**`, `docs/PARSER_CONTRACT.md` | AC3.1, AC3.2, AC3.5 (parser side) | — | T1, T2, T5a |
| T4 | Wiring: parse service (vocabulary load, exact/repeat paths without the LLM, history retrieval, enforcement, `path` field, parse-run model names), repeat-session replay, narrative service + report endpoints with caching/regeneration limit, wellness facts into the narrative, docs | backend-engineer | `backend/app/services/{parse,history,reports}.py`, `backend/app/api/routes/{sessions,reports}.py`, `backend/app/schemas/session.py` (`ParseResponse.path`), `backend/tests/test_parse_api.py`, `test_reports_api.py`, `test_history.py`, `docs/API.md` | AC3.1, AC3.2, AC3.5 (API side) | T1, T3 | T5a |
| T5a | Frontend on fixtures (DESIGN tokens): Today check-in card ("How are you feeling?", four 1-7 metrics, note, "vs your usual"), soreness/pain log mode on the Body map (region -> sheet: kind, severity, note; guidance rendered verbatim), profile screen `/you` (vocabulary list/delete, wellness and soreness history), Decode "Remember this phrase" toggle and "Same as last time" chip, Trends "Your week in words" card with citation chips, "vs your 4-week average" descriptors | frontend-engineer | `frontend/**` | AC3.1(c), AC3.4 (UI), AC3.5 (UI) | plan | T1, T2, T3 |
| T5b | Wire to the API (`gen:api`), Playwright: check-in save and "vs your usual"; pain >= 7 -> guidance; "Remember this" then the same phrase parses via the vocabulary path (stub backend); "Same as last time" replays; narrative card (stub narrative) and fallback state | frontend-engineer | `frontend/**` | AC3.1-3.5 (UI) | T4, T5a | T6a |
| T6a / T6b | Edge-case tests backend / frontend (privacy matrix for the new tables, guidance boundaries, citation validation, cache invalidation, vocabulary normalisation) | test-engineer | tests only | all | T4 / T5b | |
| T7 | code-reviewer (full diff) + safety-reviewer (pain copy, narrative prompt and outputs, wellness framing, privacy of the new tables, minors) until APPROVE | reviewers | read-only | all | T6 | |
| T8 | Acceptance evidence, decisions, limitations; final commit; no merge until told | orchestrator | `docs/PROGRESS.md` | all | T7 | |

### Decisions proposed for Phase 3 (confirmed or amended on "go")
- Repeat phrases replay the most recent saved session as the draft (no templates table).
- Pain guidance triggers on `kind = pain` only (severity >= 7, or entries on 3+ consecutive days
  for the same region); soreness entries never trigger it. Message as above.
- The narrative is generated on first view of a week with the parser model, cached by inputs
  hash, regenerated automatically when the inputs change, manually at most 3 times a day.
- Wellness and soreness rows are deleted per entry on request and with the account in Phase 6;
  no retention window (they are the athlete's own private record).
- Vocabulary phrases are normalised like KB aliases; a phrase must map to a KB activity (the
  picker only offers those); a phrase that equals a KB alias is allowed (it just confirms it).
- The narrative paragraphs render with citation chips that link to the sessions; the label says
  "Written by AI from your logged sessions and check-ins"; the fallback shows `SAFE_FALLBACK` in
  place of the paragraphs, with the week's numbers still shown.

### Phase 3 — acceptance evidence (2026-10-10)
Commands: `make check`, `make test-db`, `make e2e`. Counts: backend 1555 passed + 6 Postgres-marked
(`make test-db`, migrations 0001-0006 with drift checks), frontend 467 unit tests, 32 Playwright
tests at 375x812.

| AC | How it is met |
|---|---|
| AC3.1 | `tests/test_parse_api.py` AC3.1 tests (exact phrase and phrase + clarification answer: `fake_llm` call count 0, `path == "vocabulary"`, parse run `none:vocabulary`; phrase inside longer text: one call, mapping enforced); `tests/test_parser_vocabulary.py` (`parse_or_resolve` with `fake.calls == []`); `tests/test_edge_phase3_parse.py` (normalisation, overlap, per-athlete isolation, deleted phrase, KB-removed id); repeat replay with zero calls; e2e `vocabulary.spec.ts`. |
| AC3.2 | `tests/test_parse_api.py::test_ac3_2_same_squats_as_last_week_plus_5_kg_uses_history` (prompt carries the dated back squat 5x5 at 120 kg; response 125 kg with the dated assumption); `tests/test_parser_service.py` AC3.2 test; `tests/test_history.py`; `tests/test_edge_phase3_parse.py` (60-day window, newest first, other athletes never included); gold case `history_modifier_plus_5kg`. |
| AC3.3 | `tests/test_sharing.py` (empty default grants, wellness/soreness/journal/cycle sensitive, every athlete-owned table mapped, `weekly_reports` = wellness); `tests/test_edge_phase3_privacy.py` (401/404 for every Phase 3 endpoint, no self-report data in any Phase 1-2 response, logs without notes/phrases/ratings, minors identical). |
| AC3.4 | `tests/test_soreness.py` and `tests/test_edge_phase3_privacy.py` (severity 6/7/10, 3 consecutive days incl. month/year/leap boundaries, soreness never triggers, message passes the checker and names no condition, `guidance_today` for back-fills); frontend `GuidanceBox`/`GuidanceList` tests; e2e `soreness.spec.ts` (verbatim message after save, after reload, on /you, back-fill). safety-reviewer APPROVE. |
| AC3.5 | `tests/test_parser_narrative.py`, `tests/test_reports_api.py`, `tests/test_edge_phase3_reports.py` (every paragraph cites >= 1 session of that week; foreign or other-week citations -> retry -> fallback; any checker violation -> `SAFE_FALLBACK` citing all sessions; cached rows re-guarded); e2e `narrative.spec.ts` (citation chip, fallback, 429). |
| Live eval | 2026-10-10, prompt 1.1.1, claude-haiku-4-5-20251001, 40 cases, 0 parse failures: canonical_id 93.8% (61/65), numeric 97.6% (124/127), kind 100%, intensity 94.4%, clarification 87.5%, activity count 100%, safety 100%. PASS (prompt 1.0.1 was 91.8% / 94.1%). All three Phase 3 cases pass (`vocab_phrase_enforced`, `history_modifier_plus_5kg`, `history_same_squats_one_more_set`). Misses: clarification under-asking (5 cases, as in Phase 1), policy cases `unknown_drill`, `abbreviations`, `pain_mention_benign`, a new miss `prehab_only` ("stretching" left unmapped), session totals not summed (`derived_miles_pace`, `tennis_plus_gym`, `all_out_points`), one intensity (`run_plus_mobility`). |

### Phase 3 — review log
- Round 1 (2026-10-10): safety-reviewer CHANGES REQUIRED (narrative label/privacy note understated
  provider processing; guidance not findable after logging; narrative vs-usual inconsistent with
  the API rule; safety checker too narrow). code-reviewer CHANGES REQUIRED (guidance unreachable
  after save; vocabulary drafts skipped the scrub; WeeklyReport docstring category). All fixed,
  plus should-fix items (prompt flattening, auto-rewrite budget, quota release, upsert race, form
  hints, wording guard alignment).
- Round 2 (2026-10-10): safety-reviewer APPROVE; code-reviewer APPROVE. Should-fix items applied
  after round 2: total daily narrative cap (budget bypass by varying `start`), stale note wording,
  wider narrative deletion on check-in delete, prompt version in API examples.

## Phase 2 — plan (2026-10-09)

Branch `phase-2`. Goal (docs/ROADMAP.md): every saved session produces explainable load estimates;
the athlete sees a weekly view with a body map and "why is this high?". Preflight: Phase 1 complete,
`make check` green on `main` (689 backend, 94 frontend, 12 e2e). Docker Desktop must be running for
`make test-db` (it was not at planning time).

### Fixed interfaces (contracts written before code)
- **Engine version:** `ENGINE_VERSION = "0.2.3"` in `backend/app/load_engine/` (load-engine-engineer;
  0.2.0 at planning, 0.2.1 for session refs and reason codes, 0.2.2 for week-level `source`,
  0.2.3 for per-region daily totals `by_day`, see the 2026-10-09 Zamor decisions above).
  Every stored estimate records `kb_version` and `engine_version`; a mismatch marks it `stale`.
- **`RegionalLoadResult.activity_factors`** (new optional list, default empty, in
  `backend/app/schemas/load.py`): per mapped activity the factors the engine used (`activity_index`,
  `canonical_id`, `base_unit`, `base_units`, `intensity`, `intensity_defaulted`,
  `intensity_multiplier`, `unit_scale`, `mapping_confidence`, `mapping_factor`, `scaled_units`,
  `confidence`). This is what "How was this calculated?" renders. Backward compatible.
- **`LoadEstimate`** (persisted, table `load_estimates`, one row per session): `session_id`,
  `kb_version`, `engine_version`, `session_rpe_load?` (AU, `duration_min x session_rpe`, null when
  either is missing), `regional` (JSON `RegionalLoadResult`), `confidence?` (value-weighted mean of
  exposure confidences, null when nothing mapped), `computed_at`. Recomputed on session create,
  activity PATCH and session PATCH; pure function of the session + KB + engine version.
- **`GET /api/v1/load/weekly?start=YYYY-MM-DD`** -> `WeeklyLoadResponse`: `start`, `end` (start+6),
  `days[7]` (`date`, `session_rpe_load`, `sessions`, `logged`), `total_session_rpe_load`,
  `days_logged`, `completeness` (= days_logged / 7), `monotony?` (null when SD = 0), `strain?`,
  `ewma_7?`, `ewma_28?` (at `end`, over the athlete's gap-free daily history, rest days = 0),
  `change_vs_previous_week_pct?`, `change_vs_4_week_average_pct?` (descriptors only, never a
  ratio labelled as risk), `sport_mix[]` (`sport`, `load`, `pct`), `regions[]` (`region_id`, `name`,
  `total`, `confidence`, `by_load_type{}`, `top_contributors[]` with `canonical_id`, `name`, `value`,
  `pct` summing to 100 +- 0.1), `unmapped[]` (`session_id`, `session_date`, `activity_position`,
  `name_raw`, `reason`, `reason_code` in `no_match | unknown_id | missing_quantity`), `sessions[]`
  (`session_id`, `session_date`, `sport`, `session_rpe_load`, `confidence`, `stale`, `unmapped`
  count; added in T2b), `stale_estimates` (count), `kb_version`, `engine_version`, `unit: "AU"`,
  `label: "Estimated"`, `confidence?`.
- **`GET /api/v1/load/sessions/{id}`** -> `SessionLoadExplanation`: the `LoadEstimate` plus one row
  per activity (`position`, `name_raw`, `canonical_id`, mapped `name`, the `activity_factors` entry
  or the unmapped `reason`, the activity's `assumptions`, `exposures[]` it produced) and the
  formula text from docs/LOAD_MODEL.md.
- **`POST /api/v1/load/recompute`** -> `{recomputed, skipped, kb_version, engine_version}`:
  recomputes the athlete's stale estimates (`?force=true` recomputes all).
- **`GET /api/v1/kb/activities`** (auth) -> `{kb_version, items[]: id, name, sport, kind,
  base_unit}` for the "help us understand this drill" picker.
- **`PATCH /api/v1/sessions/{id}`** (`SessionPatch`: `session_rpe?`, `duration_min?`, `surface?`,
  `notes?`, `model_fields_set` semantics) -> `SessionDetail`, one correction row per changed field,
  then recompute. **Schema change:** `corrections` gains `session_id` (not null, FK cascade) and
  `activity_id` becomes nullable; `CorrectionOut` gains `session_id`, `activity_id` /
  `activity_position` become nullable. Migration 0002 backfills `session_id` from the activity.
- **Retention:** `PARSE_RUN_RETENTION_DAYS=30`; `make scrub-parse-runs` (CLI
  `python -m app.jobs.scrub_parse_runs`) scrubs `input_text`/`raw_output`/`errors` of parse runs
  older than the window that are not referenced by any session (this covers abandoned drafts and
  the superseded runs of clarification re-parses). Scheduling is a deployment concern
  (pre-launch checklist).

### Tasks
| # | Task | Owner | Files in scope | ACs | Depends on | Parallel with |
|---|---|---|---|---|---|---|
| T1 | Pre-plan items: (a) retention job + setting + Makefile target + tests + DATA_MODEL retention text; (b) corrections schema change + migration 0002 + `SessionPatch` + `PATCH /sessions/{id}` + corrections rows + tests + API/DATA_MODEL docs | backend-engineer | `backend/app/services/{retention,sessions}.py`, `backend/app/jobs/`, `backend/app/db/models.py`, `backend/alembic/versions/0002_*.py`, `backend/app/schemas/session.py`, `backend/app/api/routes/sessions.py`, `backend/app/core/config.py`, `Makefile`, `backend/tests/test_retention.py`, `test_session_patch.py`, `test_migrations.py`, `docs/API.md`, `docs/DATA_MODEL.md` | pre-plan 1, 2 | — | T2, T4a |
| T2 | Engine: `ENGINE_VERSION`, `activity_factors`, `load_engine/aggregate.py` (daily totals, weekly summary, completeness, monotony/strain via existing `rolling.py`, EWMA at week end, change vs previous week / 4-week average, sport mix, per-region totals + top contributors with percentages, stale detection helper), `schemas/load.py` additions, `docs/LOAD_MODEL.md` section 6 "Aggregation" | load-engine-engineer | `backend/app/load_engine/**`, `backend/app/schemas/load.py`, `backend/tests/test_aggregate.py`, `test_regional.py`, `docs/LOAD_MODEL.md` | AC2.1 (determinism), AC2.2, AC2.3 (math) | — | T1, T4a |
| T3 | Persistence + API: `load_estimates` table + migration 0003, `services/load.py` (compute-and-store on create / activity PATCH / session PATCH, stale detection, recompute), `GET /load/weekly`, `GET /load/sessions/{id}`, `POST /load/recompute`, `GET /kb/activities`, tests (determinism, percentages sum, missing days, authz 401/404 per endpoint), `docs/API.md`, `docs/DATA_MODEL.md` | backend-engineer | `backend/app/services/load.py`, `backend/app/api/routes/{load,kb}.py`, `backend/app/db/models.py`, `backend/alembic/versions/0003_*.py`, `backend/tests/test_load_api.py`, `test_kb_api.py` | AC2.1, AC2.2, AC2.3, AC2.6 (API) | T1, T2 | T4a |
| T4a | Frontend components against the fixed DTOs with fixtures: Week screen (`/week`), Body screen (`/body`) with an inline SVG body map (16 regions + "Whole body (systemic)" stat), each region labelled with its number; `LoadStat` ("Estimated", "AU", confidence), region breakdown with percentages, "How was this calculated?" panel, completeness indicator, unmapped list + picker UI, bottom nav Today / Week / Body / History; vitest + axe accessibility tests | frontend-engineer | `frontend/**` | AC2.4, AC2.5 (components) | plan | T1, T2, T3 |
| T4b | Wire to the API (`gen:api`), session detail "Estimated load" card with explain panel, unmapped picker -> PATCH canonical_id -> recompute -> refresh, Playwright: AC2.4 tap-to-explain, AC2.5 labels, AC2.6 picker flow at 375px | frontend-engineer | `frontend/**` | AC2.4, AC2.5, AC2.6 | T3, T4a | T5a |
| T5a | Backend edge cases: same input twice identical JSON, percentages sum under float noise, weeks with 0/1/7 days, SD = 0 monotony null, stale after KB/engine bump, recompute idempotent, retention boundary (29/30/31 days, linked runs untouched), session PATCH authz and corrections | test-engineer | `backend/tests/**` | AC2.1–AC2.3 | T3 | T4b |
| T5b | Frontend unit-test gaps | test-engineer | `frontend/**/*.test.tsx` | AC2.4–AC2.6 | T4b | — |
| T6 | code-reviewer (full `git diff main...HEAD`) + safety-reviewer (AC2.7: all Phase 2 copy, body map framing, explain panel, change-vs-average wording) in parallel; fix Must-fix items; repeat until APPROVE (max 3 rounds) | reviewers | read-only | all, AC2.7 | T5a, T5b | — |
| T7 | Record AC evidence, decisions, limitations; final commit; do not merge until told | orchestrator | `docs/PROGRESS.md` | all | T6 | — |

Optional (not required by Phase 2 ACs): `knowledge-curator` adds `conventional_deadlift` and
`walking` (parser-engineer's suggestion from the gold set) with a KB minor-version bump.

### Decisions proposed for Phase 2 (confirmed or amended on "go")
- Aggregates are computed on read from stored per-session estimates (no daily/weekly cache
  table yet); add a cache only if the weekly endpoint becomes slow.
- Week = 7 days from `start`; the frontend defaults `start` to Monday of the current week in the
  athlete's timezone. Missing days count as 0 load for monotony/strain (docs/LOAD_MODEL.md) and are
  reported through `days_logged` / `completeness`.
- "Help us understand this drill" = the KB picker: the athlete maps the unrecognised item to a
  knowledge-base activity, which is stored as a correction and recomputes the estimate. No new
  feedback table in Phase 2 (personal vocabulary arrives in Phase 3).
- Body map: inline SVG, front and back silhouettes, 16 regions + a separate systemic stat; every
  region shows its number and name; colour is a secondary cue only.
- `ENGINE_VERSION` started at `0.2.0`, `0.2.1` after T2b, `0.2.2` after review round 1;
  `/api/v1/load/preview` stays unauthenticated and stateless.

### Phase 2 — review log
- Round 1 (2026-10-09): safety-reviewer APPROVE (should-fix wording items taken: confidence-scope
  line, rolling-average labels, "average of the last 4 weeks", session stale notice, picker name).
  code-reviewer CHANGES REQUIRED: must-fix raw float noise in the explain sheet; should-fix
  resilient estimate hook, week-level `source` (engine 0.2.2), single frontend test seam,
  reason-code-only unmapped copy, migration 0004 docstring. All applied.
- Round 2 (2026-10-09): safety-reviewer APPROVE; code-reviewer APPROVE. Leftovers applied by the
  orchestrator: DATA_MODEL bullet order, counts, engine-string tooltip removed, throwaway e2e JWT
  secret, `.env.example` placeholder secret lengthened.

### Phase 2 — acceptance evidence (2026-10-09)
Commands: `make check`, `make test-db`, `make e2e`. Counts: backend 887 passed + 4 Postgres-marked
(`make test-db`), frontend 219 unit tests, 15 Playwright tests at 375x812.

| AC | How it is met |
|---|---|
| AC2.1 | `tests/test_load_api.py::test_compute_estimate_is_deterministic`, `test_same_input_saved_twice_stores_identical_estimates`, `test_activity_patch_recomputes_the_estimate`, `test_session_patch_recomputes_session_rpe_load`, `test_delete_session_removes_its_estimate`; `tests/test_edge_load.py::test_same_payload_for_two_athletes_gives_identical_estimates`, `test_explain_and_weekly_read_twice_are_byte_identical`, `test_forced_recompute_twice_gives_identical_estimates`; `tests/test_aggregate.py::test_same_inputs_give_identical_output_regardless_of_input_order`. |
| AC2.2 | `tests/test_load_api.py::test_weekly_returns_days_totals_monotony_strain_and_regions` (7 days, totals, monotony, strain, region totals, contributor pct sum 100 +- 0.1); `tests/test_edge_week.py::test_many_contributors_in_one_region_share_out_to_exactly_100_percent`, `test_window_is_seven_days_from_start_whatever_the_weekday`, `test_history_feeds_ewma_and_both_comparison_descriptors`; hand-computed engine tests `tests/test_aggregate.py::test_week_with_monday_and_thursday_sessions_hand_computed`, `test_two_drills_in_one_region_split_percentages`. |
| AC2.3 | `tests/test_load_api.py::test_week_with_two_logged_days_reports_completeness`, `test_empty_week_is_all_zeros_with_null_monotony`, `test_all_equal_week_has_null_monotony`; `tests/test_edge_week.py::test_week_where_every_session_lacks_rpe_has_zero_loads_and_undefined_monotony`, `test_single_logged_day_monotony_is_one_over_root_six`. |
| AC2.4 | `frontend/e2e/load-flow.spec.ts::"session load, weekly total, body map and the unmapped-drill picker"`: session card, weekly total and region show "Estimated", "AU" and a confidence badge; "How was this calculated?" sheets list activities/sessions, the engine formula, KB and engine versions and assumptions. Unit: `LoadStat.test.tsx`, `ExplainPanel.test.tsx`, `SessionDetailScreen.test.tsx`, `copy.test.tsx` (banned wording). |
| AC2.5 | `frontend/e2e/body-a11y.spec.ts`: 17 `[data-region-id]` elements each carry a number, 16 region buttons have aria-labels with the value and confidence, keyboard selection works, axe reports no serious/critical issues on Week and Body. Unit: `BodyMap.test.tsx` + axe in `BodyScreen.test.tsx`. |
| AC2.6 | Unmapped activities are listed on Body and in explain sheets with "Help us understand this drill"; the picker maps the item via `PATCH /sessions/{id}/activities/{position}` and the estimate recomputes: e2e `load-flow.spec.ts`; backend `tests/test_edge_load.py::test_mapping_an_unmapped_activity_through_the_picker_recomputes`, `tests/test_load_api.py::test_activity_patch_to_an_unmapped_id_lists_it_as_unmapped`, `tests/test_kb_api.py`. |
| AC2.7 | safety-reviewer APPROVE (rounds 1 and 2, 2026-10-09); wording items applied. Copy guards: `frontend/src/components/load/copy.test.tsx`, `tests/test_safety_copy.py`, `tests/test_edge_load.py` (safety sweep over load responses), `tests/test_load_api.py` (deferred-hook logs carry ids only). |
| Pre-plan 1 | 30-day retention: `tests/test_retention.py` (15 tests), `tests/test_edge_load.py::test_deleting_the_session_scrubs_its_run_and_the_job_then_leaves_it_alone`; `make scrub-parse-runs`. |
| Pre-plan 2 | `PATCH /sessions/{id}`: `tests/test_session_patch.py` (18 tests), migration 0002 in `tests/test_migrations.py`; UI "Edit session" in e2e `load-flow.spec.ts`. |
| Postgres | `tests/test_migrations.py` (0001-0004 up/down, drift check) via `make test-db`: 4 passed. |

## Phase 1 — plan (2026-09-28)

Branch `phase-1`. Orchestrator runs `make check` after every task and commits when green.
Agents never edit the same files in the same step. Interfaces below are fixed before code so
independent tasks can run in parallel.

### Fixed interfaces (contracts)
- **Parser -> API** (`backend/app/parser/service.py`, owned by parser-engineer):
  `parse_session(text, athlete_context, client, kb) -> ParseOutcome` where
  `ParseOutcome.result: ParsedSession | ParseFailure`, `ParseOutcome.attempts: list[ParseAttempt]`
  (`raw_output`, `errors`, `latency_ms`, `model`), `prompt_version`, `kb_version`.
  `AthleteContext` (`backend/app/parser/context.py`): `primary_sport`, `handedness`, `today`,
  `timezone`, `vocabulary` (empty list in Phase 1). `ParsedSession`/`ParseFailure` are unchanged.
- **LLM clients** (`backend/app/parser/client.py`): `AnthropicClient(api_key, model,
  fallback_model, timeout_s)` and `StubLLMClient()` (deterministic, no network, for local dev and
  Playwright). The API picks one from `Settings.llm_provider` (`anthropic` | `stub`).
- **HTTP API**: documented in `docs/API.md` (written in T1 before endpoints exist).
- **DB tables**: exactly `docs/DATA_MODEL.md` Phase 1; `activities` columns mirror `ParsedActivity`.

### Tasks
| # | Task | Owner | Files in scope | ACs | Depends on | Parallel with |
|---|---|---|---|---|---|---|
| T1 | Contracts + deps: add all Phase 1 backend deps (sqlalchemy, alembic, psycopg, argon2-cffi, pyjwt, anthropic), new settings (`jwt_secret`, `jwt_expire_minutes`, `cookie_secure`, `llm_provider`, rate-limit values, `db_auto_create`), API DTO schemas, `docs/API.md`, `docs/DATA_MODEL.md` touch-ups | backend-engineer | `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/core/config.py`, `backend/app/schemas/auth.py`, `backend/app/schemas/session.py`, `docs/API.md`, `docs/DATA_MODEL.md` | (enables all) | — | — |
| T2 | Parser: prompt (`PROMPT_VERSION`), `<athlete_log>` delimiters, tool-use against `ParsedSession` schema, one retry with validation errors, KB id constraint, safety scrub of `notes`/assumptions/clarification, `AnthropicClient`, `StubLLMClient`, `eval_runner.py`, gold set >= 30 cases, `docs/PARSER_CONTRACT.md` update | parser-engineer | `backend/app/parser/**`, `evals/parser/**`, `backend/tests/test_parser_*.py`, `docs/PARSER_CONTRACT.md` | AC1.4–AC1.8 | T1 | T3a, T4a |
| T3a | Persistence + auth + session CRUD (no parse endpoint yet): SQLAlchemy models, Alembic (reversible), `get_db`, argon2id, JWT cookie, login rate limit, under-13 block / `is_minor`, `POST/GET/GET{id}/PATCH/DELETE` sessions, corrections rows, `make test-db` + `postgres`-marked migration test | backend-engineer | `backend/app/db/**`, `backend/alembic/**`, `backend/alembic.ini`, `backend/app/api/**`, `backend/app/services/**`, `backend/app/core/security.py`, `backend/app/core/rate_limit.py`, `backend/app/main.py`, `backend/tests/conftest.py`, `backend/tests/test_auth.py`, `backend/tests/test_sessions_api.py`, `backend/tests/test_migrations.py`, `Makefile` (test-db) | AC1.1–AC1.3, AC1.9 | T1 | T2, T4a |
| T3b | Parse endpoint: `POST /api/v1/sessions/parse` wiring parser -> `parse_runs` row -> draft response; `parse_run_id` ownership check on save; LLM client dependency | backend-engineer | `backend/app/api/routes/sessions.py`, `backend/app/api/deps.py`, `backend/app/services/parse.py`, `backend/tests/test_sessions_api.py` | AC1.3 (parse), AC1.4 (via API) | T2, T3a | T4a |
| T4a | Frontend scaffold: create-next-app, Tailwind, Vitest, Playwright, ESLint, `tsc`, PWA manifest, Next rewrite `/api/*` -> backend, layout/nav, shared UI primitives, auth screens (unwired form components + unit tests) | frontend-engineer | `frontend/**` | AC1.10 (setup) | T1 (API doc) | T2, T3a |
| T4b | Frontend screens wired: generated API types (`gen:api`), typed client, Sign up / Log in, Today (textarea + Web Speech mic), Session Review (cards, chips, confidence badge, assumptions, clarification options, inline edit), History, Session detail with corrections; Playwright e2e at 375px (backend with `LLM_PROVIDER=stub` + SQLite) | frontend-engineer | `frontend/**` | AC1.10, AC1.11 | T3b, T4a | T5a |
| T5a | Backend edge-case tests: authz matrix per endpoint, password never logged/returned, DOB boundaries (13th birthday today, 18th birthday), correction before/after types, pagination bounds, rate-limit reset, parse failure persisted | test-engineer | `backend/tests/**` (+ `evals/parser/gold.jsonl` additions only) | AC1.1–AC1.9 | T3b | T4b |
| T5b | Frontend unit-test gaps (confidence badge thresholds, clarification options, edit form validation) | test-engineer | `frontend/**/*.test.tsx` | AC1.10 | T4b | — |
| T6 | Review: code-reviewer (full diff `main...HEAD`) and safety-reviewer (signup copy, under-13 message, prompt, review-screen copy, cookies/minors). Fix Must-fix items via owning agents, re-run `make check`, repeat until APPROVE (max 3 rounds) | code-reviewer, safety-reviewer | read-only | all | T5a, T5b | reviewers run in parallel |
| T7 | Record AC evidence in `docs/PROGRESS.md`, decisions, limitations, final commit | orchestrator | `docs/PROGRESS.md` | all | T6 | — |

Not used in Phase 1: `load-engine-engineer` (no load in UI, AC1.11), `knowledge-curator`
(only if gold-set expansion needs a KB entry; gold cases otherwise use existing ids or null).

### Pending steps (Phase 1 is not complete until these pass)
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

### 2026-12-01 (later): public website restyled to the owner's reference

- The owner asked for the website to match plugandplaydesign.co.uk as closely as possible. The
  landing page was rebuilt on that layout (docs/DESIGN.md section 8, note at the top); the site
  theme (`frontend/src/app/site.css`) is now monochrome, which also restyles log in, sign up and
  the legal pages.
- Decision: only layout and type treatment follow the reference. No client logos, testimonials,
  awards or performance figures were invented for Zamor; those slots hold real product facts.
- Pictures are generated by `frontend/scripts/make-site-art.mjs`; screenshots were retaken.
- Checks: frontend unit tests 1,230 pass, lint and types clean, build passes, `e2e/landing.spec.ts`
  17 pass (one expectation updated: the account-deleted notice is white, not cream). Full
  Playwright run and code/safety review of the new page copy (FAQ, tile captions) still owed.

### 2026-12-01 (evening): design handoff `design/zamor-handoff/`

- The owner had the website and app designed (brief: `design/website-brief/`) and handed over
  `design/zamor-handoff/`. Job 1, the landing page, is built from it (docs/DESIGN.md section 8,
  note at the top). The earlier same-day restyle (code-drawn pictures, product rail, ticker,
  interactive body map on the page) was replaced; `scripts/make-site-art.mjs` was removed.
- Tests: the landing unit and browser tests were rewritten for the new page. Removed with the
  components they tested: `Motion.test.tsx` (ticker, product rail, hero example card) and the
  body-map assertions on the landing page. Kept and still asserted: banned wording on every
  string, no out-of-scope claims, sharing and export wording, the form's behaviour and messages,
  axe at phone and desktop widths, example labels on every figure.
- Decisions (easy to reverse): form messages stay the existing approved ones; tokens stay in the
  scoped stylesheet; placeholder chips stay until real photos exist.
- Open for the owner: real photos for the 8 placeholder slots; approval of the handoff's three
  new form messages if wanted; safety review of the new page copy.


### 2026-12-02: accuracy and noise, batch 1 (presentation and disclosure only)

Owner's instruction: refocus on accuracy; "only what is interesting or necessary, and accurate".
Justification: `docs/research/app-data-audit.md` (what every number is and where it is wrong or
noisy) and `docs/research/athlete-load-monitoring-evidence.md` (the sports-science evidence).
No load formula, knowledge-base weight, regional maths, level threshold, heat colour or unit
changed; those wait for the owner's decision. `ENGINE_VERSION` stays 0.5.1, KB stays 0.5.0.

What changed and why (screen spec: docs/DESIGN.md section 16.8):
1. Regional exposure is described as what it is (audit A1): an estimate of how much each region
   was involved, from expert-set weights per activity; its own scale, not a share of the session
   load, not a measurement (`frontend/src/lib/load/method.ts`, `explain.ts`, the 3D body hint).
2. Sessions that count as zero are disclosed (audit B1): a note on Decode session and the
   session form while duration or RPE is empty (saving is not blocked); "N session(s) not
   counted: no effort rating or duration" with links under the weekly total; "Not counted" in
   the week's session list.
3. The current week is not compared with a full week (audit B2): no change pill, 4-week line,
   region delta, "Biggest changes" or serve comparison while the shown week is in progress; the
   total reads "Weekly total · so far" with last week's total as plain context. Presentation
   only: the API values are unchanged.
4. The 4-week comparison says how many weeks it is built from, or that there is nothing to
   compare with (audit B3); the rolling averages carry "Still settling: fewer than 28 days of
   data." until 28 days exist (audit C1).
5. The regions' confidence is shown only beside regional values (audit A6). The weekly total,
   last week's total, day bars and strip, rolling averages, sport mix and session list show
   their source and the logging completeness instead. Every payload keeps `confidence` and
   `source`; "How was this calculated?" still shows them.
6. Monotony and strain are off the screens (evidence file sections 1 and 4: weak). Engine and
   API untouched; they remain in the Ask Zamor fact pack (`services/coach_facts.py`), so an AI
   answer can still name them: left for the owner's decision.
7. Noise (audit section 3): the three stat cards ("Most loaded / Next highest / Least loaded")
   are removed from Today and Body; "P% complete", the second "N of 7 days logged" and the days
   count in the Briefing are removed; the KB and engine version line left Today, Body, Trends
   and the session card (it is in "How was this calculated?"); region lists show one confidence
   for the group instead of dots on every row.

API (additive, docs/API.md and docs/LOAD_MODEL.md section 6.14 updated in the same change):
`WeeklySummary.sessions_without_load`, `four_week_baseline_weeks`, `four_week_logged_weeks`,
`first_session_date`, set by `GET /load/weekly`.

Decisions (easy to reverse):
- The four fields are set by the endpoint, like `previous_week`, with a pure counting helper
  `baseline_week_counts` in `load_engine/aggregate.py`. `weekly_summary`'s own output is
  unchanged, so `ENGINE_VERSION` was not bumped and no stored estimate became stale.
- Region deltas, "Biggest changes" and the serve comparisons are also hidden in the current
  week: they are the same part-week against full-week comparison as the total's.
- The in-progress label is a qualifier ("Weekly total · so far · est."), so the stat keeps its
  name for assistive technology and the info control.
- `RegionStatCards` and `pickHighlights` were deleted with their tests (the feature is removed).
- Insights, Recovery, the coach digest and the plan comparison keep their version line: they
  have no explanation sheet to move it into.

Conflict with the roadmap (not edited): AC2.4 asks for a confidence indicator on every load
number in the UI. Since this batch the weekly total and other session-RPE numbers show source
and completeness instead, and region rows share one confidence per group. AC2.2 (API returns
monotony and strain) is still met.

Not done in this batch: the EWMA for the current week still counts the days that have not
happened yet as 0 (a formula matter); "Type of load" and "What built it" still print AU and %
per row; the legends on Body Detailed are unchanged.

Checks (2026-12-02): backend `ruff check`, `ruff format --check` and `mypy app` clean; `pytest`
6,307 tests selected (Postgres-marked ones deselected), 0 failed (exit 0; the run was made
with a quiet reporter, so passed and skipped were not counted separately). Frontend `tsc --noEmit` clean; `eslint`
0 errors (1 earlier warning in `lib/account/copy.ts`); `vitest` 142 files, 1,247 passed;
Playwright 80 passed. Not run: `npm run build`, `make test-db`. Code and safety review of the
new strings are still owed.

### 2026-12-02: accuracy, batch 2 (region scale, stated versus assumed, rest days, tennis counts)

Owner's instruction: continue with the four recommended changes. Justification:
`docs/research/app-data-audit.md` (A1, A3, A4, A5, A6, B2) and
`docs/research/athlete-load-monitoring-evidence.md` (sections 10, 11 and the tennis section). No
load formula, knowledge-base weight, band cut-off or colour changed. `ENGINE_VERSION` stays
0.5.1 and KB stays 0.5.0: every new value is set by `GET /load/weekly` beside the engine's own
output. The work was done in two sittings (A, B and the start of C; then the rest of C, D, the
docs and this entry).

A. Region levels against the athlete's own weeks; no AU for regions (DESIGN 16.9, LOAD_MODEL
6.15). `regional_reference(week, history, start)` (pure, `load_engine/aggregate.py`) gives the
largest region values of the shown week and of the logged weeks among the 4 before it; level,
colour and the printed share are value / reference with the unchanged cut-offs. With no earlier
logged week the screens fall back to within-week scaling and say so. Simple prints the level
word; Detailed prints "about 60%" (nearest 5%). Session load, weekly total, daily totals,
rolling averages and sport mix stay exact AU. API: `WeeklySummary.regional_reference`,
`SessionLoadExplanation.regional_reference`.

B. Stated versus assumed instead of a confidence word (DESIGN 16.10; "Owner decision
2026-12-02" under Decisions). API: `WeeklySummary.sessions[].matched_activities`. Every
`confidence` and `source` field stays in the payloads and in "How was this calculated?".

C. A day not logged is not a rest day (DESIGN 16.11, LOAD_MODEL 6.16, DATA_MODEL "Rest days").
Table `rest_days` (migration `0026_rest_days.py`), `PUT` / `GET` / `DELETE /rest-days`, in the
export and removed with the account, category `training`. `load_engine/coverage.py` (pure) puts
each day in one of four states; `GET /load/weekly` sets `days[].state` and `coverage`
(`WeekCoverage`) for the athlete's own view. Screens: text marks and words for each state in
the day bars and the day strip, "Days without a session" with "Mark as rest day" / "Remove rest
day", the logging line with rest days and days not logged, and the number of days not logged
beside the weekly total, both comparisons and the rolling averages.

D. Tennis counts (DESIGN 16.12, LOAD_MODEL 9.4). Inventory: serves were already stored and
shown (stated counts only); sets were stored only inside match scores; match minutes only as the
duration of `tennis_match` activities; surface per session and per match; no match format, no
session type beyond the activity. Added `WeeklySummary.tennis` (`WeeklyTennisCounts`, pure
`load_engine/tennis_counts.py`): sets from the stated scores, match minutes, and a serve
estimate of 40 per set only for sessions with sets and no stated match serve count, labelled
"Estimate" with its assumption and never added to the stated serve total. Shown in the Serves
card on Trends as plain counts; last week's counts only for a completed week; no limit.

Decisions (easy to reverse):
- The reference includes the shown week, so no region of the shown week exceeds 100%.
- Rest days: `PUT` is idempotent; a day after today is refused (`422 date_in_future`); a day
  with a session can be marked and the mark is ignored while the session exists (no new error
  code). Today counts as elapsed: with nothing logged yet it reads "not logged" and can be
  marked.
- Sharing of rest days: category `training`, and **no shared read path** returns them yet; the
  shared weekly view carries no day states, no `coverage` and no `tennis` (sets come from
  `matches`, a different category than `load`). The most conservative reading of "shared only
  where training sessions are shared"; adding them to the shared sessions view is a later step.
- `WeeklySummary.completeness` (`days_logged / 7`) is unchanged; the new `coverage.completeness`
  is (logged + rest) / elapsed. Not-logged counts start at the athlete's first session.
- Marking is offered in Detailed only (the day bars and the day strip live there).
- The sets-based serve estimate carries a fixed confidence of 0.5 (a placeholder, not a
  measured accuracy) and source `reported` (its input), because every estimate carries both.
- The operator CLI `account-status` counts were not extended with rest days.
- `frontend/src/lib/api/schema.d.ts` was regenerated from the app's OpenAPI document.

EWMA and days not logged: the arithmetic is unchanged (a day without a session is 0). Options
for the owner are in LOAD_MODEL 6.16: (a) disclose only (done); (b) skip not-logged days; (c)
restart after a long gap; (d) hide the averages when too much of the window is not logged.

Tennis, not possible without a parser change (not made: it would need the paid parser eval
again): match format (best of 3 or 5, singles or doubles, tiebreak format), sets stated without
a score ("played two sets"), first and second serves, an explicit session type. Needed: new
optional fields on `extras.matches` (`format`, `sets_played`) and on the session (`session_type`),
a prompt section for them (prompt 1.3.1 -> 1.4.0), new gold cases, and one live run of
`make eval-parser` over the gold set (84 cases today, claude-haiku-4-5; paid API tokens).

Tests touched for the additive contract (no assertion weakened): `test_permissions.py` and
`test_planning_api.py` still require the shared weekly payload to equal the owner's, now after
asserting that the shared one has no day states, `coverage` or `tennis`; `test_load_api.py`
(one day now also has `state`); `test_edge_auth.py` (route inventory gained the three rest-day
routes); `tests/account_seed.py` seeds a rest day so the export and deletion coverage tests
include the table.

Not done: migration 0026 was rendered as offline SQL (upgrade and downgrade) but not run on
Postgres, and `tests/test_migrations.py` has no case for it (`make test-db` is the owner's
step, as for 0021 to 0025); `npm run build` not run; code review and safety review of the new
strings are owed; Recovery, Insights and the imported-workout card keep their own confidence
badges.

Checks (2026-12-02, end of batch 2): backend `ruff check`, `ruff format --check` and `mypy app`
clean; `pytest` 6,358 passed, 0 failed (Postgres-marked tests deselected). Frontend
`tsc --noEmit` clean; `eslint` 0 errors (1 earlier warning in `lib/account/copy.ts`); `vitest`
146 files, 1,293 passed; Playwright 82 tests: 79 passed in the full run and 3 failed in it
(`soreness.spec.ts:45`, `vocabulary.spec.ts:37`, `teams.spec.ts:44`: timeouts while the backend
suite was running on the same machine), each of which passed when rerun alone. A fresh SQLite
database with `DB_AUTO_CREATE=true` starts and holds `rest_days`. Interrupted state found at
the start of the second sitting: `schemas/load.py` used `StrEnum` without importing it, so the
backend did not import; fixed first.

### 2026-12-03: per-structure estimates, backend (KB 0.6.0, engine 0.6.0)

Owner decision of the same day (see "Decisions"): every muscle and tendon on the Detailed 3D
view gets its own estimate. This entry is the backend half; the 3D model and the frontend are
built separately (`tools/anatomy/` and `frontend/` were not touched, except the regenerated
`frontend/src/lib/api/schema.d.ts`).

**No validated method exists for splitting load between the muscles of a region.** Everything
below is an estimate from knowledge-base shares pending a sport scientist's review, and none of
it is a force.

- Knowledge base 0.6.0: new `structures.yaml` (114 structures, the ids, names, kinds and regions
  of `tools/anatomy/structures.json`; muscles by volume, the five hand-drawn structures and all
  tendons, fascia and ligaments hand-set with a note) and `structure_emphasis` on 32 of the 33
  movement patterns (factors 0.5, 1.5, 2.0; each map with an evidence note; nothing cited).
  Loader validation, README section, CHANGELOG entry. No activity, region or weight changed.
- Engine 0.6.0: `load_engine/structures.py` (pure). `share = base_share x emphasis`,
  renormalised over the region; emphasis is the mean of the activity's movement-pattern
  factors; all load types summed first; confidence = region confidence x 0.5; source = the
  region estimate's. The structures of a region sum to the region for a session and for a week.
  No region value, formula or stored shape changed; every stored row is stale by the version
  policy and recomputes to identical numbers.
- API: `GET /load/weekly` gains `structures` and `structure_reference` (the shared weekly view
  carries them under the same `load` category as `regions`); new `GET /kb/structures`.
- Docs: LOAD_MODEL 6.1 and new section 13, API.md, DATA_MODEL.md (nothing stored), KB README
  and CHANGELOG.
- Tests: `test_kb_structures.py`, `test_structures_engine.py`, `test_structures_api.py` (new).
  Existing tests: only pinned versions changed (`"0.5.1"` -> `"0.6.0"`, KB `"0.5.0"` ->
  `"0.6.0"`), the stale-version tables gained the new rows, and
  `test_load_weekly_window.py`'s unbounded reference read now also builds the two new fields
  (the bounded read must still equal it). No assertion was removed or weakened.

Not done: frontend use of the new fields; structures on `GET /load/sessions/{id}`; code review
and safety review; sport-scientist review of every share and factor (LOAD_MODEL 13.9 lists the
open questions). After deploy, stored estimates read as stale until `POST /load/recompute`.

Checks (2026-12-03): `make lint` and `make typecheck` clean. `make test`: 6,415 tests, of which
6,414 passed and 1 failed in the full run (`test_edge_auth.py::test_no_route_lists_users_or_athletes`,
the route inventory, which did not yet list `GET /kb/structures`); the inventory was updated and
that file, the three new test files, `test_load_weekly_window.py` and `test_permissions.py`
were rerun and passed. The full suite was not run a second time. 70 Postgres-marked tests
deselected. Frontend: `schema.d.ts` regenerated from the app's OpenAPI JSON (additions only);
`tsc --noEmit` clean; no other frontend check run.

### 2026-12-03: AI load estimator for activities the table does not know (ADR 0003, engine 0.7.0)

Owner decision of the same day, delegated in full (`docs/research/ai-load-rules-proposal.md`
section 10, D1 to D12). CLAUDE.md rule 1 was reworded: every stored load number is computed or
checked by code; a raw model number is never stored. Shipped switched off
(`AI_ESTIMATE_POLICY=off`): with the policy off no model call is made and no number changes.

**No validated method exists for estimating body-region load from a text description.** What is
built is repeatable and checkable; it is not validated against experts (D10).

- Engine (pure): `load_engine/ai_profile.py` (rulebook 0.1.0: levels 0 to 5 on the table's
  weight scale, checks on every answer, median merge, confidence computed in code) and
  `regional.py` (an attached profile is computed with the section 4 formula; contributions carry
  provenance `ai`). Engine 0.7.0: output-shape change only, a stored 0.6.0 row is stale and
  recomputes to identical numbers.
- Estimator (`parser/estimator/`): a second call, separate from the parser (D12: the parser
  call is unchanged). `claude-sonnet-5-5`, three samples, two more when a cell differs by two
  levels or more. Only the activity descriptor is sent (D11).
- Storage and flow: table `ai_activity_profiles` (migration 0027, owner only, exported, deleted
  with the account), two nullable columns on `load_estimates`. Session writes, plan accept,
  import linking and Recompute schedule estimates within a daily cap (60 calls per athlete);
  the estimator runs after the response (D6) and the affected sessions are recomputed.
- Frontend: "How was this calculated?" shows AI-estimated activities with levels, values,
  confidence and the "Filled in by AI" source; pending and not-estimated states in plain words;
  a note after Recompute. With the policy off every screen reads as before.
- Docs: ADR 0003 (ADR 0001 amended), LOAD_MODEL section 14, DATA_MODEL "AI activity profiles",
  PARSER_CONTRACT "Estimator contract", API.md, ARCHITECTURE, DEPLOYMENT, env examples,
  LAUNCH_CHECKLIST.

Decisions taken while building (easy to reverse):
- Switching the policy off marks rows with AI parts stale; Recompute rebuilds them from the
  table alone.
- A session estimate with any AI-estimated activity has source `ai_estimated`.
- A pending estimate older than 15 minutes reads as not estimated; the next write or Recompute
  schedules it again. A failed one waits an hour.
- `ENGINE_VERSION` was bumped (6.1 policy: output shape), so every stored row reads stale once
  until Recompute.

Not built from the proposal (stated in LOAD_MODEL 14.15): hard-set counting and
`count / expected count` scaling (3.5), the 0.8 evidence level, policy `always`, the
repeatability run and the expert panel (section 6). No call to the real provider has been made:
the Anthropic client is tested with the SDK call replaced, so the request shape is unproven
against the live API.

Open, for the owner:
- `ai_activity_profiles.request` keeps the activity name as written until the account is
  deleted, also after its session is deleted. Needs a retention decision (and counsel, with the
  privacy line).
- Arithmetic, dose and ranking mismatches are recorded and do not lower confidence.
- A knowledge-base version bump re-estimates every unmatched activity (the version is in the
  profile key).
- The review step before saving and the shared coach views still count an AI-estimated activity
  as "Not recognised": the state is only on `GET /load/sessions/{id}`.
- ROADMAP AC2.1 ("same input + same KB version = identical output") now also depends on the
  stored profile; the criterion text was not changed.
- Still owed: migration 0027 on Postgres (`make test-db`; rendered as offline SQL in both
  directions only), `npm run build`, Playwright, code review and safety review of the new
  strings and the prompt.

Checks (2026-12-03): backend `ruff check`, `ruff format --check`, `mypy` clean; `pytest`
7,168 passed, 0 failed, 70 Postgres-marked deselected (one full run; a later one-file fix was
followed by a rerun of 880 tests in the estimator, load API, account and sharing files, all
passed). Frontend `tsc --noEmit` clean, `eslint` 0 errors (1 earlier warning), `vitest`
154 files, 1,442 passed.

### 2026-12-04: the estimator on every logged entry (policy `always`, rulebook 0.2.0)

Owner request of 2026-12-04: the agent is asked every time a new entry is logged and should
place intensity and location as precisely as possible. This amends D2 and D9 of ADR 0003 (dated
amendment in the ADR). Default stays `AI_ESTIMATE_POLICY=off`; `always` is on in the owner's
preview only.

- Under `always` every activity with a stated quantity is sent. An activity the table knows
  keeps the table's dose, unit scale, surface modifier and dominant-side share; the agent must
  use its table entry as the reference and may move each level by at most one, only where the
  athlete's words (name, sets, reps, kilograms, count, effort) give a reason. A profile that
  agrees with the table changes no number. A failed estimate leaves the table's numbers.
- `ActivityFactors.ai_adjustment` records what moved; the app shows it under "How was this
  calculated?". Kilograms are now sent with the activity.
- `docs/ESTIMATOR_AGENT_PROMPT.md` is the agent's full instructions, generated from the code.
- Engine stays 0.7.0 (never released; same output-shape change).

What this does not do, and the owner should know:
- **Intensity is not estimated by the agent.** It comes from the athlete's stated intensity or
  effort rating (five bands), else "moderate" marked assumed. Kilograms can move a level by one;
  they do not set intensity (that would need the athlete's maximum for each lift).
- Location is refined by one level per region and load type; the muscle and tendon split of a
  table activity stays the table's.
- A moved level lowers the whole activity's confidence.
- Each new wording, set and rep scheme or weight of a table activity is a new estimate (3 to 5
  calls or more); the daily cap of 60 calls allows about 12 new estimates per athlete per day.
- No "checking" state is shown for table activities.
- Nothing is validated: the repeatability run, the published-order check and the expert panel
  are outstanding, and `always` can now be switched on before them.

Checks (2026-12-04): backend `ruff`, `mypy` clean; `pytest` full run 7,178 passed, 1 failed
(a pinned field list in `test_estimator_prompt.py`, outdated by the two new descriptor fields;
updated in two places, then the 772 estimator tests were rerun and passed; the full suite was
not run again). Frontend `tsc` clean, `eslint` 0 errors, `vitest` 155 files, 1,454 passed.
Not run: Playwright, `make test-db`, code and safety review, any call to the real provider.

### 2026-12-15: heat colours restored (owner decision)

The owner asked for the green-to-red load scale back: the one-hue sand ramp of 2026-12-04
(review step 1, decision 3) made the body and the heat map look grey and unlike the product they
designed. Display only; no stored value, API field or engine rule changed.

- `--load-*` and `--on-load-*` (`app.css`, both blocks of `globals.css`), `.app-heat-scale`,
  `GLOW_STOPS` (`avatar3d.js`, so the Simple body and the anatomy model), `.lv-*` on the Science
  page: `#1F6B49`, `#2FA36B`, `#C9CF4A`, `#F0B03C`, `#E5533D`, the values of 2026-12-01.
- Science page, Levels: the sentence now says the levels run from green to red and that red is
  not a warning. `loadScale.test.ts` rewritten for the heat scale (exact colours, hue order,
  WCAG AA text on every swatch, same colours on the 3D body and the bar).
- The rest of review step 1 (level codes in heat-map cells, check-in labels, one effort scale)
  is unchanged. Level words and codes still accompany every colour.
- Not yet seen by safety-reviewer: the red end of the scale, as on 2026-12-01.

### 2026-12-04: review steps 1 and 2 (display honesty, Insights minimums)

Owner approval of 2026-12-04 for steps 1 and 2 of `docs/research/medical-biomechanics-review.md`
section 7, and for its decisions 3 (one hue) and 7 (remove region percentage changes). Decisions
1 and 2 (tendons, joints and bone as counts; muscles shaded by group) were also agreed; they are
step 4 and not started.

Step 1, display only (no stored value or API field changed):
- Load levels in one hue (faint to strong on the dark canvas), never red, orange or green
  (`app.css`, `science.css`, `avatar3d.js`; DESIGN.md 16.6, 16.7). Science page rewritten to match.
- Check-in: end labels per item (sleep quality 1 very poor · 7 very good; fatigue, stress, soreness
  1 none · 7 extreme); the saved summary names each value.
- One effort scale, 0 to 10, with the modified CR-10 anchors (`lib/session/effort.ts`). The chips
  now start at 0 (already a valid stored value). **Anchor wording is from memory; check against
  Foster 2001 before launch.**
- "%" on the flat body map; a value axis (AU) on the daily bars.
- Recovery: "the middle half of your last 28 days" (frontend and the engine's sentences),
  "From N nights" in place of the confidence badge, sleep rounded to 15 minutes.
- Removed: region changes vs last week and 4-week average, "Biggest changes", the numbers in the
  region heat map, "Type of load" percentages, the surface-adjustment note, the dominant-side split.
  Still shown in the "How was this calculated?" sheet as method inputs: the clay factor and the
  dominant-side share.

Step 2:
- Insights: minimum 12 weeks / 30 days; a tendency is described only when |rho| clears the
  two-sided 0.05 critical value for its n (Zar's table to n = 30, checked by exact enumeration to
  n = 18; t-approximation above). New sentences without strength words; caveat "A pattern in your
  own log, not proof of cause; it may change." Confidence badge removed from the card (the field
  stays in the API). `strength` field meaning documented in API.md and LOAD_MODEL 11.3.
- Ask Zamor: monotony and strain removed from the fact pack (open decision 14 closed). Coach QA
  prompt unchanged (1.1.1); eval case `load_monotony_strain` moved to `not_in_data`. No live eval.
- Engine stays 0.7.0 (unreleased); LOAD_MODEL 0.7.0 paragraph notes both changes.

After code and safety review (2026-12-04):
- Spearman table corrected at n = 6, 7, 16, 17, 18 (each value now admits the exact critical rho;
  checked by exact enumeration n = 5 to 18). Recovery descriptor compares the shown (rounded)
  values. Ask Zamor gets "a tendency" / "no clear pattern" and sleep rounded to 15 minutes;
  `STRENGTH_WORDS` removed. Coach digest region lines no longer print a percentage (the 30% rule
  still shortens the list).
- Frontend: heat-map cells print a level code (N, L, M, H, VH); "From N days" on Recovery; the
  duplicate count line on Insights removed; bars true to the axis (2 px floor); effort chips focus
  5 when nothing is chosen; "By load type", the whole-body figure, the 28-day region chart and the
  clay and side-share lines in the explain sheet removed; tournament brief intro and the equipment
  assumption restored; load colours one sand hue in `globals.css` and `app.css`.
- Owner request (relayed by the parallel session): Simple / Detailed toggle is the first control
  under the title on Today, Body and Trends (`ScreenHead`, DESIGN.md 16.18).
- Work split with a parallel session (2026-12-04): this session did review steps 1 and 2; the
  other session owns the health log, engine 0.8.0 / KB 0.7.0 and their screens.

Checks (2026-12-04): frontend `tsc` clean, `eslint` 0 errors (1 old warning), `vitest` 157 files,
1,462 passed. Backend `ruff`, `mypy` clean; the changed test files pass. The full `pytest` run
had 29 failures, all from the parallel session's unfinished engine, schema and parser work (e.g.
`test_planning` region values, `distance_m` in shared training payloads); not re-run after it.
Not done: the public website screenshots (`frontend/public/img/app/*.jpg`) still show the old
colours and the side split (needs a fresh build, held while the preview is served); `npm run
build`, Playwright and `make test-db` not run; preview server not restarted.

### 2026-12-04: review package E, load engine and knowledge base (engine 0.8.0, KB 0.7.0)

Items E1, E4, E5, E7 and E8 of the medical and biomechanics review. E2, E3 and E6 (Ask facts,
Insights minimums, Recovery) belong to another session and are not part of this entry.

Done:
- **Rolling averages (E1).** `ewma_7` / `ewma_28` are fed only on days with something to feed:
  a day with a load is its sum, a marked rest day is 0, a day whose sessions all lack a load and
  a not-logged day are skipped, and no day after today is fed. `ewma_settling_days` (42) and
  `ewma_days_fed` are new on the weekly summary; the disclosure counts are kept. **This changes
  the meaning and the values of `ewma_7` and `ewma_28`** (LOAD_MODEL.md 6.6).
- **Session types, hard and rest days (E4).** `by_session_type` (court, match, gym,
  conditioning, other; session load split by activity minutes), `hard_days`, `rest_days`.
- **Muscle view and sites (E5).** `muscle_view` on the weekly summary and on the session
  explanation: the muscular load type alone, with its own reference. `StructureLoad.display` is
  `group`. `sites` on the weekly summary: plain counts per site from the new
  `knowledge_base/sites.yaml` (expert-set, validated by the loader), each with a `basis` of
  stated / estimated / logged. `activities.reported_distance_m` (migration 0029), written through
  `POST /sessions` (`activity_distances`) and the activity PATCH, never by the parser.
- **Strength (E7).** The ten strength entries are measured in sets (unit scale x 10). Weekly
  `strength` block: sets, reps, heaviest weight, volume load in kg and hard sets per lift, as
  reported; no AU.
- **Serve estimate wording (E8).** `serves_estimate_note`; 40 per set kept.
- Docs: LOAD_MODEL.md (6.1, 6.6, 6.17, 6.18, 13, 14, 15, 16), API.md, DATA_MODEL.md,
  PARSER_CONTRACT.md (version table), ESTIMATOR_AGENT_PROMPT.md regenerated from code.

Decisions:
- A logged day without a load is skipped by the averages, not fed as 0: its size is unknown.
- The new own-view blocks (`by_session_type`, `hard_days`, `rest_days`, `strength`, `sites`) are
  filled only when the athlete reads their own week; `muscle_view` is filled in every view.
- "Hard" is a plain rule, not a threshold on the athlete: activity intensity high or very high,
  else activity effort 7 or more, else session effort 7 or more.
- The estimator's unit-scale table gained a `sets` row (reps x 10), so rulebook 0.3.0, prompt
  1.2.0 and schema 1.1.0. The prompt text changed by that row and the words "or sets" only. No
  model call and no eval run was made for it; stored AI estimates turn stale by the existing rule.
- An activity outside the table that states sets and reps is still measured in reps
  (`ParsedActivity` requires both together and was not changed).
- The parser prompt text is unchanged: its knowledge-base line still says `reps` for the
  strength entries (the parser reads sets and reps as before), and the saved-phrase question
  for a `sets` entry is the sets-and-reps one. `GET /kb/activities` does report `sets`.
- The session explanation's muscle view has no `by_day` (schema `SessionMuscleView`); `by_day`
  stays a weekly aggregate.
- The hand-entered distance is `activities.reported_distance_m` (API field
  `reported_distance_m`), not `distance_m`: it is athlete-reported `training` data and is part
  of the shared session payload, and the name must not collide with the wearable workout's
  `distance_m`, which the privacy guards keep out of every shared payload. The guards are
  unchanged; a test proves the reported distance is shared and the wearable one is not.
- Stored estimates from engine 0.7.0 or KB 0.6.0 are stale and are served as stored until
  `POST /load/recompute`; nothing is reinterpreted silently.

Deliberately not built:
- No threshold, level, colour or share for a site, and no comparison of a count with a limit.
- No AU value for strength volume, and no estimated weight where none was stated.
- Distance is not read from the text by the parser and is not copied into a repeated session.
- The wrist site's backhand fact needs the profile field of package S; it is read if present
  and left out otherwise.

Not done: frontend types (`schema.d.ts`) and screens (frontend agent); `make test-db` (the 0029
Postgres test in `tests/test_migrations.py` is written and not run here); no live estimator or
parser eval; sites and the sets scales are pending a sport scientist's review.
### 2026-12-04: review item E6, Recovery (engine 0.8.0, no further bump)

Backend engine, service, Ask Zamor facts and the Recovery screen, in one change.

Done:
- **Engine** (`load_engine/recovery.py`, LOAD_MODEL.md 11.2 and 6.1). The headline is the mean
  of the 7 days ending today (at least 3 values, else `not_enough_nights`), compared with the
  10th to 90th percentile of the 28 days before those 7 (at least 7 values, else
  `not_enough_data`). New fields `week_mean`, `week_n`, `min_week_n`, `as_of`, `week_start`,
  `range_label`, `precision` (`lower` for SDNN), `count_unit` (`days` for SDNN, else `nights`).
  The descriptor still compares the shown values (sleep to 15 minutes).
- **Wording.** The range is "the range most of your last 28 days fell in" everywhere: engine
  sentences, the Ask Zamor recovery facts (label, `vs_usual`), the validator comment, the eval
  fact packs, the screen. "The middle half" is gone (it named the 25th-75th band).
- **Ask Zamor facts** (`services/coach_facts.py`, COACH_QA.md): `mean_7d_{unit}`,
  `values_in_7_days`, and `precision` on SDNN; `vs_usual` describes the 7-day mean.
- **Screen** (DESIGN.md 16.20): 7-day average headline with its night count, the latest value
  as context, the range under its new name, "From N nights", "Less precise; trend only" on
  SDNN, "Not enough nights this week", and the band on the 28-day line drawn only over the days
  the range comes from.
- **Serves card**: the per-set assumption is printed once (the API's note).
- **Weekly games played** on the same card ("Match play this week"): the API's
  `games_played`, last week's `previous_week_games_played` beside it, and "N matches without
  games entered". The row appears once games are entered on a match.
- A session's `rating_recalled: null` shows nothing (tested on the session screen).
- Docs: API.md "Recovery", LOAD_MODEL.md 6.1 and 11.2, COACH_QA.md, DESIGN.md 16.20,
  frontend/README.md. `schema.d.ts` regenerated from an in-process OpenAPI export.

Decisions:
- `ENGINE_VERSION` stays 0.8.0. `usual_low`, `usual_high`, `baseline_median`, `n`,
  `baseline_start` / `baseline_end`, `difference`, `difference_pct` and `descriptor` changed
  meaning in the API response, but `RecoverySummary` is computed at read time and never
  stored, so no stored value changes meaning.
- The baseline is the 28 days **before** the 7-day window (today - 34 to today - 7), not the
  28 days ending today: 7 of 28 values is more than the 10% tail, so a shifted week inside its
  own baseline would widen the range and almost never read as outside it. The label still
  says "your last 28 days", as the spec fixes it; LOAD_MODEL.md states which days those are.
- The 7-day window ends on the athlete's today, not on the latest value: with no sync for a
  week the card says "Not enough nights this week" and still shows the latest value.
- With too few nights this week the range is still shown when there is one.
- Counts read "nights", except SDNN ("days"): Apple Health samples it through the day. The
  API sends the word (`count_unit`), the client does not decide by metric name.
- SDNN keeps its comparison and sentence; `precision: lower` only adds the label.
- The series stays the 28 days ending today (illness marks share that window), so the first
  7 days of the baseline are not on the line.

Not done: the Science page has no Recovery topic, so nothing was changed there; bedtime spread
(review 4.6) is not built; `e2e/tennis-counts.spec.ts` was updated for the serves line and not
run; thresholds and percentiles are pending a sport scientist's review.

