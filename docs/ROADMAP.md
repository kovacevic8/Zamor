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
