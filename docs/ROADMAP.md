# Roadmap

Build one phase at a time with `/build-phase <n>`. A phase is complete only when **every**
acceptance criterion is met, `make check` passes, and `code-reviewer` (plus `safety-reviewer`
where relevant) returns APPROVE. Out-of-scope items for a phase must not be built early.

Phase 0 (this starter) is already done: repo structure, agents, schemas, knowledge base seed,
deterministic load engine core, safety language checker, parser gold set, `make check` green.

---

## Phase 1 — Conversational logger

**Goal:** an athlete can sign up, type or dictate "what did you do today?", review the parsed
session with its assumptions, correct anything, and save it. History is listed.

Scope:
1. **Persistence** (backend-engineer): SQLAlchemy 2 + Alembic. Tables per `docs/DATA_MODEL.md`
   for `users`, `athletes`, `sessions`, `activities`, `parse_runs`, `corrections`. Reversible migrations.
2. **Auth** (backend-engineer): email + password (argon2id hashing), JWT access token in an
   httpOnly, Secure, SameSite=Lax cookie; logout; rate-limited login. Date of birth required at
   signup: under-13 signups are blocked with a friendly message; 13–17 are stored with
   `is_minor = true` (guardian features come in Phase 5; until then minors' data is never shared).
3. **Parser** (parser-engineer): `AnthropicClient` implementing `LLMClient`; `parse_session(text,
   athlete_context, client) -> ParsedSession | ParseFailure` per `docs/PARSER_CONTRACT.md`,
   including one retry with validation errors, clarification policy, KB-constrained ids, and
   prompt-injection handling. `make eval-parser` live runner reporting field-level accuracy.
4. **API** (backend-engineer): `POST /api/v1/sessions/parse` (returns draft, does not save),
   `POST /api/v1/sessions` (save confirmed draft, stores original text + parse_run id),
   `GET /api/v1/sessions` (paginated, own sessions only), `GET /api/v1/sessions/{id}`,
   `PATCH /api/v1/sessions/{id}/activities/{index}` (correction; stores a `corrections` row with
   before/after), `DELETE /api/v1/sessions/{id}`.
5. **Frontend** (frontend-engineer): scaffold per `frontend/README.md`; screens: Sign up / Log in,
   Today ("What did you do today?" with browser speech-to-text where supported), Session Review
   (parsed activities, assumptions, confidence, one clarification question as tappable options,
   inline edit of every field), History list.

Acceptance criteria:
- [ ] AC1.1 A new user can sign up, log in, log out. Passwords are never stored or logged in plain text (test).
- [ ] AC1.2 Signup with a date of birth under 13 is rejected; 13–17 sets `is_minor` (tests).
- [ ] AC1.3 Every session/activity endpoint returns 401 without auth and 404 for another athlete's resource (tests for each endpoint).
- [ ] AC1.4 `parse` returns a valid `ParsedSession` for all 12 gold inputs using `FakeLLMClient` fixtures, and a `ParseFailure` (with raw text preserved) when the fake returns invalid output twice (tests).
- [ ] AC1.5 Retry path: invalid first output + valid second output -> success, and the second prompt contains the validation errors (test).
- [ ] AC1.6 Any `canonical_id` not in the KB is replaced with null, confidence lowered, and an assumption added (test).
- [ ] AC1.7 The athlete's text is wrapped in delimiters in the prompt; the `prompt_injection` gold case yields no risk/medical text in `notes` (test with the safety checker).
- [ ] AC1.8 Live eval (manual, run once by the user with an API key): canonical_id accuracy >= 85% and numeric-field accuracy >= 90% on the gold set; results recorded in `docs/PROGRESS.md`. Gold set expanded to >= 30 cases.
- [ ] AC1.9 Corrections persist with before/after values and are returned on the session detail (test).
- [ ] AC1.10 Frontend: log -> review -> correct -> save -> see in history works end to end on a 375px viewport (Playwright test) and `npm run build` passes.
- [ ] AC1.11 Load numbers are not shown yet in Phase 1 UI (they arrive in Phase 2).

Out of scope: load dashboards, body map, coaches, wearables, video.

---

## Phase 2 — Load intelligence

**Goal:** every saved session produces explainable load estimates, and the athlete sees a weekly
view with a body map and "why is this high?".

Scope: persist `load_estimates` (session-RPE load + regional exposures with contributions,
`kb_version`, confidence); daily/weekly aggregation service; EWMA 7/28 and monotony/strain in the
API; Week screen (calendar, total load, sport mix, change vs previous week); Body screen
(interactive body map, per-region breakdown by activity with percentages); explainability panel;
data-completeness indicator; recompute endpoint when KB version changes.

Acceptance criteria:
- [ ] AC2.1 Saving or correcting a session (re)computes its load estimates deterministically; same input + same KB version = identical output (test).
- [ ] AC2.2 `GET /api/v1/load/weekly?start=YYYY-MM-DD` returns daily totals, weekly total, monotony, strain, per-region totals, and per-region top contributors with percentages that sum to 100% ± 0.1 (tests).
- [ ] AC2.3 Weeks with missing days report `days_logged` and a completeness value; monotony is null when undefined (tests).
- [ ] AC2.4 Every load number in the UI shows "Estimated", its unit (AU), and a confidence indicator; tapping opens "How was this calculated?" with activities, rule/KB version, assumptions (Playwright).
- [ ] AC2.5 Body map conveys values with labels/numbers, not color alone (accessibility test / review).
- [ ] AC2.6 Unmapped activities are listed in the UI with a "help us understand this drill" action rather than silently ignored.
- [ ] AC2.7 `safety-reviewer` APPROVE on all Phase 2 copy.

---

## Phase 3 — Athlete memory and self-report

Scope: personal vocabulary (athlete confirms phrase -> activity; exact matches skip the LLM);
"same as usual"/templates; retrieval of the previous matching workout ("same squats as last week
but 5 kg heavier"); daily wellness check-in (sleep quality, fatigue, stress, soreness; 1–7 scale);
soreness/pain body-map log with persistent-pain guidance copy; rolling personal baselines and
"this week vs your 4-week average" comparisons; weekly narrative report (LLM-written from
structured facts, passes the safety checker, cites sessions).

Acceptance criteria (summary — expand in the phase plan):
- [ ] AC3.1 Confirmed vocabulary resolves without an LLM call (test counts fake-client calls).
- [ ] AC3.2 "same as last week + 5 kg" produces the correct updated activity from history (test).
- [ ] AC3.3 Wellness and soreness data are private by default and excluded from any future sharing unless explicitly granted (test).
- [ ] AC3.4 Pain entries rated >= 7/10, or logged on 3+ consecutive days for the same region, show the "consider a qualified professional" message; no diagnostic text (tests + safety review).
- [ ] AC3.5 Weekly narrative: every claim references session ids; output failing the safety checker is replaced by `SAFE_FALLBACK` (tests).

## Phase 4 — Tennis depth
Surface as a load modifier (documented in LOAD_MODEL.md before implementation), match logging
(score, opponent level, result, self-rating), tournament mode (multi-match days, pre-tournament
brief), equipment tracking (racket, strings and restring dates, shoes), serve-count trends,
dominant/non-dominant asymmetry, weather/heat context. Requires knowledge-curator review of all
tennis entries and a sport-scientist review recorded in PROGRESS.md.

## Phase 5 — Coach, guardian and planning
Roles (athlete, coach, S&C, physio, guardian), explicit per-data-category grants, guardian
controls for minors (no coach access to a minor without guardian grant; no private coach–minor
messaging), group session logging with individual adjustments, planned vs actual, coach exception
digest. `safety-reviewer` must approve every permission path; a test matrix covers every
role x data category.

## Phase 6 — Integrations and digital twin
Apple Health / Google Health Connect import, wearable-vs-text session reconciliation (no double
counting), recovery metrics, AI coach Q&A over structured history with citations, first response
analyses (associations only, with sample sizes), data export (JSON/CSV/PDF) and account deletion.

---

# Phases 7–14 — the health world (added 2026-10-24, extended from the VITAL AI brief)

These phases build toward `docs/VISION.md` (including the VITAL AI additions merged there). Same rules: one phase at a time, every acceptance
criterion met, `make check` green, `code-reviewer` and `safety-reviewer` APPROVE. Every new
knowledge-base value and every normative range is an expert estimate until a named sport
scientist or physio signs it off in `docs/PROGRESS.md`.

## Phase 7 — Multi-sport
**Goal:** an athlete of any major sport can sign up, log in their own vocabulary, and get the same
load intelligence tennis athletes get today.
Scope:
1. **Knowledge base** (knowledge-curator): activity files for running, soccer, basketball,
   baseball/softball, swimming, golf and volleyball (minimum 6 entries each, aliases, movement
   patterns, region weights, `evidence`), plus new movement patterns where needed (e.g. kicking,
   throwing, swimming strokes). KB minor bump, CHANGELOG, README status note.
2. **Sport model** (backend-engineer): `Sport` enum extended (softball, volleyball, track_field,
   cycling, other); athlete has `primary_sport` plus `secondary_sports` (list); sport-specific
   screens (tennis matches, tournaments, equipment) are shown by sport capability flags returned by
   the API, not by hard-coded checks; `docs/DATA_MODEL.md` and `docs/API.md` updated.
3. **Parser** (parser-engineer): sport-aware vocabulary hints from the athlete's sports, sport words
   recognised in text for all sports, gold cases per new sport (at least 3 each), eval runner
   reports per-sport accuracy.
4. **Frontend** (frontend-engineer): sport picker at sign-up and in settings (primary + secondary),
   tennis-only navigation and copy shown only when tennis is among the athlete's sports, sport
   examples in the Today prompt match the athlete's sports, landing page copy says every sport.
Acceptance:
- AC7.1 Each new sport file loads and cross-validates; `tests/test_knowledge_base.py` green; no alias
  collisions.
- AC7.2 A non-tennis athlete sees no tennis-specific navigation, prompts or examples; a tennis
  athlete sees everything they see today (Playwright for both).
- AC7.3 Live parser eval on the new gold cases: canonical_id >= 85%, numeric >= 90% per sport
  (recorded in PROGRESS; blocked only by the owner's API key).
- AC7.4 Existing tennis athletes migrate with `primary_sport=tennis`, `secondary_sports=[]`, and
  every existing test stays green.
Out of scope: sport-specific depth for new sports (Phase 10), social features, mobile.

## Phase 8 — Mobile apps and scan spike
**Goal:** Zamor on the App Store and Play Store as a React Native app with the full current
feature set, native health sync, and a working on-device movement-scan prototype.
Scope:
1. **Monorepo and shared package** (frontend-engineer): `mobile/` (React Native + TypeScript,
   Expo with dev client for native modules); `packages/shared/` holding the typed API client,
   validation, labels, sport copy and safety copy, consumed by both `frontend/` and `mobile/`.
2. **Screens** (frontend-engineer): every athlete-facing screen in `frontend/src/app/(app)` and
   `(auth)` rebuilt in React Native, mobile-first, capability-gated exactly as the web app; legal
   pages; same copy and safety language.
3. **Native modules** (frontend-engineer + backend-engineer for the API side): HealthKit and
   Health Connect direct sync (workouts, resting HR, HRV, sleep; the same 30/180-day rules and
   reconciliation as the file import, which stays for the web); secure token storage; push
   notifications (Sunday narrative, check-in reminder; opt-in); offline logging queue with sync and
   conflict rules; speech-to-text for the Today prompt.
4. **Scan spike** (new `mobile/scan-spike/`, parser-engineer or a dedicated agent): phone
   placement guidance, guided bodyweight squat, knee flexion and shoulder elevation with MediaPipe
   Pose on device, angle series computed locally, video never stored; a short written report of
   repeatability across 3 trials on 2 phones and what the camera could and could not measure.
   No production UI; no normative ranges; no user-facing claims.
5. **Store release**: privacy labels and data-safety forms matching `legal/privacy.md`, age rating
   (13+), TestFlight and internal testing track, then public listings.
Acceptance:
- AC8.1 Every web feature an athlete can use is usable in the app (checklist in PROGRESS, e2e on
  Detox or Maestro for sign-up, log, review, week, body, settings, sharing, export, delete).
- AC8.2 HealthKit and Health Connect imports produce the same `imports` records and reconciliation
  as the file path (backend tests against recorded payloads; manual check on one real device each).
- AC8.3 A session logged offline is saved when the device reconnects, exactly once.
- AC8.4 Scan spike report recorded in PROGRESS with measured angle repeatability; go/no-go for
  Phase 9 decided by the owner from it.
- AC8.5 Store builds pass review; privacy labels reviewed against `legal/privacy.md`; code-reviewer
  and safety-reviewer APPROVE.
Out of scope: nutrition, social, the 3D body, Athlete/Rehab scan modes, watch apps.

## Phase 9 — Movement scan
Guided recordings of standardised movements with on-device pose estimation (MediaPipe Pose, Apple
Vision assessed); the six-step flow (select test, position camera, check visibility, demo + 3
trials, estimate + QA, save + compare) with poor-quality trials rejected; Quick Scan and Full Body
Scan first, Athlete Scan and Rehabilitation Scan (clinician-configured restrictions) after; joint
angles computed on device, video discarded unless the user keeps it, explicit consent for any cloud
processing; the movement-test record contract (protocol/version, joint/side, device, model version,
valid trials, quality, uncertainty, comparability); normative-range database (sourced, versioned
like the KB) plus personal baselines; mobility timeline comparing only compatible protocols and
flagging only changes beyond measurement uncertainty; "worth working on" output in safety language;
physio-reviewed mobility and strength routines offered as options, never as treatment; re-test
scheduling. Validation plan executed and recorded before any reliability claim: per-test protocol,
benchmark against goniometer/IMU/motion capture (MAE, bias, repeatability), tests across phones,
clothing, body types, lighting and accessibility needs. Later in the phase: jump height, single-leg
balance, agility timers, and the gym coach (exercise recognition, rep counting, tempo, rest timer,
video review with skeleton overlay; resistance always entered, never inferred from pose).

## Phase 10 — Sport depth, next sports
Tennis-level depth for the next sports in order of real usage: competition logging, sport-specific
modifiers (pitch counts, pool vs open water, position and minutes, course and range), equipment,
technique capture through the Phase 9 pipeline. One sport per sub-phase with a sport-scientist
review each.

## Phase 11 — Fuel
Photo-to-nutrition flow (meal photo, identify foods, confirm portions, nutrient lookup against USDA
FoodData Central and verified labels, review, save) plus voice, barcode, manual ingredients and
restaurant meals through the parser; each amount recorded as measured or guessed with its
uncertainty; recipes, meal ideas, grocery lists, pantry, budgets, meal prep; allergies and dietary
restrictions; optional dietitian collaboration; fuelling information around logged sessions
(general, non-individualised, reviewed by a sports dietitian); heat and hydration for outdoor sport;
supplement and medication log, informational only (WADA list links, no dosing or interaction
statements). Safety: users may hide calorie totals; no body-shape scoring; no calorie targets for
minors; eating-disorder safeguards; safety checker extended; counsel and a sports dietitian review
before release.

## Phase 12 — Recovery and mind
Sleep from wearables with consistency and load context; breathing and down-regulation tools tied
to matches; meditation and mental-skills sessions (licensed or original audio); mood and motivation
tracking (sustained low-mood patterns surfaced to the athlete with crisis resources; whether a
guardian is informed for a minor is an open safeguarding decision for the owner and counsel, recorded
before the phase starts, never automatic); menstrual cycle tracking with load and recovery context;
injury and rehab log where the athlete or physio records a return-to-play plan and the app shows
logged load against it, never adjusting or recommending load. Safety checker
extended to mental-health content; crisis resources; clinical review.

## Phase 13 — Health record, medical vault and Passport
Health history with provenance: medical documents, lab values, appointments, medications,
vaccinations, symptoms, illness and habits, each record carrying date and source, clinician
restrictions, verified vs AI-extracted, permissions, retention and sharing scope; injury map with
treatment history and symptom journal; clinician-entered rehab plans, restrictions and milestones
(the app never diagnoses, never assigns an injury probability, stops painful or contraindicated
assessments); the Passport: a time-limited, content-limited report for a new physician, physio or
coach. Record storage tier only; anything that would be medical decision support needs specialist
input and regulatory review first. Counsel review of health-record handling before release.

## Phase 14 — People and the world
Teams and clubs (rosters, schedules, team load dashboards, attendance); parent view; friends and
followers, optional activity feed with private/public controls, kudos, clubs, group training,
training-partner and event discovery, inclusive route-based World Challenges and community goals,
coach-published session templates with athletes' private notes; every social feature opt-in,
private by default, no live location, guardian controls, nothing about a minor visible to strangers,
no medical or injury detail in any shared activity; find a coach/physio/partner with vetting; the
avatar body connected to measurements and history (a visualisation, not a diagnostic twin, neutral
colours); the Recovery Garden rewarding rest and healthy habits; the Mirror (live pose overlay on
phone, tablet or mirror with rep count and voice instructions; 3D viewer). Counsel and safeguarding
review of every social path before release.

## Continuous
Watch apps; more wearables (Oura, Polar, Coros, Fitbit, Strava import); Spanish and French;
accessibility audit; open API; advisory board; validation studies published.
