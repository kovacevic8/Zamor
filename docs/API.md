# HTTP API (Phases 1-7b)

The contract between `backend/app/api` (backend-engineer) and `frontend/` (frontend-engineer).
Request/response models live in `backend/app/schemas/auth.py`, `backend/app/schemas/session.py`,
(load, Phase 2) `backend/app/schemas/load.py` and (Phase 3) `backend/app/schemas/vocabulary.py`,
`wellness.py`, `soreness.py`, `reports.py`, (Phase 4) `backend/app/schemas/tennis.py` and
(Phase 5) `backend/app/schemas/sharing.py` and (Phase 7b) `backend/app/schemas/teams.py`,
`backend/app/schemas/records.py`;
FastAPI publishes them at `/openapi.json`,
which the frontend uses to generate its types.
If this document and the code disagree, fix the code or update this document in the same change.

- Base path: `/api/v1` (except `GET /health`, also served as `GET /api/v1/health`, the path the
  production proxy exposes). JSON in, JSON out, UTF-8.
- Dates are ISO `YYYY-MM-DD`; timestamps are ISO 8601 in UTC (`2026-09-28T10:05:00Z`).
- Ids are UUIDs (strings in JSON).
- Enum values are the lowercase strings from `backend/app/schemas/common.py`.
- Session endpoints return no load numbers (AC1.11); every load number lives under `/load`
  (Phase 2, below) and is a relative **estimate** in arbitrary units (AU) with a confidence,
  `kb_version` and `engine_version`. `activities[].load_kg` is the weight the athlete reported
  lifting, not an estimate.

## Authentication

Cookie-based JWT. The browser never sees or stores the token.

| Property | Value |
|---|---|
| Cookie name | `athleteos_access` (`Settings.cookie_name`) |
| Attributes | `HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=<JWT_EXPIRE_MINUTES * 60>`. `Secure` is dropped only when `COOKIE_SECURE=false` (plain-http local dev). |
| Token | JWT, `HS256`, signed with `JWT_SECRET` |
| Claims | `sub` = user id (UUID string), `tv` = `users.token_version` at issue time, `exp` = issue time + `JWT_EXPIRE_MINUTES` (default 7 days), `iat` |

Every protected request:
1. reads the cookie; missing, malformed, bad signature or expired -> `401 not_authenticated`;
2. loads the user; unknown or `is_active = false` -> `401 not_authenticated`;
3. compares `tv` with the stored `users.token_version`; mismatch -> `401 not_authenticated`.

`token_version` is incremented by `POST /auth/change-password` and `POST /auth/logout-all`,
which invalidates every previously issued token on every device.

CSRF posture: same-origin only (the Next.js dev/prod server rewrites `/api/*` to the backend),
`SameSite=Lax`, JSON request bodies, CORS allowlist from `CORS_ORIGINS`. Cross-site form posts
cannot carry a JSON body, and cross-site `fetch` is rejected by CORS.

Trusted proxies: the backend believes `X-Forwarded-For` only from peers listed in
`TRUSTED_PROXY_IPS`, and then uses only its **rightmost** entry (the address the trusted proxy
itself appended). Verified 2026-09-28 against Next.js 16.3: the rewrite does **not** append to
`X-Forwarded-For`; it copies the incoming request headers through unchanged and adds only
`x-forwarded-host`. Consequences:
- With an appending reverse proxy (nginx, a load balancer, a hosting edge) in front of Next.js,
  and Next.js not reachable by clients directly, list the peer the backend sees (the Next.js
  server) in `TRUSTED_PROXY_IPS`: the rightmost entry is then the one that proxy appended.
- Without such a proxy, do **not** list the Next.js address: a client-supplied header would pass
  through unchanged and any caller could fill or evade another address's bucket. Leave
  `TRUSTED_PROXY_IPS` empty; the backend then keys on the peer address, which behind the rewrite
  is one shared bucket for everyone, so production requires the reverse proxy above. The backend
  refuses to start when `APP_ENV` is `production` or `staging` and `TRUSTED_PROXY_IPS` is empty
  (docs/DEPLOYMENT.md "Client IP and the proxy": the production stack's Caddy replaces any
  client-supplied header and is the one trusted peer).
- The Playwright/dev recipe sets `TRUSTED_PROXY_IPS=127.0.0.1,::1` as a local convenience only:
  there the header is spoofable and the per-email limit is the effective protection.
Nothing else keys on the client address.

## Errors

Two shapes, and only two:

1. **Business errors** (raised by services): `{"detail": {"code": "<code>", "message": "<text>"}}`.
   The object inside `detail` is `ErrorDetail`. Clients switch on `code`, never on `message`.
2. **Request validation errors**: FastAPI's default `422` with `detail` as a list of
   `{loc, msg, type}` entries. Unchanged from Phase 0.

| `code` | HTTP | When | `message` (user-facing, may be shown verbatim) |
|---|---|---|---|
| `not_authenticated` | 401 | No/invalid/expired cookie, inactive user, `tv` mismatch | "Please log in to continue." |
| `invalid_credentials` | 401 | Unknown email **or** wrong password (identical response for both) | "Email or password is incorrect." |
| `rate_limited` | 429 | More than `LOGIN_RATE_LIMIT_ATTEMPTS` failed logins for the same email **or** (when it is known) the same client IP within `LOGIN_RATE_LIMIT_WINDOW_SECONDS`; or more than `WAITLIST_RATE_LIMIT_ATTEMPTS` `POST /waitlist` requests that pass body validation (per email, plus per client IP when known) within `WAITLIST_RATE_LIMIT_WINDOW_SECONDS` (see "Rate limits") | "Too many login attempts. Please try again in a few minutes." (login) / "Too many requests. Please try again later." (waitlist) |
| `rate_limited` | 429 | More than `SIGNUP_EMAIL_RATE_LIMIT_ATTEMPTS` (3) `POST /auth/signup` requests for the same email, or `SIGNUP_IP_RATE_LIMIT_ATTEMPTS` (10) from the same client IP when it is known, per hour, any outcome | "Too many sign-up attempts. Please try again later." |
| `rate_limited` | 429 | More than `PARSE_RATE_LIMIT_PER_HOUR` (60) `POST /sessions/parse` requests by the same athlete in any rolling hour, or `PARSE_RATE_LIMIT_PER_DAY` (300) in any rolling 24 hours, any outcome | "You've reached the limit for reading sessions for now. Try again in {wait}." (one neutral wording for both windows; the client shows it verbatim; {wait} from `Retry-After`, rounded: "about a minute", "about N minutes" under 90 minutes, else "about N hours") |
| `email_taken` | 409 | Signup with an email that already exists (compared lowercased) | "An account with this email already exists." |
| `signups_closed` | 403 | `POST /auth/signup` while `SIGNUPS_OPEN` is false; checked before everything else, the same answer for every request, nothing stored or counted | "Zamor isn't open for new accounts yet. You can join the waitlist on the home page." |
| `signup_under_13` | 403 | Age < 13 at signup | "AthleteOS isn't available for athletes under 13 yet. We're building a guardian-approved way to join." |
| `not_found` | 404 | Resource does not exist **or belongs to another athlete** (never 403) | "Not found." |
| `parser_unavailable` | 503 | Text that takes the `llm` parse path while `LLM_PROVIDER=anthropic` has no `ANTHROPIC_API_KEY`, or the provider call failed before producing any output (the `repeat` and `vocabulary` paths never need a key) | "The session parser is temporarily unavailable. Your text was not saved; please try again shortly." |
| `parse_run_not_found` | 404 | `parse_run_id` on save is unknown or belongs to another athlete | "Not found." |
| `parse_run_already_used` | 409 | `POST /sessions` with a `parse_run_id` another session already references (a repeated or concurrent save of the same draft); nothing is stored | "This session has already been saved." |
| `parse_run_failed` | 422 | `POST /sessions` with the id of a parse run whose `status` is `failure`; nothing is stored | "That text couldn't be read into a session, so it can't be saved from it. Please try again." |
| `invalid_activity` | 422 | The merged activity after a PATCH fails `ParsedActivity` validation | The Pydantic error summary, e.g. "sets and reps must be provided together" |
| `wrong_password` | 400 | `current_password` on change-password does not match | "Current password is incorrect." |
| `age_confirmation_required` | 422 | `POST /waitlist` with `age_confirmed` not `true`; nothing is stored | "You need to be 13 or older to join the waitlist." |
| `unknown_activity` | 422 | `POST /vocabulary` with a `canonical_id` the knowledge base does not have | "That activity isn't in the knowledge base. Pick one from the list." |
| `unknown_region` | 422 | `POST /soreness` with a `region_id` that is not a knowledge-base body region | "That body region isn't one Zamor knows. Pick one from the body map." |
| `unknown_area` | 422 | `POST /soreness`, `POST` / `PUT /health-problems` with an `area` that is not one of the 18 body areas (`GET /soreness/areas`) | "That body area isn't one Zamor knows. Pick one from the list." |
| `invalid_phrase` | 422 | A vocabulary phrase that is empty once normalised (the DTO rejects it first as a validation error; the service refuses it too) | "The phrase needs at least one letter or number." |
| `reserved_phrase` | 422 | `POST /vocabulary` with a phrase the parser treats as a repeat phrase ("the usual", "same as last time"); nothing is stored | "That phrase is used for repeating a session, so it can't be saved." |
| `date_in_future` | 422 | `PUT /wellness/{date}`, `POST /soreness`, `POST` / `PUT /illness-log`, `/health-problems`, `/measurements` or `POST /equipment/{id}/events` dated after today in the athlete's timezone | "That date hasn't happened yet." |
| `invalid_range` | 422 | `GET /wellness` / `GET /soreness` / `GET /illness-log` with `start > end` or `end - start > 90` days (`GET /planning/plans`: 92 days; `GET /sessions` with both `from` and `to`: `to` before `from` or more than 366 days inclusive); `PATCH /tournaments/{id}` whose merged dates have `end_date < start_date` or span more than 31 days | "The date range must run forwards and cover at most 90 days." (31 for tournaments) |
| `regenerate_limit` | 429 | A 4th `POST /reports/weekly/regenerate` by the same athlete in one UTC day | "You can refresh this summary 3 times a day. Please try again tomorrow." |
| `too_many_matches` | 422 | `POST /sessions/{id}/matches` on a session that already holds 10 matches; nothing is stored | "A session can hold at most 10 matches." |
| `invalid_match` | 422 | `PATCH /matches/{id}` whose merged match fails validation (score `w/o` and result `walkover` go together); nothing is stored | The validation message, e.g. "score 'w/o' and result 'walkover' go together" |
| `grantee_not_eligible` | 422 | `POST /sharing/grants` with the caller's own email; or a `guardian` grant to someone who is not the caller's active guardian (launch final L3: any other email gets `201 pending_acceptance`, whether or not it has an account) | "That's your own email. Enter the email of the person you want to share with." / (guardian) "You can share with a guardian once they are linked to your account and the 48-hour waiting period is over. Sharing is always your choice; a coach can never require it." |
| `invalid_grant_period` | 422 | `ends_at` not after now, or more than 365 days after the grant's `starts_at` (create and PATCH) | "The end date must be in the future and at most 365 days after sharing starts." |
| `grant_exists` | 409 | `POST /sharing/grants` while a live (pending acceptance, pending guardian or active; not revoked, declined or expired) grant to the same typed email exists in the same scope (Phase 7b: the same `team_id`, or both personal); or `POST /sharing/invitations/{id}/accept` while the same athlete already shares with the caller through another accepted live grant in the same scope | "You already share with this person. Edit that sharing instead." / (accept) "This athlete already shares with you. You can decline this one; they can edit the sharing you already have." |
| `invitation_changed` | 409 | `POST /sharing/invitations/{id}/accept` whose body (`role`, `categories`, `digest`, `ends_at`) no longer matches the invitation (the athlete changed it after the list was read); it stays pending | "This invitation has changed since you opened it. Please review it again." |
| `rate_limited` | 429 | More than `GRANT_CREATE_RATE_LIMIT_ATTEMPTS` (20) `POST /sharing/grants` by the same owner per 24 hours, any outcome | "You've sent a lot of sharing invitations today. Please try again later." |
| `invalid_grant_state` | 409 | PATCH of a revoked, declined or expired grant (incl. a guardian-role grant ended at 18); guardian approval of a grant that is not `pending_guardian`; accepting or declining an invitation that no longer waits (launch final L3) | "This sharing can't be changed in its current state." |
| `invalid_grant_state` | 409 | Guardian approval whose body (`categories`, `digest`, `ends_at`) no longer matches the grant (the minor changed it after the guardian looked); the grant stays pending | "This sharing has changed since you opened it. Please review it again." |
| `invalid_grant_state` | 409 | Guardian approval of a grant whose grantee is the caller (`is_you: true`); the grant stays pending until another active guardian approves | "You can't approve sharing with yourself. Another guardian needs to approve it." |
| `guardian_not_applicable` | 422 | An athlete aged 18+ creates a guardian invite or a `guardian` grant | "Guardian links are for athletes under 18." |
| `guardian_must_be_adult` | 422 | `POST /guardian/redeem` by an account under 18 (checked before the code is looked up) | "Only an adult (18 or older) with their own account can be a guardian." |
| `guardian_link_exists` | 409 | Redeeming a code while a live link between the same two accounts exists | "You are already linked to this athlete." |
| `invalid_link_state` | 409 | Accepting a link that is not `pending_acceptance`; cancelling a cancelled or ended link | "This link can't be changed in its current state." |
| `rate_limited` | 429 | More than 10 `POST /guardian/redeem` attempts per hour by the same user, or (when known) from the same client IP | "Too many attempts. Please try again later." |
| `guardian_limit` | 409 | `POST /guardian/redeem` for a minor who already has 2 guardian links pending acceptance, cooling off or active | "This athlete already has 2 guardians linked or waiting, which is the most an account can have. The athlete can remove one before another is added." |
| `invalid_plan_state` | 409 | Accepting or declining a planned session that is not `proposed` | "This planned session has already been answered or withdrawn." |
| `invalid_plan` | 422 | `POST /planning/plans` (own plan) whose title fails `app.safety.language.find_violations`; nothing is stored or logged. (A group proposal's title is a fixed list: anything else is a plain `422` validation error on `title`, which never echoes the value.) | "Please reword the title. Keep it to a short description of the session." |
| `family_not_applicable` | 422 | `POST /sharing/grants` with role `family` by an athlete under 18 (minors use a verified guardian link and the `guardian` role) | "Under 18? Share with a parent or guardian once they are linked to your account." |
| `invalid_import` | 422 | `POST /imports/apple-health`: malformed multipart or no `file` field (synchronous); since launch final L4, malformed or unsafe XML, not an Apple Health export or no export.xml in the zip are reported as a failed import job's `error_code`; nothing is stored | "We couldn't read that file as an Apple Health export. Nothing was imported. Export it again from the Health app and upload the zip or export.xml." |
| `import_too_large` | 413 | The upload is above the configured cap (synchronous); since launch final L4 the zip's member count or its export.xml's uncompressed size above the cap is reported as a failed import job's `error_code` instead | "That file is too large to import (the limit is {n} MB). Nothing was imported." |
| `import_failed` | (job only) | Never an HTTP status: the `error_code` of a background Apple Health import whose worker failed or was interrupted (or still `processing` after an hour), `GET /imports/jobs/{id}` (launch final L4) | "We couldn't finish importing that file. Please try again; anything already imported is not added twice." |
| `unsupported_import_file` | 415 | Not multipart, or the file is not a `.zip` / `.xml` whose content matches | "Upload the Apple Health export as a .zip file or as export.xml." |
| `rate_limited` | 429 | More than 5 file imports or 60 batch imports per hour by the same user | "Too many imports. Please try again later." |
| `invalid_workout_state` | 409 | A reconciliation action not allowed in the workout's current status | "This workout has already been reviewed. Undo that first to change it." |
| `session_already_linked` | 409 | Linking to a session already linked to (or created from) another workout | "That session is already linked to another imported workout." |
| `invalid_workout` | 422 | Using a workout longer than 600 min as a session duration | "This workout is longer than a session can be (10 hours), so its duration can't be used for a session." |
| `coach_qa_not_enabled` | 409 | `POST /coach-qa/ask` while Ask Zamor is off | "Ask Zamor is off. Turn it on in settings to ask questions about your logged training." |
| `coach_qa_limit` | 429 | More than `COACH_QA_DAILY_LIMIT` (20) questions reached the model this UTC day | "You can ask Zamor {n} questions a day. Please try again tomorrow." |
| `coach_qa_unavailable` | 503 | Model provider error or no provider configured | "Ask Zamor is temporarily unavailable. Please try again shortly." |
| `rate_limit_unavailable` | 503 | A rate-limited request whose limiter could not get a database connection within `RATE_LIMIT_POOL_TIMEOUT_SECONDS` (fail closed, "Rate limits"); `Retry-After: 5` | "We're busy right now. Please try again in a few seconds." |
| `provider_disabled` | 409 | A connection route for a provider that is not configured on this server (no client credentials; Garmin until J3) | "This app can't be connected right now." |
| `not_connected` | 409 | `POST /connections/{provider}/sync` without a connection | "This app isn't connected yet. Connect it first." |
| `reconnect_required` | 409 | `POST /connections/{provider}/sync` on a connection in `error` (repeated authorization failures, or a token that can no longer be read) | "This connection has stopped working. Connect the app again to keep syncing." |
| `provider_unavailable` | 503 | `POST /connections/{provider}/sync` when the provider did not answer usefully after retries; `Retry-After: 60` | "We couldn't reach the app just now. Please try again later." |
| `rate_limited` | 429 | More than `CONNECTION_START_RATE_LIMIT_ATTEMPTS` (10) connect starts or `CONNECTION_SYNC_RATE_LIMIT_ATTEMPTS` (6) syncs per hour by the same user | "Too many requests. Please try again later." |
| `invalid_signature` | 401 | `POST /webhooks/whoop` with a missing or wrong signature, a timestamp more than 5 minutes off, or WHOOP not configured | "Invalid signature." (not shown to athletes) |
| `payload_too_large` | 413 | `POST /webhooks/whoop` body over 64 KiB; `POST /webhooks/garmin/{secret}` body over 2 MiB | "Payload too large." (not shown to athletes) |
| `invalid_webhook` | 422 | `POST /webhooks/whoop`: correctly signed but malformed body; `POST /webhooks/garmin/{secret}`: body not a JSON object | "Malformed webhook payload." (not shown to athletes) |
| `email_not_verified` | 403 | Launch final: `POST /sharing/grants`, `GET /sharing/invitations`, `POST /sharing/invitations/{id}/accept` and `/decline`, `POST /sharing/guardian-invites`, `POST /sharing/guardian-links/{id}/accept`, `POST /guardian/redeem`, `POST /guardian/grants/{id}/approve`, `POST /planning/groups`, `POST /connections/{provider}/start`, and a `PATCH /sharing/grants/{id}` that widens a grant (L6 decision a; narrowing, revoking and cancelling never need it) by an account whose email is not confirmed (`user.email_verified: false`), after authentication and before anything else | "Please confirm your email address first. You can ask for a new link in Settings." |
| `invalid_token` | 400 | `POST /auth/verify-email`, `/auth/password-reset/confirm` or `/auth/confirm-email-change` with an unknown, expired, already used or wrong-purpose token (one identical answer) | "This link is invalid or has expired. Please ask for a new one." |
| `email_unavailable` | 503 | `POST /auth/resend-verification` when the mail server refused or could not be reached; `Retry-After: 60` | "We couldn't send the email just now. Please try again in a few minutes." |
| `rate_limited` | 429 | More than 3 `POST /auth/resend-verification` per user, 3 `POST /auth/password-reset/request` per email or 10 per client IP, or 3 link-sending `POST /auth/change-email` per user, per hour | "Too many emails requested. Please try again later." |
| `display_name_not_allowed` | 422 | Signup or `PATCH /auth/profile` with a display name that contains contact details (phone number, email, URL or domain, @handle, messaging/social handle; "Display names"); the value is never echoed and nothing is stored | "Names can't include contact details like phone numbers, emails or social handles." |
| `legal_not_accepted` | 422 | Signup whose `accepted_terms_version` / `accepted_privacy_version` is not the current version (`GET /legal`); nothing is stored | "Please read and accept the current terms and privacy notice to create an account." |
| `sports_conflict` | 422 | Signup or `PATCH /auth/profile` whose resulting `secondary_sports` would contain the resulting `primary_sport` (Phase 7; the stored value stands in for a field that is absent from a PATCH); nothing is stored | "Your main sport is already covered. Pick other sports as secondary sports." |
| `email_taken` | 409 | `POST /auth/confirm-email-change` when another account uses the new address by now (the token stays unused) | "That email address can't be used. Please choose a different one." |
| `email_unchanged` | 422 | `POST /auth/change-email` with the account's current address | "That's already the email address on your account." |
| `adults_only` | 403 | Phase 7b: signup or `PATCH /auth/profile` by a person under 18 asking for `primary_use` `staff` / `guardian`; any endpoint under "Organizations and teams (Phase 7b)" or "Records (Phase 7b)" called by an account under 18 (checked right after authentication, before the body and before `email_not_verified`); a grant that is team-scoped, has an adults-only role (`clinician`, and from T2b `nutritionist`, `sport_psychologist`, `athletic_trainer`) or names `clinical` / `restriction_summary` / `nutrition` created, or widened by `PATCH`, by an owner under 18. Never for a minor *subject*: anyone else asking about an athlete under 18 (a record, a membership, an invitation to accept) gets `404 not_found`, so no adult learns an athlete's age (P7-D12) | "This part of Zamor is for people aged 18 or over." |
| `category_not_allowed_for_role` | 422 | Phase 7b: `PATCH /sharing/grants/{id}` adding (not keeping) a category the grant's stored role may not hold (`ROLES_FOR_CATEGORY`, table in "Sharing (Phase 5)"; e.g. `clinical` for a coach, `nutrition` for an S&C coach, `soreness` for a nutritionist, anything but `wellness` for a sport psychologist; on create the same rule is a validation `422`) | "That kind of information can only be shared with someone in a different role." |
| `team_membership_required` | 409 | Phase 7b: accepting a team-scoped grant while the caller is not an active member of that team in a staff role (`coach`, `s_and_c`, `physio`, `clinician`, and from T2b `nutritionist`, `sport_psychologist`, `athletic_trainer`), or (T3, P7-D32) whose membership role differs from the grant's role; it stays pending | "You need to be active staff on this team to accept this." |
| `team_archived` | 409 | Phase 7b review: `POST /records` with the `team_id` of an archived team, by a caller who holds the write right in that scope (anyone else gets the `404` first); nothing stored | "This team is archived, so records can't be added to it." |
| `name_not_allowed` | 422 | Phase 7b: an organization or team name with contact details (same filter as display names); never echoed | "Names can't include contact details like phone numbers, emails or social handles." |
| `membership_exists` | 409 | Phase 7b: accepting a team invitation while the caller already has a non-ended membership of that team ("You're already part of this team."); `POST /teams/{id}/invitations` when the email's keyed hash matches a non-ended membership or waiting invitation of that team (same answer for known and unknown emails), worded for the inviter: "This address already has an invitation or membership on this team." | "You're already part of this team." (accept) |
| `invalid_membership_state` | 409 | Phase 7b: accepting, declining or withdrawing an invitation that no longer waits; suspending, reinstating or ending a membership whose status does not allow it | "This membership can't be changed in its current state." |
| `last_org_admin` | 409 | Phase 7b: ending the only active `org_admin` membership of an organization | "An organization needs at least one admin." |
| `rate_limited` | 429 | Phase 7b: more than `MEMBERSHIP_INVITE_RATE_LIMIT_ATTEMPTS` (50) `POST /teams/{id}/invitations` by the same user per 24 hours, any outcome | "You've sent a lot of invitations today. Please try again later." |
| `invalid_record_state` | 409 | Phase 7b: approving a version that is not the lineage's draft; revising an archived lineage; archiving a lineage with no approved version; deleting a record that is not a draft | "This record can't be changed in its current state." |
| `record_version_conflict` | 409 | Phase 7b: `base_version` (revision) or `version` (approve) is not the lineage's latest version | "This record has changed since you opened it. Please review it again." |
| `record_type_mismatch` | 422 | Phase 7b: a revision whose `record_type` differs from the lineage's | "A revision must keep the record's type." |
| `invalid_event_time` | 422 | Phase 7b: `event_at` more than 24 hours in the future | "That time hasn't happened yet." |
| `invalid_recipients` | 422 | Phase 7b: a restriction summary naming someone who is not among `GET /records/restriction-summaries/recipient-options` for that athlete and team scope | "Choose recipients from the list of people this athlete shares summaries with." |
| `invalid_summary_period` | 422 | Phase 7b: `ends_at` already in the past, or `effective_from` more than 30 days ago (athlete's timezone); T3: also approving a summary draft whose `ends_at` has passed | "Pick dates from the last 30 days onwards, ending today or later." |
| `share_confirmation_required` | 422 | Phase 7b: approving a restriction summary without `share`, or sending `share` for another record type | "Review who will see this summary before sharing it." |
| `summary_changed` | 409 | Phase 7b: the `share` confirmation no longer matches the draft (recipients as a set, `effective_from`, `ends_at`) or a recipient is no longer eligible; it stays a draft | "Who can see this summary has changed. Please review it again." |

`429` responses include a `Retry-After` header (whole seconds, at least 1); for
`regenerate_limit` and `coach_qa_limit` it is the time until the next UTC midnight.

### Rate limits

Every limit below is **database-backed** (`rate_limit_events`, `app.core.rate_limit`): it is
shared by every API process and survives restarts. Each counted request is one row whose
`bucket` is an HMAC-SHA256, keyed by a server pepper (`RATE_LIMIT_PEPPER`, else derived from
`JWT_SECRET`), of the limiter's scope and key: no raw email, IP address or id is stored
(docs/DATA_MODEL.md "rate_limit_events"). A request is refused (`429`, nothing counted) while
any of its buckets is full; `Retry-After` is the time until enough of that bucket's events
leave the window (sliding windows) or until the next UTC midnight (daily quotas). Counting and
refusing are atomic per bucket (a Postgres advisory transaction lock), so concurrent requests
never pass a limit together, and a counted attempt stays counted when the request later fails.
Rows become prunable once older than the longest window (at least a day) and are deleted by
`app.core.rate_limit.prune_rate_limit_events` (the daily job, `python -m app.jobs.daily`, once a
day, so a row lives up to about 48 hours).

**Fail closed.** On Postgres the limiter runs on its own small connection pool, never on the
request's (`RATE_LIMIT_POOL_SIZE` 5, `RATE_LIMIT_MAX_OVERFLOW` 5,
`RATE_LIMIT_POOL_TIMEOUT_SECONDS` 5 per API process; docs/DEPLOYMENT.md "Database
connections"). When no limiter connection frees up within the timeout, every limited request
(login, signup, waitlist, guardian redeem, export, imports, parse, the narrative quotas) is
refused with `503 rate_limit_unavailable`, `Retry-After: 5` and "We're busy right now. Please
try again in a few seconds." It is never let through uncounted. Per-IP buckets use the client IP
resolution of `POST /auth/login` ("Trusted proxies"); when the IP is unknown only the other
bucket applies.

| Limit | Key(s) | Default | Counts | Setting(s) | Error |
|---|---|---|---|---|---|
| Login (and the password of `POST /account/delete`) | email; client IP | 10 per 15 min | failures (an attempt is reserved first; a success clears the email bucket and gives the IP reservation back) | `LOGIN_RATE_LIMIT_ATTEMPTS`, `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Signup | email | 3 per hour | every request past body validation | `SIGNUP_EMAIL_RATE_LIMIT_ATTEMPTS`, `SIGNUP_EMAIL_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Signup | client IP | 10 per hour | every request past body validation | `SIGNUP_IP_RATE_LIMIT_ATTEMPTS`, `SIGNUP_IP_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Waitlist | email; client IP | 5 per hour | every request past body validation | `WAITLIST_RATE_LIMIT_ATTEMPTS`, `WAITLIST_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Guardian invite redeem | user; client IP | 10 per hour | every attempt | `GUARDIAN_REDEEM_RATE_LIMIT_ATTEMPTS`, `GUARDIAN_REDEEM_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Account export | user | 5 per hour | every request | `EXPORT_RATE_LIMIT_ATTEMPTS`, `EXPORT_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Apple Health file import | user | 5 per hour | every request | `IMPORT_RATE_LIMIT_ATTEMPTS`, `IMPORT_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Batch import | user | 60 per hour | every request | `BATCH_IMPORT_RATE_LIMIT_ATTEMPTS`, `BATCH_IMPORT_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Session parse | athlete | 60 per rolling hour and 300 per rolling 24 h | every request, whatever path (`llm`, `vocabulary`, `repeat`) or outcome (a `503` counts) | `PARSE_RATE_LIMIT_PER_HOUR`, `PARSE_RATE_LIMIT_PER_DAY` | `429 rate_limited` |
| Weekly narrative, all model calls | athlete | 20 per UTC day | model calls only (cached narratives never count; a provider failure gives the use back) | `NARRATIVE_DAILY_LIMIT` | none: the stored narrative `stale: true`, else `unavailable` |
| Weekly narrative, manual regenerations | athlete | 3 per UTC day | regenerations that reached the narrator | - | `429 regenerate_limit` |
| Weekly narrative, automatic rewrites | athlete | 10 per UTC day | rewrites of a stored week | - | none: the stored narrative `stale: true` |
| Ask Zamor | athlete | 20 per UTC day | questions that reach the model | `COACH_QA_DAILY_LIMIT` | `429 coach_qa_limit` |
| Connect start | user | 10 per hour | every request past the provider check | `CONNECTION_START_RATE_LIMIT_ATTEMPTS`, `CONNECTION_START_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Connection sync | user | 6 per hour | every sync that reaches the provider | `CONNECTION_SYNC_RATE_LIMIT_ATTEMPTS`, `CONNECTION_SYNC_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Resend verification | user | 3 per hour | every request | `RESEND_VERIFICATION_RATE_LIMIT_ATTEMPTS`, `RESEND_VERIFICATION_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Password reset request | email; client IP | 3 per hour per email, 10 per hour per IP | every request past body validation, whether or not the account exists | `PASSWORD_RESET_EMAIL_RATE_LIMIT_ATTEMPTS`, `PASSWORD_RESET_IP_RATE_LIMIT_ATTEMPTS`, `PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Email change | user | 3 per hour | requests with the correct password (the password check counts like a login) | `CHANGE_EMAIL_RATE_LIMIT_ATTEMPTS`, `CHANGE_EMAIL_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Profile changes (final review) | user | 30 per hour | every request past body validation, refused names included | `PROFILE_RATE_LIMIT_ATTEMPTS`, `PROFILE_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |
| Grant creation (launch final L3) | owner athlete | 20 per 24 h | every request past authentication, verification and body validation, whatever the outcome | `GRANT_CREATE_RATE_LIMIT_ATTEMPTS`, `GRANT_CREATE_RATE_LIMIT_WINDOW_SECONDS` | `429 rate_limited` |

Ask Zamor counts its own `coach_qa_audit` rows under a lock on the athlete row (docs/API.md
"Ask Zamor"), also in the database, so it too holds across processes and restarts.

A `422` entry's `msg` may quote a fragment of the offending **non-secret** input (Pydantic's UUID
and email parsing messages do, e.g. for a malformed `parse_run_id`). Submitted passwords are never
echoed, in a response or a log (test-guarded); `input` and `ctx` are always stripped.

## Models (quick reference)

| Model | File | Used by |
|---|---|---|
| `SignupRequest`, `LoginRequest`, `ChangePasswordRequest`, `ProfilePatch`, `VerifyEmailRequest`, `PasswordResetRequest`, `PasswordResetConfirm`, `ChangeEmailRequest`, `ConfirmEmailChangeRequest` | `schemas/auth.py` | request bodies |
| `RequestAccepted` | `schemas/auth.py` | `202` of `POST /auth/password-reset/request` and `POST /auth/change-email` |
| `LegalDocumentOut`, `LegalVersionsOut` | `schemas/legal.py` | `GET /legal`, `GET /legal/{privacy,terms}` |
| `UserOut`, `AthleteOut`, `AuthResponse`, `ErrorDetail` | `schemas/auth.py` | responses |
| `ParseRequest`, `ParseResponse` | `schemas/session.py` | `POST /sessions/parse` |
| `SessionCreateRequest` | `schemas/session.py` | `POST /sessions` |
| `ActivityPatch` | `schemas/session.py` | `PATCH /sessions/{id}/activities/{position}` |
| `SessionPatch` | `schemas/session.py` | `PATCH /sessions/{id}` |
| `ActivityOut`, `CorrectionOut`, `SessionSummary`, `SessionDetail`, `SessionListResponse` | `schemas/session.py` | responses |
| `ParsedSession`, `ParsedActivity`, `ParseFailure` | `schemas/parsed_session.py` | embedded in the above; unchanged |
| `WeeklySummary` (= `WeeklyLoadResponse`), `DailyLoad`, `SportShare`, `RegionSummary`, `RegionDay`, `Contributor`, `UnmappedActivityRef`, `SideSplit`, `WeeklyServes`, `ServeDay`, `StructureLoad`, `StructureReference` | `schemas/load.py` | `GET /load/weekly` |
| `SessionLoadExplanation`, `LoadEstimate`, `ActivityExplanation`, `ActivityFactors`, `RegionalLoadResult`, `SideSplit` | `schemas/load.py` | `GET /load/sessions/{id}` |
| `RecomputeResponse` | `schemas/load.py` | `POST /load/recompute` |
| `KBActivitiesResponse`, `KBActivityOut`, `KBMovementPattern`, `KBRegionWeight` | `schemas/load.py` | `GET /kb/activities` |
| `KBStructuresResponse`, `KBStructureOut` | `schemas/load.py` | `GET /kb/structures` |
| `WaitlistRequest`, `WaitlistResponse` | `schemas/waitlist.py` | `POST /waitlist` (pre-launch, unauthenticated) |
| `VocabularyEntryIn`, `VocabularyEntryOut`, `VocabularyListResponse` | `schemas/vocabulary.py` | `/vocabulary` (Phase 3) |
| `WellnessIn`, `WellnessOut`, `WellnessBaseline`, `WellnessRangeResponse` | `schemas/wellness.py` | `/wellness` (Phase 3) |
| `SorenessIn`, `SorenessOut`, `Guidance`, `SorenessRangeResponse` | `schemas/soreness.py` | `/soreness` (Phase 3) |
| `WeeklyReportResponse`, `WeeklyReportParagraph` | `schemas/reports.py` | `/reports/weekly` (Phase 3) |
| `ImportResult`, `ImportCounts`, `ImportBatchIn`, `BatchWorkoutIn`, `BatchRecoveryIn`, `WorkoutOut`, `WorkoutReviewItem`, `WorkoutListResponse`, `LinkSuggestionOut`, `SuggestedSession`, `LinkRequest`, `AddAsSessionRequest` | `schemas/imports.py` | `/imports` (Phase 6) |
| `RecoveryResponse`, `RecoveryMetricOut`, `RecoveryPoint`, `AssociationsResponse` (+ engine `RecoverySummary`, `Association`) | `schemas/recovery.py` | `/recovery`, `/insights/associations` (Phase 6) |
| `CoachQAOptIn`, `CoachQAStatus`, `CoachAskResponse`, `CitationOut` (+ `CoachQuestionIn`, `CoachAnswer` in `schemas/coach_qa.py`) | `schemas/coach_qa_api.py` | `/coach-qa` (Phase 6) |
| `SessionExtras`, `MatchIn`, `MatchPatch`, `MatchOut` | `schemas/tennis.py` | `extras` on `POST /sessions` and `POST /sessions/parse`; `/sessions/{id}/matches`, `/matches` (Phase 4) |
| `TournamentIn`, `TournamentPatch`, `TournamentOut`, `TournamentListResponse`, `TournamentDetail`, `TournamentSessionRef`, `TournamentBrief`, `BriefWindow`, `PreviousTournament`, `ResultCounts` | `schemas/tennis.py` | `/tournaments` (Phase 4) |
| `EquipmentIn`, `EquipmentPatch`, `EquipmentDetails`, `EquipmentOut`, `EquipmentDetail`, `EquipmentListResponse`, `EquipmentEventIn`, `EquipmentEventOut` | `schemas/tennis.py` | `/equipment` (Phase 4) |
| `TemperatureBand`, `HumidityBand`, `MatchResult`, `EquipmentKind`, `EquipmentEventKind`, `TensionUnit` | `schemas/tennis.py` | Phase 4 enums |
| `GrantCreate`, `GrantPatch`, `GrantOut`, `GrantListResponse`, `SharingSummary`, `AccessLogItem`, `AccessLogResponse`, `GuardianInviteCreated`, `GuardianLinkOut`, `GuardianLinkListResponse`, `InvitationOut`, `InvitationListResponse`, `InvitationDecision` (launch final) | `schemas/sharing.py` | `/sharing` (Phase 5) |
| `GuardianRedeemRequest`, `GuardianMinorOut`, `GuardianMinorsResponse`, `GuardianGrantView` | `schemas/sharing.py` | `/guardian` (Phase 5) |
| `SharedAthleteOut`, `SharedAthletesResponse`, `SharedSessionOut`, `SharedSessionListResponse`, `SharedMatchListResponse` | `schemas/sharing.py` | `/shared` (Phase 5; the load, wellness and soreness reads reuse `WeeklySummary`, `WellnessRangeResponse`, `SorenessRangeResponse`) |
| `GrantRole`, `GrantStatus`, `GuardianLinkStatus` | `schemas/sharing.py` | Phase 5 enums |
| `OrganizationCreate`, `OrganizationOut`, `OrganizationListResponse`, `TeamCreate`, `TeamOut`, `TeamListResponse`, `SeasonCreate`, `SeasonOut`, `SeasonListResponse`, `RosterMemberOut`, `TeamRosterResponse`, `MembershipInvitationCreate`, `MembershipInvitationSent`, `MembershipInvitationSentListResponse`, `MembershipInvitationOut`, `MembershipInvitationListResponse`, `MembershipInvitationDecision`, `MembershipOut`, `MembershipListResponse`, `MembershipEndResponse`, `TransitionReportOut`, `TransitionReportListResponse`, `TransitionGrantItem`, `TransitionSummaryItem`, `TeamRole`, `MembershipStatus`, `MembershipEndedReason` | `schemas/teams.py` | `/organizations`, `/teams`, `/memberships` (Phase 7b) |

`UserOut` never contains `password_hash` or `token_version` (test-guarded).

## Auth endpoints

### `POST /auth/signup` -> `201 AuthResponse` + cookie

Body: `SignupRequest`.

```json
{
  "email": "Ana.K@Example.com",
  "password": "correct horse battery",
  "display_name": "Ana",
  "date_of_birth": "2010-04-12",
  "primary_sport": "tennis",
  "secondary_sports": ["strength", "running"],
  "handedness": "right",
  "timezone": "Europe/Zagreb",
  "units": "metric",
  "primary_use": "athlete",
  "accepted_terms_version": "3f9c1a0b7d2e",
  "accepted_privacy_version": "8b41c0de92aa"
}
```

Rules:
- While the `SIGNUPS_OPEN` setting is false, every request answers `403 signups_closed` before
  any other rule: nothing is stored and no rate-limit bucket is touched. `GET /legal` reports the
  same switch as `signups_open`. Existing accounts, login and the waitlist are not affected.
- `email` is normalised before storage and every comparison, the same way in every request
  that accepts an email (signup, login, password reset, email change, grants, waitlist) and in
  the operator CLI (`NormalisedEmail`, L6 decision e): trimmed, NFKC (a full-width local part
  becomes ASCII; a full-width or small at sign is never accepted as the separator), validated
  (an IDNA/punycode domain becomes its Unicode form), lowercased. Duplicates -> `409
  email_taken`.
- `password` 8..128 chars, hashed with argon2id. It is never returned, stored in plain text, or
  written to any log (test-guarded).
- `date_of_birth` is required. Age is computed against today's date **in the given `timezone`**.
  Age < 13 -> `403 signup_under_13` and nothing is stored. 13..17 -> `is_minor = true`.
  18+ -> `is_minor = false`. The 13th birthday itself counts as 13; the 18th as 18.
- A `date_of_birth` in the future (UTC date) is a validation error (`422`), not `signup_under_13`.
- `timezone` must be an IANA name (`zoneinfo.available_timezones()`), default `"UTC"`.
- `handedness` may be null (unknown). `units` only affects display; stored values are metric.
- Phase 7: `primary_sport` is **required** (any `Sport` value: `tennis`, `running`, `strength`,
  `soccer`, `basketball`, `swimming`, `baseball`, `golf`, `softball`, `volleyball`,
  `track_field`, `cycling`, `other`; no default). `secondary_sports` is optional (default `[]`):
  up to 5 distinct `Sport` values, in the athlete's order; a repeated value, an unknown value or
  more than 5 is a plain `422`; a list containing the primary sport is `422 sports_conflict`.
- Launch final: `accepted_terms_version` and `accepted_privacy_version` are required and must
  equal the current `version`s (`GET /legal`); otherwise `422 legal_not_accepted` and nothing is
  stored. The acceptance time and both versions are stored with the account
  (`users.terms_accepted_at`, `terms_version`, `privacy_version`).
- Launch final: `display_name` must not contain contact details (`422 display_name_not_allowed`,
  "Display names").
- Phase 7b: `primary_use` is optional, default `"athlete"` (clients that do not send it keep
  working): `"athlete"` | `"staff"` (coach or staff) | `"guardian"` (parent or guardian); any
  other value or `null` is a plain `422`. Stored as `users.primary_use` and returned as
  `user.primary_use`. It only picks the home screen: it grants no access to anyone's data, and
  every account keeps its own athlete profile and can log its own training. `staff` and
  `guardian` are for people aged 18 or over: after the unchanged under-13 rule, an age of
  13..17 (same computation, same timezone) with `primary_use` other than `athlete` is
  `403 adults_only` and nothing is stored. A minor signs up as `athlete`.
- Order of checks: rate limits, legal versions, display name, sports, age (under 13, then
  `adults_only` for a minor supporter), existing email.
- On success the response sets the auth cookie; the client is logged in immediately. The account
  starts **unverified** (`user.email_verified: false`) and a verification email is sent after
  the response ("Email links"). Unverified accounts can log and see their own training; creating
  or widening sharing, answering invitations, guardian invites, link acceptance and approval,
  group proposals and connecting apps answer `403 email_not_verified` until the link is opened
  (stopping or narrowing sharing always works).
- Rate limited before anything else (launch readiness): 3 requests per hour per email and 10
  per hour per client IP when it is known, every request past body validation whatever its
  outcome (`201`, `403`, `409`) -> `429 rate_limited` ("Too many sign-up attempts. Please try
  again later.") with `Retry-After`; nothing is stored. See "Rate limits".

Response (`AuthResponse`):

```json
{
  "user": {"id": "6f1c2b4e-0d3a-4b7f-9c1e-2a5d8f0b3c71", "email": "ana.k@example.com", "created_at": "2026-09-28T10:00:00Z", "email_verified": false, "primary_use": "athlete"},
  "athlete": {
    "id": "9a2b7c1d-5e4f-4a3b-8c2d-1e0f9a8b7c65",
    "display_name": "Ana",
    "date_of_birth": "2010-04-12",
    "is_minor": true,
    "primary_sport": "tennis",
    "secondary_sports": ["strength", "running"],
    "handedness": "right",
    "backhand": null,
    "max_heart_rate": null,
    "timezone": "Europe/Zagreb",
    "units": "metric",
    "capabilities": {
      "matches": true,
      "tournaments": true,
      "equipment": true,
      "surface": true,
      "serve_counts": true,
      "asymmetry": true
    }
  }
}
```

`athlete.secondary_sports` and `athlete.capabilities` are Phase 7 ("Sport capabilities" below);
every response carrying an `AthleteOut` (signup, login, `GET /auth/me`, `PATCH /auth/profile`,
`POST /auth/change-password`) includes both.
`user.primary_use` (Phase 7b) is on every `AuthResponse` (the same five endpoints), always one
of `athlete`, `staff`, `guardian`.

### `POST /auth/login` -> `200 AuthResponse` + cookie

Body: `LoginRequest` (`{"email": "...", "password": "..."}`; email lowercased).
- Unknown email and wrong password both return `401 invalid_credentials` with the same message and
  comparable timing (hash verification runs even for unknown emails).
- After `LOGIN_RATE_LIMIT_ATTEMPTS` (default 10) failures within `LOGIN_RATE_LIMIT_WINDOW_SECONDS`
  (default 900) for the same email **or** the same client IP -> `429 rate_limited` until the
  window passes. A successful login clears the counter for that email and does not count
  against the IP. Database-backed and shared by every process (see "Rate limits").
- The client IP is the peer address of the connection, unless that peer is listed in
  `TRUSTED_PROXY_IPS` (see "Trusted proxies" above for when that is safe): then it is the **rightmost**
  entry of `X-Forwarded-For`, the one that proxy appended. Entries to its left are
  client-controlled and ignored, and the header from any other peer is ignored entirely. A
  trusted proxy that sends no header, or whose rightmost entry is not a valid IP address
  (e.g. `host:port` or garbage), leaves the IP unknown; then only the per-email bucket applies
  (there is deliberately no shared "unknown" bucket, which any caller could fill to lock everyone
  out). Addresses are compared and keyed in canonical form, with IPv4-mapped IPv6
  (`::ffff:a.b.c.d`) collapsed to IPv4. `TRUSTED_PROXY_IPS` accepts a comma-separated string or
  a JSON list; other JSON values are rejected at startup.

### `POST /auth/logout` -> `204`
Clears only the cookie (`Max-Age=0`) on this device. The token itself is not revoked: a captured
token stays valid until its `exp`. Use `POST /auth/logout-all` to invalidate every issued token.
Idempotent; returns 204 even without a valid cookie.

### `POST /auth/logout-all` -> `204`
Requires auth. Increments `users.token_version` (every token issued so far becomes invalid,
on every device) and clears the cookie.

### `POST /auth/change-password` -> `200 AuthResponse` + fresh cookie
Requires auth. Body: `ChangePasswordRequest` (`{"current_password": "...", "new_password": "..."}`,
new password 8..128). Wrong current password -> `400 wrong_password`. On success: new hash stored,
`token_version` incremented, a fresh cookie issued so the current device stays logged in. Launch
final: a "password changed" notice is emailed after the response, and a pending email change is
cancelled (its link stops working).

### `GET /auth/me` -> `200 AuthResponse`
Requires auth. Returns the current user and athlete profile.

### `PATCH /auth/profile` -> `200 AuthResponse` (Phase 4, display name: launch final, sports: Phase 7)
Requires auth (`401 not_authenticated` otherwise). Changes the caller's **own** `handedness`,
`display_name`, `primary_sport`, `secondary_sports` and/or `primary_use` (Phase 7b). Body:
`ProfilePatch`, any of `{"handedness": "left" | "right" | null, "display_name": "...",
"primary_sport": "<Sport>", "secondary_sports": ["<Sport>", ...], "primary_use": "athlete" |
"staff" | "guardian"}`; at least one field must be present (`{}` is a `422`). A
field that is absent stays unchanged; `handedness: null` clears it; `display_name` (1-80
characters after trimming) cannot be null and goes through the contact-detail filter (`422
display_name_not_allowed`, nothing changes). `primary_sport` cannot be null. `secondary_sports`
cannot be null and **replaces the whole list** (`[]` clears it): up to 5 distinct `Sport`
values (a repeat, an unknown value or more than 5 is a plain `422`). The resulting pair must be
consistent: the primary sport must not appear in the secondary list, checked against the
stored value for whichever of the two fields is absent (`422 sports_conflict`, nothing
changes); send both fields in one request to swap them. `primary_use` cannot be null; `staff` or
`guardian` needs the caller to be 18 or over at request time (date of birth in their own
timezone, never the stored `is_minor` flag), otherwise `403 adults_only` and nothing in the
request changes; `athlete` is always allowed. It changes the home screen only. Changing sport makes nothing stale and
hides nothing: sessions keep their own `sport`, and the tennis endpoints (matches,
tournaments, equipment) stay readable and writable for every athlete; only `capabilities` in
the response changes, and with it what the frontend shows. Every other field (date of birth,
minor status, email, ids) is rejected with `422` (`extra="forbid"`). Returns the same shape as
`GET /auth/me`; no cookie is issued. Handedness is not part of any stored load estimate
(docs/LOAD_MODEL.md section 8.1), so changing it makes nothing stale: the next
`GET /load/weekly` and `GET /load/sessions/{id}` use the new value for `side_split`. A new
display name is what people the athlete shares with see from the next read. Rate limited
(final review): 30 requests per hour per user past body validation, refused names included
(`PROFILE_RATE_LIMIT_ATTEMPTS`, `PROFILE_RATE_LIMIT_WINDOW_SECONDS`), so the contact filter
cannot be probed at length: `429 rate_limited` "Too many profile changes. Please try again
later." with `Retry-After`.

**Backhand and maximum heart rate (2026-12-04, migration 0030).** `ProfilePatch` also takes
`"backhand": "one_handed" | "two_handed" | null` and `"max_heart_rate": <integer 100..230> |
null`; either counts as the "at least one field", an absent key stays unchanged and `null`
clears it. `max_heart_rate` is whole beats per minute, the athlete's own entered or tested
value: a number below 100 or above 230, a fraction, a string or a boolean is a `422`. Both are
returned on `AthleteOut` (`athlete.backhand`, `athlete.max_heart_rate`; null until entered) by
every endpoint that returns `AuthResponse`, which is only ever the account's own. Neither is
accepted at signup (`422`), neither is part of any stored load estimate, and neither appears in
any shared payload, digest or guardian view. `backhand` only words which arm a stroke is on
(the weekly `sites` block); `max_heart_rate` is only the divisor of `avg_hr_pct_of_max` on the
owner's own `SessionDetail` ("Session timing and context" below). Both are in the account
export (`profile.backhand`, `profile.max_heart_rate`) and go with the account.

### Sport capabilities (Phase 7)

`AthleteOut.capabilities` tells the frontend which sport-specific features apply to the
athlete. It is computed on every read by one pure function,
`app.core.sport_capabilities.capabilities_for(sports)` (`backend/app/core/sport_capabilities.py`),
from the athlete's sports alone (`[primary_sport, *secondary_sports]`; order does not matter;
a flag is true when any of the sports grants it). It is never stored. The frontend gates
navigation, prompts and examples on these flags and never on `primary_sport === "tennis"`.

```json
{
  "matches": true,
  "tournaments": true,
  "equipment": true,
  "surface": true,
  "serve_counts": true,
  "asymmetry": true
}
```

| Flag | Gates | Granted by |
|---|---|---|
| `matches` | Match logging on sessions (`POST /sessions/{id}/matches`, score, result) | tennis |
| `tournaments` | Tournament blocks (`/tournaments`) and match grouping | tennis |
| `equipment` | Racket and string tracking (`/equipment`, restring events) | tennis |
| `surface` | Court surface on sessions and in load context | tennis |
| `serve_counts` | Serve counts as an activity measure | tennis |
| `asymmetry` | Dominant-side split (`side_split`) from handedness | tennis |

Today only `tennis` grants any flag; every other sport (including team and competition sports)
grants none. `matches` is deliberately **tennis-only** rather than a generic "game" flag: the
match endpoints store tennis set scores (`6-4 7-6(5)`, retirements, walkovers), which mean
nothing for a soccer or volleyball game. Generic competition logging for other sports arrives
with Phase 10 (sport depth); when it does, the sport-to-flag table in `capabilities_for` is the
one place that changes. A `tennis` entry in `secondary_sports` grants the tennis flags exactly
as a tennis primary does.

The flags gate the UI, not the API: the tennis endpoints enforce ownership, never capability,
so an athlete who logged tennis before changing sport still reads and edits that data.

### Display names (launch final)
Signup and `PATCH /auth/profile` refuse a display name that looks like it carries contact
details (`app.core.contact_filter`). The name is first normalised for matching only (it is
stored as typed): NFKD, combining marks (strikethrough, underline, accents) dropped, NFKC
(full-width forms become ASCII), every script's digits become ASCII digits, zero-width
characters removed, lower case, and a small table of Cyrillic and Greek letters that look Latin
folded to Latin. Refused: more than 6 digits in one run (digits separated by at most three
non-letters, or by a single letter, count as one run: "091 - 234 - 5678", "5a5b5c1d2e3f4"; a
year and a squad number further apart do not; "Ana 123456" is allowed), 5 or more digits in a
row written as words and digit groups with at least two digit words ("nine one two three four",
"nine 1 two 3 four"; "Five 2010" is allowed), any `@`, an email address including "at"/"dot"
spelled out or bracketed, a common email provider name as a whole word ("gmail", "aol"; not
"Paola" or "Kaolin"), a
URL or `www.`, a domain with a common top-level domain ("example.com", "example . com",
"example dot com"; not an abbreviation such as "Ma. De La Cruz"), a link host or shortener
(`t.me`, `x.com`, `linktr.ee`, `wa.me`, `bit.ly`, `discord.gg`, ...) or any `label.tld/path`,
an app name that is not an ordinary word (snapchat, insta, tiktok, whatsapp, telegram, discord,
...) followed by a handle, and a short app name that is also a word or initials (snap, ig, tg,
fb, threads, signal) followed by a handle-like token (with a digit, `_` or `.`) or by an
explicit separator (`:`, `->`, `=>`, `=`, `>`, `/`, `@`), so "Snap Dragon" and "Ig Nobel" are
allowed. `422 display_name_not_allowed`, never echoing the value. A deterministic filter, not a
guarantee; an ordinary name that trips it can be changed. Matching is linear-time: spelled
"at"/"dot" forms are first rewritten to `@` / `.` in one pass, and no pattern has nested
repetition (final review; regression-tested on 80-character worst cases).

### Email links (launch final)
Every emailed link is `{PUBLIC_BASE_URL}{path}#token={token}`: the token is in the URL
**fragment**, so it never reaches a server, proxy log or `Referer`. The frontend page reads it
from `location.hash` and POSTs it. Paths: `/verify-email` (24 hours), `/reset-password` (30
minutes), `/confirm-email-change` (24 hours). Tokens are 256-bit random, stored only as SHA-256
(`auth_tokens`), single use, and bound to their purpose; any unknown, expired, used or
wrong-purpose token is the same `400 invalid_token`. Emails are sent after the request's
transaction commits (a background task after the response); a mail-server failure is logged by
exception class only and never fails the request, except for resend-verification, which reports
it (`503 email_unavailable`). Plain text plus minimal HTML, no images or tracking.

### `POST /auth/verify-email` -> `204`
Body `VerifyEmailRequest` `{"token": "..."}`. No sign-in needed. Marks the account's current
email verified and consumes every outstanding verification token of the account. `400
invalid_token` otherwise.

### `POST /auth/resend-verification` -> `204`
Requires auth. Sends a new verification link now (earlier unexpired links keep working until
one is used). Already verified: `204` and nothing is sent. `429 rate_limited` after 3 per hour
per user; `503 email_unavailable` when the mail server failed.

### `POST /auth/password-reset/request` -> `202 RequestAccepted`
Body `PasswordResetRequest` `{"email": "..."}` (lowercased). **Always** `202
{"status": "accepted"}`, whether or not an active account has this email; the response never
reveals it. Both branches query and hash, the email is sent after the response, and the answer
is never faster than `PASSWORD_RESET_MIN_RESPONSE_SECONDS` (0.4 s), so timing is comparable
(best effort). An existing active account gets a 30-minute single-use link (earlier reset links
stay valid until one is used or they expire). Rate limited per email (keyed hash) and per client
IP, any outcome: `429 rate_limited` ("Too many emails requested. Please try again later.").

### `POST /auth/password-reset/confirm` -> `204`
Body `PasswordResetConfirm` `{"token": "...", "new_password": "..."}` (8..128; a `422` does not
consume the token). Sets the new password, increments `token_version` (every device is signed
out, including this browser: its cookie is cleared), consumes every outstanding reset and
email-change token, marks the email verified (the link proved control of the address) and emails
a "password changed" notice. `400 invalid_token` otherwise. Sign in again with the new password.

### `POST /auth/change-email` -> `202 RequestAccepted`
Requires auth. Body `ChangeEmailRequest` `{"new_email": "...", "password": "..."}`. The password
is checked like a login (same limiter: `429 rate_limited` "Too many attempts. Please try again in
a few minutes."; wrong: `400 wrong_password`). The current address: `422 email_unchanged`. Then
(3 per hour per user, `429`) a 24-hour confirmation link goes to the **new** address and a notice
(without the new address) to the current one; any earlier change link stops working. Whether
another account uses the new address is not revealed here. Nothing changes until the link is
opened.

### `POST /auth/confirm-email-change` -> `204`
Body `ConfirmEmailChangeRequest` `{"token": "..."}`. No sign-in needed. The account's email
becomes the new address, marked verified; outstanding verification, email-change and
password-reset tokens are consumed (a reset link sent to the old address stops working);
sessions stay signed in. Another account uses the address by now, including one that moves to
it at the same moment: `409 email_taken` ("That email address can't be used. Please choose a
different one."; the token stays unused).
`400 invalid_token` otherwise.

## Legal (launch final)

Public, no sign-in. The privacy notice and terms are Markdown files the owner writes
(`legal/privacy.md`, `legal/terms.md`, or `LEGAL_DIR`), read once at startup. A document's
`version` is the first 12 hex characters of the SHA-256 of the file, so any edit is a new
version. `is_template` is true while the file still contains
`<!-- ZAMOR-LEGAL-TEMPLATE: replace before launch -->`, or is empty or whitespace only: the
frontend shows a placeholder banner. Production refuses to start while either file is missing,
empty or still a template
(docs/DEPLOYMENT.md "Legal documents"). Responses carry `Cache-Control: no-cache`.

### `GET /legal` -> `200 LegalVersionsOut`
`{"terms_version": "3f9c1a0b7d2e", "privacy_version": "8b41c0de92aa", "is_template": true,
"signups_open": true}`: the values signup must send, and whether new accounts are open
(`SIGNUPS_OPEN`; when false the signup page shows a notice instead of the form).

### `GET /legal/{kind}` -> `200 LegalDocumentOut`
`kind` is `privacy` or `terms` (anything else: `422`).
`{"version": "8b41c0de92aa", "content_markdown": "# Privacy notice\n...", "is_template": true}`.

## Session endpoints

All require auth (`401 not_authenticated` otherwise) and operate strictly on the calling
athlete's rows. A session or parse run owned by someone else is indistinguishable from one that
does not exist: `404`, never `403`.

### `POST /sessions/parse` -> `200 ParseResponse`

Turns free text into a draft. **Saves nothing except a `parse_runs` row.**

Body: `ParseRequest`:

```json
{"text": "90 min on clay, mostly side to side drills, then 3x8 squats at 60kg", "session_date": null}
```

- `text` 1..4000 chars, whitespace-stripped.
- Rate limited per athlete before anything else (launch readiness, the LLM-cost surface): 60
  requests per rolling hour and 300 per rolling 24 hours, every request whatever its path or
  outcome -> `429 rate_limited` with `Retry-After` and a plain message, the same for the hourly
  and the daily window ("You've reached the limit for reading sessions for now. Try again in
  about 12 minutes." / "... Try again in about 5 hours."); no `parse_runs` row. See
  "Rate limits".
- `AthleteContext(primary_sport, handedness, today, timezone, vocabulary, recent_activities)` is
  built from the athlete row (today in the athlete's timezone), the athlete's confirmed
  vocabulary (entries whose id the current knowledge base still has) and, only when the text
  refers to an earlier workout (`vocabulary.wants_history`), the recent matching activities
  (below). The client is chosen by `LLM_PROVIDER`: `anthropic` (needs `ANTHROPIC_API_KEY`) or
  `stub` (deterministic, no network; used for local dev and Playwright).
- **Three paths (Phase 3), reported in `ParseResponse.path`**, tried in this order:
  1. `repeat`: the text is a repeat phrase (`vocabulary.detect_repeat`: "same as last time",
     "same as yesterday", "the usual", "repeat my last session", optionally with one sport word).
     The backend replays a saved session of the calling athlete as the draft, **without calling
     the model**:
     - `last_session`: the most recent session dated on or before today (of the named sport, if
       any); `yesterday`: the most recent session dated exactly yesterday (of the named sport, if
       any); `usual`: the most recent session of the named sport, else of the athlete's primary
       sport. "Most recent" = latest `session_date`, then the later-created session.
     - The draft copies `sport`, `duration_min`, `surface` and every activity (name, id, kind,
       quantities, intensity, side, confidence, source); an id the current knowledge base no
       longer has becomes null. Not copied: `notes`, `session_rpe` and activity `rpe` (how this
       session felt is new information). Each activity's `assumptions` is exactly
       `["Copied from your session on <YYYY-MM-DD>"]`; no `clarification`; `session_date` follows
       the usual precedence below.
     - Nothing to replay (no matching session) -> the `llm` path.
  2. `vocabulary`: the whole normalised text is one confirmed phrase (optionally followed by the
     answer to the quantity question it asked, `<phrase>\nClarification - <question>
     <answer>`): the draft maps it to the saved id **without calling the model**
     (`parser.service.parse_or_resolve`; docs/PARSER_CONTRACT.md "Vocabulary").
  3. `llm`: `parse_session` (one call, two on a validation retry). Confirmed phrases found in the
     text are a hard constraint in the prompt and enforced after validation (the saved mapping
     wins: "Mapped by your saved phrase '<phrase>'").
- **Recent matching activities** (AC3.2): the calling athlete's activities dated `today - 60 ..
  today` whose `canonical_id` is named by the text (a confirmed phrase found in it, or a 1-3
  word window that is a knowledge-base id, name or alias) or whose normalised `name_raw` (3+
  characters) equals a 1-3 word window of the text; newest first, at most 10. They go to the
  model as facts, so "same squats as last week but 5 kg heavier" becomes the earlier 5x5 at
  120 kg with `load_kg` 125 and an assumption naming the date used.
- `LLM_PROVIDER=anthropic` without a key, or a provider failure before any output ->
  `503 parser_unavailable`; no `parse_runs` row is written in that case. **The client is lazy
  (Phase 4):** without a key the dependency resolves to `UnavailableLLMClient`
  (`app/api/deps.py`), which fails only when a request actually reaches the model, so the
  `repeat` and `vocabulary` paths return `200` without a key and only `llm`-path text is a 503.
  The weekly narrator (`get_narrative_client`) still treats a missing key as "no narrator"
  (`unavailable`, never a 503).
- Every completed parse (success **or** failure) writes one `parse_runs` row with `input_text`,
  `model`, `prompt_version`, `kb_version`, `raw_output` (last attempt), `status`, `errors`,
  `latency_ms` (total), `attempts`. On the `vocabulary` / `repeat` paths: `model`
  `none:vocabulary` / `none:repeat`, `attempts` 0, `latency_ms` 0, `raw_output` and `errors`
  null, `status` success.
- `draft.session_date` is filled in this order: `request.session_date`, else the parser's value,
  else today in the athlete's timezone. It is never null in a successful response.
- `draft.clarification` (at most one question with 2..4 options) is for the review screen; it is
  never stored.

Response (`ParseResponse`). Exactly one of `draft` / `failure` is set, matching `status`.
`path` is always present (`llm` | `vocabulary` | `repeat`); `attempts` is 1 or 2 on `llm` and 0
on the other two (which are always `success`). Phase 4 adds `extras: SessionExtras | null`
(default `null`; section "Session extras" below): matches and weather context proposed from the
text beside the unchanged `draft`. The parser fills it on the `llm` path (prompt 1.2.0); it is
`null` on the `repeat` and `vocabulary` paths and on a failed parse:

```json
{
  "parse_run_id": "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
  "status": "success",
  "draft": {
    "sport": "tennis",
    "session_date": "2026-09-28",
    "duration_min": 90,
    "session_rpe": null,
    "surface": "clay",
    "activities": [
      {
        "name_raw": "side to side drills",
        "canonical_id": "tennis_side_to_side_drill",
        "kind": "sport_drill",
        "duration_min": 60,
        "sets": null, "reps": null, "load_kg": null, "count": null, "count_unit": null,
        "intensity": "high",
        "rpe": null,
        "side": null,
        "confidence": 0.7,
        "source": "reported",
        "assumptions": ["Assumed the drills filled most of the 90 minutes."]
      },
      {
        "name_raw": "squats",
        "canonical_id": "back_squat",
        "kind": "strength",
        "duration_min": null,
        "sets": 3, "reps": 8, "load_kg": 60, "count": null, "count_unit": null,
        "intensity": null, "rpe": null, "side": null,
        "confidence": 0.9,
        "source": "reported",
        "assumptions": []
      }
    ],
    "clarification": {
      "question": "How long were the side-to-side drills?",
      "options": ["About 30 min", "About 60 min", "The whole session"],
      "activity_index": 0,
      "reason": "Duration changes the estimate for this item substantially."
    },
    "overall_confidence": 0.75,
    "notes": null
  },
  "failure": null,
  "attempts": 1,
  "prompt_version": "1.2.0",
  "kb_version": "0.2.0",
  "path": "llm"
}
```

Failure example (`status: "failure"`, `attempts: 2`):

```json
{
  "parse_run_id": "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
  "status": "failure",
  "draft": null,
  "failure": {"raw_text": "{\"sport\": \"tennis\", \"activities\": []", "errors": ["activities: List should have at least 1 item"]},
  "attempts": 2,
  "prompt_version": "1.2.0",
  "kb_version": "0.2.0",
  "path": "llm"
}
```

`failure.raw_text` is the model's last raw output rendered as a string, for the "we couldn't
structure that" state. Like every AI text shown to an athlete it goes through
`app/safety/language.py`: if it trips a rule, the response carries `SAFE_FALLBACK` in its place,
while `parse_runs.raw_output` keeps the full output for parser review and `failure.errors` is
unchanged.

The frontend shows a "we couldn't structure that" state and keeps the athlete's text in the box;
it never blocks the athlete from editing and retrying.

### `POST /sessions` -> `201 SessionDetail`

Saves a confirmed (possibly edited) draft. Body: `SessionCreateRequest`:

```json
{
  "session": {
    "sport": "tennis",
    "session_date": "2026-09-28",
    "duration_min": 90,
    "session_rpe": 7,
    "surface": "clay",
    "activities": [
      {
        "name_raw": "side to side drills",
        "canonical_id": "tennis_side_to_side_drill",
        "kind": "sport_drill",
        "duration_min": 60,
        "intensity": "high",
        "confidence": 0.7,
        "source": "reported",
        "assumptions": ["Assumed the drills filled most of the 90 minutes."]
      },
      {
        "name_raw": "squats",
        "canonical_id": "back_squat",
        "kind": "strength",
        "sets": 3,
        "reps": 8,
        "load_kg": 60,
        "confidence": 0.9,
        "source": "reported",
        "assumptions": []
      }
    ],
    "clarification": null,
    "overall_confidence": 0.75,
    "notes": null
  },
  "original_text": "90 min on clay, mostly side to side drills, then 3x8 squats at 60kg",
  "parse_run_id": "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19"
}
```

(`ParsedSession` fields not sent take their defaults, e.g. `sets: null`, `side: null`.)

- `session` is a full `ParsedSession` (the frontend sends the edited draft; server re-validates).
- `original_text` 1..4000, stored on the session verbatim (stripped).
- `parse_run_id` is optional (manual entry without parsing is allowed). If given, it must belong
  to the calling athlete, else `404 parse_run_not_found`; it must be a successful parse (a run
  whose `status` is `failure` -> `422 parse_run_failed`); and **one parse run backs at most one
  session** (hardening H1): a second save with the same `parse_run_id` while a session
  references it -> `409 parse_run_already_used`, nothing stored, so the same training is never
  counted twice. The unique index `uq_sessions_parse_run_id` (migration 0015) enforces this for
  concurrent saves too (the losing request gets the same 409). Once that session is deleted,
  the (scrubbed) run is unreferenced and may back one new save. The client treats the 409 as
  "already saved" (the draft was saved by an earlier request). The `repeat` and `vocabulary`
  parse paths write a new run per request, and accepting a planned session saves with no
  `parse_run_id`, so none of them can collide.
- `session.session_date` null -> today in the athlete's timezone.
- `session.clarification` is ignored (not stored).
- `activity_distances` (optional, 2026-12-04): `[{"position": 0, "reported_distance_m": 8000}]`, the
  distance in metres entered by hand for activities of this session, by index in
  `session.activities`. Beside `session`, never inside it: `session` stays a `ParsedSession`.
  A position that is not an activity of the session, a repeated position, or a distance not in
  (0, 1,000,000] -> `422`. Stored in `activities.reported_distance_m`.
- Entered by hand, beside `session` and never inside it (2026-12-04, migration 0030; `session`
  stays a `ParsedSession` and the parser never fills these): `start_time` (`"HH:MM"`, the local
  time of day the session started; seconds are dropped, a value with a UTC offset or `Z` is a
  `422`), `effort_legs`, `effort_upper_body`, `effort_breathing` (each a number 0..10 or
  absent; the athlete's own record, used in no number) and `match_details`
  (`[{"position": 0, "format": "best_of_3", "games_played": 20, "doubles": false}]`: the format,
  games and singles or doubles of matches in `extras.matches`, by index; a position that is not
  a match of the request or is repeated -> `422`). `extras.matches[]` itself stays `MatchIn`
  and rejects these three keys. `rpe_rated_at` is never accepted from the client: the server
  sets it to the save time when `session.session_rpe` is not null. See "Session timing and
  context" under `GET /sessions/{id}`.
- AI estimates (2026-12-03, only under `AI_ESTIMATE_POLICY=unmatched` or `always`; "Load endpoints",
  "AI estimates"): saving may schedule an AI estimate for each activity the knowledge base does
  not know (under `always`, for every activity with a stated quantity). The response is not delayed and its shape is unchanged; the estimate runs after
  the response and the session's stored load estimate is then rewritten. The same holds for
  `PATCH /sessions/{id}/activities/{position}` and `PATCH /sessions/{id}`. Editing minutes,
  sets, reps, count or effort of an activity that already has a profile makes no new call:
  the engine recomputes from the stored profile. Exception under `always`: for an activity
  the knowledge base knows, a change of sets, reps or kilograms is a new description and a
  new estimate.
- `sessions.source` is `"reported"` for every Phase 1 session; each activity keeps its own `source`.
- Activities are stored in list order; `position` = list index (0-based).
- Phase 4: optional `extras` (`SessionExtras`, default null): `matches` (0..10 `MatchIn`, stored in
  list order with `position` = list index), `temperature_band`, `humidity_band`, `indoor`. A
  match `tournament_id` that is unknown or another athlete's -> `404 not_found` and nothing is
  saved. Absent or `null` extras save no matches and no weather. See "Session extras" below.

### `GET /sessions?limit=20&offset=0[&from=YYYY-MM-DD][&to=YYYY-MM-DD]` -> `200 SessionListResponse`

Own sessions only, ordered by `session_date` desc, then `created_at` desc.
`limit` 1..100 (default 20), `offset` >= 0 (default 0); out-of-range values -> FastAPI `422`.

Hardening H2: optional `from` / `to` (local `session_date`s, both inclusive) filter the list
before paging; `total` counts the filtered sessions. Either may be given alone (an open-ended
filter). With both, `to` must not be before `from` and the range may cover at most 366 days
(inclusive), else `422 invalid_range` ("... cover at most 366 days."); a malformed date is a
request-validation `422`. The workout-review picker asks for the days around a workout in one
request (e.g. `from=<day-1>&to=<day+1>&limit=100`).

Each item has `wearable_linked` (bool, hardening H2): true when an imported wearable workout is
linked to the session or the session was added from one (`wearable_workouts.linked_session_id`
or `created_session_id`); `SessionDetail` carries it too. No workout data (heart rate,
distance) is included.

```json
{
  "items": [
    {
      "id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
      "session_date": "2026-09-28",
      "sport": "tennis",
      "duration_min": 90,
      "session_rpe": null,
      "surface": "clay",
      "activity_count": 2,
      "match_count": 0,
      "overall_confidence": 0.75,
      "source": "reported",
      "created_at": "2026-09-28T10:03:00Z",
      "wearable_linked": false
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### `GET /sessions/{id}` -> `200 SessionDetail`

`SessionDetail` = `SessionSummary` + `notes`, `original_text`, `parse_run_id`, `activities`
(`ActivityOut[]`, ordered by `position`), `corrections` (`CorrectionOut[]`), `updated_at`, and
(Phase 4) `matches` (`MatchOut[]`, ordered by `position`), `temperature_band`, `humidity_band`,
`indoor` (all nullable). `SessionSummary` (list items) gains `match_count` (Phase 4).
Another athlete's id, or an unknown id -> `404 not_found`.

`corrections` holds activity-level rows (from `PATCH /sessions/{id}/activities/{position}`;
`activity_id` and `activity_position` set) and session-level rows (from `PATCH /sessions/{id}`;
`activity_id` and `activity_position` both `null`) together. `session_id` is always set. Order:
oldest first, newest last; rows written by one PATCH share a `created_at` and are ordered by the
field's position in `ParsedActivity` for activity rows (e.g. `sets`, `reps`, `load_kg`), then by
the session field order (`session_rpe`, `duration_min`, `surface`, `notes`, `temperature_band`,
`humidity_band`, `indoor`) for session rows, so
activity rows precede session rows that share a timestamp.

```json
{
  "id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
  "session_date": "2026-09-28",
  "sport": "tennis",
  "duration_min": 90,
  "session_rpe": null,
  "surface": "clay",
  "activity_count": 2,
  "overall_confidence": 0.75,
  "source": "reported",
  "created_at": "2026-09-28T10:03:00Z",
  "wearable_linked": false,
  "updated_at": "2026-09-28T10:05:00Z",
  "notes": null,
  "original_text": "90 min on clay, mostly side to side drills, then 3x8 squats at 60kg",
  "parse_run_id": "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
  "activities": [
    {
      "id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
      "position": 0,
      "name_raw": "side to side drills",
      "canonical_id": "tennis_side_to_side_drill",
      "kind": "sport_drill",
      "duration_min": 60,
      "sets": null, "reps": null, "load_kg": null, "count": null, "count_unit": null,
      "intensity": "high",
      "rpe": 7.5,
      "side": null,
      "confidence": 0.7,
      "source": "reported",
      "assumptions": ["Assumed the drills filled most of the 90 minutes."]
    }
  ],
  "corrections": [
    {
      "id": "c3d4e5f6-a7b8-4c9d-8e0f-1a2b3c4d5e6f",
      "session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
      "activity_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
      "activity_position": 0,
      "field": "rpe",
      "before": null,
      "after": 7.5,
      "created_at": "2026-09-28T10:05:00Z"
    },
    {
      "id": "d4e5f6a7-b8c9-4d0e-9f1a-2b3c4d5e6f70",
      "session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
      "activity_id": null,
      "activity_position": null,
      "field": "surface",
      "before": "hard",
      "after": "clay",
      "created_at": "2026-09-28T10:05:00Z"
    }
  ]
}
```

#### Session timing and context (2026-12-04, migration 0030)

`SessionDetail` (the owner's view only; `SessionSummary` list items are unchanged) also carries
five stored fields and four derived ones. All nine are always present and null when unknown.

```json
{
  "start_time": "07:15:00",
  "rpe_rated_at": "2026-11-10T09:00:00Z",
  "effort_legs": 7.0,
  "effort_upper_body": 4.5,
  "effort_breathing": null,
  "hours_since_previous_session": 12.3,
  "rating_delay_hours": 0.8,
  "rating_recalled": false,
  "avg_hr_pct_of_max": 76
}
```

| Field | Type | Meaning |
|---|---|---|
| `start_time` | `"HH:MM:SS"` or null | Stored. Local time of day the session started: the athlete's wall clock on `session_date`. Entered by hand, kept to the minute. |
| `rpe_rated_at` | UTC timestamp or null | Stored, set by the server only: the time `session_rpe` was given (on `POST /sessions`, on adding a session from a wearable workout with a rating) or last changed (`PATCH /sessions/{id}` with a different `session_rpe`). Null when the session has no rating, and for ratings stored before migration 0030 (the time is not known and is not made up). |
| `effort_legs`, `effort_upper_body`, `effort_breathing` | number 0..10 or null | Stored. The athlete's own optional ratings of how hard the session was for each part. For the athlete's own record: never an input to any load number, estimate, insight or report, and never shared. |
| `hours_since_previous_session` | number >= 0 or null | Derived. Hours from the end of the previous session (its `start_time` plus its `duration_min`) to this session's `start_time`, in real elapsed time in the athlete's timezone, one decimal (half up). |
| `rating_delay_hours` | number >= 0 or null | Derived. Hours from this session's end (`start_time` plus `duration_min`) to `rpe_rated_at`, one decimal (half up); `0` when the rating was given before the logged end. Null without a rating time, a start time or a duration. |
| `rating_recalled` | boolean or null | Derived. `true` when the rating was given more than 24 hours after the session ended (exactly 24 hours is `false`). |
| `avg_hr_pct_of_max` | integer >= 0 or null | Derived. The average heart rate of the wearable workout linked to (or the origin of) this session, as a whole percent (half up) of the athlete's own `max_heart_rate`. Null without a linked workout with an average heart rate, or without an entered maximum. |

Rules for the derived fields (computed at read by `app/services/session_context.py`, stored
nowhere, each a description and never an input to a load number):

- **Previous session.** This session needs a `start_time`. Among the athlete's other sessions on
  the same `session_date`, those with an earlier `start_time` are candidates; when there is
  none, the sessions of the latest earlier date are. The candidate with the latest `start_time`
  is the previous session. When a session whose order matters has no `start_time` (another
  session on the same date, or any session on that earlier date), the order is not known and
  the field is null. It is also null when the previous session has no `duration_min` (its end
  is not known) or had not ended when this one started. Only this session's `duration_min` is
  not needed. Another athlete's sessions are never considered.
- **Recall without a known end.** When the session has no `start_time` or no `duration_min`,
  `rating_delay_hours` is null and `rating_recalled` says only what is certain, taking the
  session to lie within its `session_date` in the athlete's timezone: `false` when rated before
  the end of that date, `true` when rated on or after the start of the second day after it,
  null in between. Null whenever `rpe_rated_at` is null.
- **Heart rate.** `avg_hr_pct_of_max = round(avg_hr / max_heart_rate x 100)`. It is not capped:
  a value above 100 means the entered maximum is lower than the device's average. No zone,
  band or threshold is derived from it. It is wearable-derived: it exists only on the owner's
  `SessionDetail` and is never part of a shared payload, a digest, a report or Ask Zamor.

### `PATCH /sessions/{id}/activities/{position}` -> `200 SessionDetail`

Corrects one activity. Body: `ActivityPatch`: any subset of the `ParsedActivity` fields
(`name_raw, canonical_id, kind, duration_min, sets, reps, load_kg, count, count_unit, intensity,
rpe, side, confidence, source, assumptions`) and, from 2026-12-04, `reported_distance_m`, at least one;
unknown keys -> `422`.

`reported_distance_m` (metres, above 0 and at most 1,000,000; explicit `null` clears it) is the one
field that is **not** a `ParsedActivity` field: it is entered by hand, the parser never fills
it, and it is not part of any load estimate. It is returned on every `ActivityOut`
(`activities[].reported_distance_m`, null when not entered), written as its own `corrections` row
(`field: "reported_distance_m"`, after the `ParsedActivity` fields of the same PATCH) and summed into
the running-distance counts of `GET /load/weekly` `sites`.

```json
{"rpe": 7.5, "duration_min": 45}
```

Semantics:
- Only keys present in the body are applied (`model_fields_set`). An absent key leaves the stored
  value untouched; an explicit `null` clears it (e.g. `{"sets": null, "reps": null}`).
- The merged activity is re-validated through `ParsedActivity` (sets/reps together,
  count/count_unit together, `load_kg` needs sets/reps, strength needs sets+reps or a duration).
  Failure -> `422 invalid_activity` with the validation message; nothing is stored.
- For every applied field whose value differs from the stored value, one `corrections` row is
  inserted (`field`, `before`, `after` as JSON values; `null` is a valid before/after; `session_id`
  and `activity_id` set), in `ParsedActivity` field order and all with the same `created_at`.
  Sending the same value as stored writes no row.
- `activity_count` is unchanged; `sessions.updated_at` is bumped.
- `position` out of range, or session not owned -> `404 not_found`.
- Corrections are append-only: there is no endpoint to edit or delete a correction.

### `PATCH /sessions/{id}` -> `200 SessionDetail`

Corrects the session-level fields. Body: `SessionPatch`: any subset of `session_rpe` (0..10),
`duration_min` (> 0, <= 600), `surface` (`Surface` enum), `notes` (<= 2000 chars) and (Phase 4)
the weather context `temperature_band` (`cool|mild|warm|hot`), `humidity_band`
(`low|moderate|high`) and `indoor` (boolean), at least one; unknown keys, including `sport`,
`session_date`, `activities`, `matches` and `original_text`, -> `422`.

```json
{"session_rpe": 7.5, "duration_min": 80}
```

Semantics:
- Only keys present in the body are applied (`model_fields_set`). An absent key leaves the stored
  value untouched; an explicit `null` clears it (every patchable field is nullable on a session,
  e.g. `{"surface": null, "notes": null}`).
- Each field has its `ParsedSession` constraints; a violation is a request-validation `422` and
  nothing is stored. There is no cross-field rule at session level, so `invalid_activity` is
  never raised here.
- For every applied field whose value differs from the stored value, one `corrections` row is
  inserted with `activity_id: null` and `activity_position: null` (`field`, `before`, `after` as
  JSON values; enums as their string; `null` is a valid before/after), in session field order
  (`session_rpe`, `duration_min`, `surface`, `notes`, `temperature_band`, `humidity_band`,
  `indoor`) and all with the same `created_at`.
  Sending the same value as stored writes no row.
- 2026-12-04 (migration 0030): `SessionPatch` also takes `start_time` (`"HH:MM"`, no UTC
  offset) and `effort_legs`, `effort_upper_body`, `effort_breathing` (0..10), each nullable and
  cleared by an explicit `null`. Each change writes a `corrections` row like the fields above,
  after them and in this order (`start_time` as `"HH:MM:SS"`). When `session_rpe` changes, the
  server also sets `rpe_rated_at` to the time of the request (null when the rating is cleared);
  sending the stored rating, or any other field, leaves it alone. `rpe_rated_at` and the
  derived fields are never accepted in the body (`422`). None of these changes any load number.
- Activities are untouched and `activity_count` is unchanged; `sessions.updated_at` is bumped
  even when nothing changed.
- Session not owned or unknown -> `404 not_found`. Corrections are append-only.
- After this write (and after `POST /sessions` and the activity PATCH) the session's load
  estimate is recomputed and stored through the `on_session_changed` hook in
  `app/services/sessions.py` ("Load endpoints" below); the response shape of this endpoint does
  not change and still carries no load number.

Response: the full `SessionDetail`. After `{"session_rpe": 7.5}` on a session that had none:

```json
{
  "id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
  "session_date": "2026-09-28",
  "sport": "tennis",
  "duration_min": 90,
  "session_rpe": 7.5,
  "surface": "clay",
  "activity_count": 2,
  "overall_confidence": 0.75,
  "source": "reported",
  "created_at": "2026-09-28T10:03:00Z",
  "updated_at": "2026-10-09T09:12:00Z",
  "notes": null,
  "original_text": "90 min on clay, mostly side to side drills, then 3x8 squats at 60kg",
  "parse_run_id": "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
  "activities": ["... unchanged ActivityOut rows ..."],
  "corrections": [
    {
      "id": "d4e5f6a7-b8c9-4d0e-9f1a-2b3c4d5e6f70",
      "session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
      "activity_id": null,
      "activity_position": null,
      "field": "session_rpe",
      "before": null,
      "after": 7.5,
      "created_at": "2026-10-09T09:12:00Z"
    }
  ]
}
```

### `DELETE /sessions/{id}` -> `204`

Hard-deletes the session, its activities, its matches (Phase 4) and every correction of the
session (activity-level and session-level). The session's own `parse_runs` row (if any; no other
session can reference it, see `POST /sessions`) is **scrubbed**, not deleted: `input_text`,
`raw_output`, `errors` -> null, `scrubbed_at` set; `model`, `prompt_version`, `kb_version`,
`status`, `latency_ms`, `attempts` are kept for parser-quality metrics. Test proves the athlete's
text is gone. Unknown or not-owned -> `404`. Parse runs no session references are scrubbed by the
daily job after 30 days instead (docs/DATA_MODEL.md "Retention windows").

## Load endpoints (Phase 2)

All require auth (`401 not_authenticated` otherwise) and operate strictly on the calling
athlete's rows; another athlete's session is `404`, never `403`. Request/response models are in
`backend/app/schemas/load.py`; the math is in `backend/app/load_engine/` and documented in
docs/LOAD_MODEL.md.

Rules that hold for every number these endpoints return:
- **Every number is an estimate in arbitrary units (AU)**, a relative descriptor of training
  exposure. It is not a force, a tissue stress or a medical measurement, and **none of these
  values is an injury-risk indicator**; no acute:chronic ratio is produced
  (docs/LOAD_MODEL.md section 2). The UI shows each one as "Estimated", with its unit and a
  confidence (AC2.4); the responses carry `unit: "AU"`, `label: "Estimated"` and a `confidence`
  for that purpose. Every stored estimate also carries a `source` (`LoadEstimate.source`: the
  least certain source among the session's inputs, `reported < wearable < video <
  ai_estimated`), so a per-session number is never shown without both its confidence and where
  its inputs came from.
- **Every number is computed by the engine; a model's number is never stored.** Estimates are
  a pure function of the stored session, the knowledge base (`kb_version`) and the
  deterministic engine (`engine_version`): the same session and versions always give
  byte-identical JSON (AC2.1). The parse call returns no load number. `AI_ESTIMATE_POLICY`
  is `off`, `unmatched` or `always`. With `off` (the default) nothing else is involved. With
  `always` (2026-12-04) an activity the knowledge base knows may in addition have each of its
  levels moved by at most one by a stored AI profile (`activity_factors[].ai_adjustment`).
  With `unmatched` or `always`, an
  activity the knowledge base does not know may be estimated from a stored AI profile
  (involvement levels checked and combined by the program, ADR 0003, docs/LOAD_MODEL.md
  section 14); the stored profile is then one more input of that pure function, and the engine
  still computes every value. See "AI estimates" below.
- **Stored per session, recomputed on every write.** `POST /sessions`,
  `PATCH /sessions/{id}/activities/{position}` and `PATCH /sessions/{id}` each replace the
  session's single `load_estimates` row after they commit (`on_session_changed`). If that
  recomputation fails, the write still succeeds (`201` / `200`): the estimate is deferred, the
  previous row (if any) is dropped so an estimate of the pre-write session is never served, and
  the next read computes it (lazy computation below). `DELETE /sessions/{id}` removes it with
  the session.
- **Lazy computation.** A session saved before Phase 2 (or whose write-time computation was
  skipped or failed) has no row until it is first read: `GET /load/weekly` and
  `GET /load/sessions/{id}` compute and store the missing row before answering;
  `POST /load/recompute` fills every gap.
- **Stale, never silently reinterpreted.** A stored row whose `kb_version` or `engine_version`
  differs from the current ones is **stale**. Reads use it as stored and say so
  (`LoadEstimate.stale`, `WeeklySummary.stale_estimates`); the response's top-level
  `kb_version` / `engine_version` are always the *current* ones, the estimate's own fields are
  the ones it was computed with. Only `POST /load/recompute` replaces stale rows. A row with AI
  parts (`LoadEstimate.estimator_version` not null) is also stale when the AI estimator's
  rulebook, prompt or schema version changed, or when `AI_ESTIMATE_POLICY` was switched off
  (docs/LOAD_MODEL.md section 14.9).
- **AI estimates (2026-12-03, ADR 0003; off by default).** Under
  `AI_ESTIMATE_POLICY=unmatched` or `always`, an activity with reason `no_match` or `unknown_id` and a
  stated quantity (minutes, sets x reps or a count) may get a regional estimate from a stored
  AI profile. No model call is ever made inside a request (decision D6). A session write
  (`POST /sessions`, both PATCHes, the import actions `link`, `unlink` and `add`, and
  `POST /planning/proposals/{id}/accept`) and
  `POST /load/recompute` only **schedule** a missing estimate; the response is sent with the
  activity listed as unmapped with `ai_state: "pending"`. The estimate runs after the response,
  and the athlete's sessions that describe the activity the same way are then recomputed, so a
  later read shows it under `regional.ai_estimates[]` with `provenance: "ai"` contributions.
  There is no push: a client that shows `pending` reads again later. Reads never schedule; a
  read of a session nobody has scheduled yet shows `ai_reason_code: "not_requested"`, or
  `"daily_cap"` when the athlete's cap would not allow scheduling now. Estimates are capped
  per athlete and UTC day (`ai_reason_code: "daily_cap"`). When a call or a check
  fails, the activity stays unmapped and adds nothing to any region. The values are relative
  estimates in AU from a method that is not validated; every one carries a confidence, and the
  activity's `source` is `ai_estimated`. `LoadEstimate.source` is `ai_estimated` (the least
  certain value in the order above) when the session has an AI-estimated activity or, under
  `always`, a table activity whose `ai_adjustment` moved at least one level; a profile that
  confirms the table leaves the source unchanged. The weekly `source` follows.
  **Policy `always` (2026-12-04, docs/LOAD_MODEL.md section 14.16):** an activity the knowledge
  base knows is scheduled and run the same way. It stays a table activity in every response
  (`estimate_state: "table"`, `provenance: "table"`, never in `unmapped[]` or
  `ai_estimates[]`, no `ai_state`); a stored profile is applied through
  `activity_factors[].ai_adjustment`, and while there is none (pending, failed, deferred by
  the cap) `ai_adjustment` is null and the numbers are the table's alone. **Every field this adds is additive with a
  default** (empty list, 0, null or `"table"`), so existing clients and rows stored earlier
  are unaffected; with the policy off the new fields keep those defaults, except
  `activities[].estimate_state` on `GET /load/sessions/{id}`, which is always set.
- **Unmapped activities are returned, never dropped** (AC2.6): an activity with no
  `canonical_id`, an id the current knowledge base does not know, or no quantity for the KB
  entry's base unit is listed with a human `reason` and a stable `reason_code` (`no_match`,
  `unknown_id`, `missing_quantity`), plus, under `AI_ESTIMATE_POLICY=unmatched` or `always`, `ai_state`
  and `ai_reason_code` (below); `GET /kb/activities` feeds the "help us understand this
  drill" picker, whose choice is saved as a `canonical_id` correction through the activity
  PATCH, which recomputes.
- **Engine 0.3.0 deploy note (Phase 4).** Every stored row computed by an engine 0.2.x is
  stale after the 0.3.0 deploy (and every row computed against KB 0.1.x is stale after KB
  0.2.0); reads serve it as stored with `stale: true` and `serve_count: 0`, and
  `POST /load/recompute` brings it to 0.3.0. Recomputation changes numbers for tennis
  activities in sessions on `clay`, `grass` or `carpet` (surface modifier on `impact` and
  `deceleration`, docs/LOAD_MODEL.md section 7) and fills `serve_count`,
  `surface`/`surface_multipliers`/`dominant_side_share` in the factors; sessions without a
  surface or on `hard`/`indoor_hard`/`other` recompute to the same exposure numbers under the
  same KB.
- **Engine 0.3.1 (Phase 4 review fixes).** Output shape only: `surface_adjusted` on
  `RegionSummary` and `WeeklySummary` (see `GET /load/weekly`) and the engine's `window_load`
  helper used by the tournament brief. No formula changed; a 0.3.0 row is stale after the deploy
  (engine version differs) and recomputes to identical numbers.
- **Engine 0.3.2 (Phase 5 T0).** `RegionSummary.by_load_type_change_vs_previous_week_pct`
  (per-load-type "vs last week", same null rules as the region delta); a logged week whose
  session-RPE total is 0 is excluded from the week-level 4-week baseline (docs/LOAD_MODEL.md
  section 6.7); `LoadEstimate.session_rpe_confidence`; the literature-informed surface table
  (clay and grass `deceleration` 1.0, carpet `impact` 1.0). `session_rpe_confidence` is not a
  stored column: every `LoadEstimate` (stored or fresh, stale or not) computes it at read from
  the session (the parse `overall_confidence` when duration and session RPE are both present,
  else null). A 0.3.1 row is stale after the deploy; recompute changes numbers only for
  clay/grass deceleration and carpet impact exposures.
- **Logging:** ids, counts and versions only (session id, athlete id, `kb_version`,
  `engine_version`, numbers of mapped/unmapped/stale/recomputed rows); never activity names,
  notes or assumptions.

### `GET /load/weekly?start=YYYY-MM-DD` -> `200 WeeklySummary`

`start` is required (missing or malformed -> `422`); the week is `start .. start+6`. `start`
must lie in `0001-01-29 .. 9999-12-25` (so that `start+6` and the baseline windows back to
`start-28` stay inside the `date` type); any other value is a request-validation `422` on
`["query", "start"]`. The frontend defaults it to the Monday of the current week in the
athlete's timezone. The response is `WeeklySummary` (docs/LOAD_MODEL.md section 6, also referred
to as `WeeklyLoadResponse`).

Inputs: the athlete's sessions dated inside the week are the week; **every** session of the
athlete dated before `start` is the history, which feeds only `ewma_7` / `ewma_28` and the
change descriptors. Missing rows are computed first (one commit); stale rows are used as stored
and counted.

History window (hardening H3): the longest lookback of everything except the EWMA is 28 days
(`COMPARISON_WEEKS` x 7: the previous-week and 4-week-average deltas of the total, regions,
load types and serves, docs/LOAD_MODEL.md 6.7, 6.9, 9.2). The EWMA (section 6.6) is seeded at
the athlete's earliest logged day, so it has no finite lookback: truncating history would change
`ewma_7` / `ewma_28`. The service therefore reads sessions dated `start - 35 .. start + 6` in full
(28 days plus one week of margin, `FULL_HISTORY_DAYS`; clamped at `date.min`) and older sessions
as scalars only (id, date, sport and the stored row's `session_rpe_load`, versions, confidence
and source; no activities, no exposure JSON), passed to the engine with empty exposures. The
output is identical to the unbounded read (property test `tests/test_load_weekly_window.py`).
The same applies to every caller of the weekly summary (weekly report, Ask Zamor facts, shared
reads, coach digest). A truly bounded read would need an engine change (e.g. an EWMA warm-up
window), which is a load-model decision.

```json
{
  "start": "2026-10-05",
  "end": "2026-10-11",
  "days": [
    {"date": "2026-10-05", "session_rpe_load": 960.0, "sessions": 1, "logged": true},
    {"date": "2026-10-06", "session_rpe_load": 0.0, "sessions": 0, "logged": false},
    {"date": "2026-10-07", "session_rpe_load": 0.0, "sessions": 0, "logged": false},
    {"date": "2026-10-08", "session_rpe_load": 300.0, "sessions": 1, "logged": true},
    {"date": "2026-10-09", "session_rpe_load": 0.0, "sessions": 0, "logged": false},
    {"date": "2026-10-10", "session_rpe_load": 0.0, "sessions": 0, "logged": false},
    {"date": "2026-10-11", "session_rpe_load": 0.0, "sessions": 0, "logged": false}
  ],
  "total_session_rpe_load": 1260.0,
  "days_logged": 2,
  "completeness": 0.2857142857142857,
  "monotony": 0.5375787,
  "strain": 677.3491,
  "ewma_7": 202.5,
  "ewma_28": 641.96,
  "change_vs_previous_week_pct": null,
  "change_vs_4_week_average_pct": null,
  "sport_mix": [{"sport": "tennis", "session_rpe_load": 1260.0, "pct": 100.0}],
  "regions": [
    {
      "region_id": "quadriceps",
      "name": "Quadriceps",
      "total": 41.34,
      "confidence": 0.6,
      "change_vs_previous_week_pct": null,
      "change_vs_4_week_average_pct": null,
      "by_load_type": {"deceleration": 23.14, "muscular": 18.2},
      "by_load_type_change_vs_previous_week_pct": {"deceleration": null, "muscular": null},
      "top_contributors": [
        {"canonical_id": "tennis_side_to_side_drill", "name": "Side-to-side groundstroke drill", "value": 30.42, "pct": 73.58, "sessions": 2},
        {"canonical_id": "tennis_footwork_drill", "name": "Tennis footwork drill", "value": 10.92, "pct": 26.42, "sessions": 1}
      ],
      "sessions": 2,
      "by_day": [
        {"date": "2026-10-05", "total": 15.21},
        {"date": "2026-10-06", "total": 0.0},
        {"date": "2026-10-07", "total": 0.0},
        {"date": "2026-10-08", "total": 26.13},
        {"date": "2026-10-09", "total": 0.0},
        {"date": "2026-10-10", "total": 0.0},
        {"date": "2026-10-11", "total": 0.0}
      ],
      "side_split": null,
      "surface_adjusted": true
    },
    {
      "region_id": "shoulder",
      "name": "Shoulder",
      "total": 48.0,
      "confidence": 0.6,
      "change_vs_previous_week_pct": null,
      "change_vs_4_week_average_pct": null,
      "by_load_type": {"joint": 12.0, "muscular": 12.0, "repetition": 15.0, "tendon": 9.0},
      "by_load_type_change_vs_previous_week_pct": {"joint": null, "muscular": null, "repetition": null, "tendon": null},
      "top_contributors": [
        {"canonical_id": "tennis_serve_practice", "name": "Serve practice", "value": 48.0, "pct": 100.0, "sessions": 1}
      ],
      "sessions": 1,
      "by_day": [
        {"date": "2026-10-05", "total": 48.0},
        {"date": "2026-10-06", "total": 0.0},
        {"date": "2026-10-07", "total": 0.0},
        {"date": "2026-10-08", "total": 0.0},
        {"date": "2026-10-09", "total": 0.0},
        {"date": "2026-10-10", "total": 0.0},
        {"date": "2026-10-11", "total": 0.0}
      ],
      "side_split": {"dominant_side": "right", "dominant": 43.2, "non_dominant": 4.8, "unsplit": 0.0, "dominant_pct": 90.0, "confidence": 0.6, "unit": "AU", "label": "Estimated"},
      "surface_adjusted": false
    },
    {
      "region_id": "hamstrings",
      "name": "Hamstrings",
      "total": 0.0,
      "confidence": null,
      "change_vs_previous_week_pct": -100.0,
      "change_vs_4_week_average_pct": -100.0,
      "by_load_type": {},
      "by_load_type_change_vs_previous_week_pct": {"muscular": -100.0},
      "top_contributors": [],
      "sessions": 0,
      "by_day": [
        {"date": "2026-10-05", "total": 0.0},
        {"date": "2026-10-06", "total": 0.0},
        {"date": "2026-10-07", "total": 0.0},
        {"date": "2026-10-08", "total": 0.0},
        {"date": "2026-10-09", "total": 0.0},
        {"date": "2026-10-10", "total": 0.0},
        {"date": "2026-10-11", "total": 0.0}
      ],
      "side_split": null,
      "surface_adjusted": false
    }
  ],
  "sessions": [
    {"session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58", "session_date": "2026-10-05", "sport": "tennis", "session_rpe_load": 960.0, "confidence": 0.6, "source": "reported", "stale": false, "unmapped": 1, "canonical_ids": ["tennis_footwork_drill", "tennis_side_to_side_drill"]},
    {"session_id": "9b2e6c41-5d7a-4f80-b3c2-1e4d5f6a7b89", "session_date": "2026-10-08", "sport": "tennis", "session_rpe_load": 300.0, "confidence": 0.6, "source": "reported", "stale": false, "unmapped": 0, "canonical_ids": ["tennis_serve_practice", "tennis_side_to_side_drill"]}
  ],
  "unmapped": [
    {
      "session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
      "session_date": "2026-10-05",
      "activity_position": 1,
      "name_raw": "mystery shadow drill",
      "reason": "no confident knowledge-base match",
      "reason_code": "no_match"
    }
  ],
  "stale_estimates": 0,
  "kb_version": "0.2.0",
  "engine_version": "0.3.2",
  "unit": "AU",
  "label": "Estimated",
  "confidence": 0.6,
  "source": "reported",
  "serves": {
    "total": 140,
    "by_day": [
      {"date": "2026-10-05", "total": 100},
      {"date": "2026-10-06", "total": 0},
      {"date": "2026-10-07", "total": 0},
      {"date": "2026-10-08", "total": 40},
      {"date": "2026-10-09", "total": 0},
      {"date": "2026-10-10", "total": 0},
      {"date": "2026-10-11", "total": 0}
    ],
    "sessions": 2,
    "change_vs_previous_week_pct": 100.0,
    "change_vs_4_week_average_pct": 300.0,
    "confidence": 0.7142857142857143,
    "source": "reported",
    "unit": "serves",
    "label": "Reported"
  },
  "surface_adjusted": true,
  "previous_week": {
    "start": "2026-09-28",
    "end": "2026-10-04",
    "logged": true,
    "total_session_rpe_load": 630.0,
    "days_logged": 1,
    "sessions": 1,
    "regions": [
      {"region_id": "quadriceps", "name": "Quadriceps", "total": 20.7, "by_load_type": {"deceleration": 12.1, "impact": 8.6}}
    ],
    "confidence": 0.6,
    "source": "reported",
    "unit": "AU",
    "label": "Estimated"
  },
  "regional_reference": {
    "weeks": 1,
    "region": 20.7,
    "region_day": 12.4,
    "whole_body": 31.0,
    "by_load_type": {"deceleration": 12.1, "impact": 8.6},
    "whole_body_by_load_type": {"metabolic": 31.0}
  },
  "structures": [
    {"structure_id": "vastus_lateralis", "region_id": "quadriceps", "value": 7.9, "share_of_region": 0.38, "confidence": 0.3, "source": "reported"},
    {"structure_id": "rectus_femoris", "region_id": "quadriceps", "value": 5.0, "share_of_region": 0.24, "confidence": 0.3, "source": "reported"}
  ],
  "structure_reference": {"weeks": 1, "structure": 7.9},
  "sessions_without_load": 0,
  "four_week_baseline_weeks": 1,
  "four_week_logged_weeks": 1,
  "first_session_date": "2026-09-30"
}
```

(Numbers abbreviated and illustrative; the API does not round. `regions` is cut to three
entries here: a lower-limb region (surface-adjusted: the 10-05 session was on clay), an
upper-limb region with a split for a right-handed athlete, and a region that dropped to zero.)

Field semantics (all AU unless stated; full definitions in docs/LOAD_MODEL.md section 6):
- `days[7]`: per day, the sum of the day's session-RPE loads (`duration_min x session_rpe`; a
  session missing either contributes 0 but still counts in `sessions`), `logged = sessions > 0`.
- `total_session_rpe_load` = sum of the 7 days; `days_logged`; `completeness = days_logged / 7`
  (unrounded). Missing days are reported, not imputed: they count as 0 AU everywhere (AC2.3).
- `monotony` (mean / population SD of the 7 daily totals) is **null when the SD is 0** (every
  day equal, including an empty week); `strain` (total x monotony) is then null too.
- `ewma_7` / `ewma_28`: the 7-day and 28-day weighted daily averages at `end`
  (docs/LOAD_MODEL.md section 6.6). **Changed meaning in engine 0.8.0:** the average advances
  only on fed days. A day with a session-RPE load feeds that load; a rest day feeds 0; a day
  not logged is skipped; a logged day whose sessions all lack a load (no duration or effort)
  is skipped; a day after today is never fed. A skipped day leaves the average where it was,
  so it no longer decays across a gap in logging. Until 0.8.0 every day without a session
  counted as 0, so the same history now gives different (usually higher) values. Null when no
  day was fed. The same number in every view (own, shared, reports).
- `ewma_settling_days` (42) and `ewma_days_fed` (engine 0.8.0): how many fed days the client
  waits before it stops calling the averages still settling, and how many days were fed up to
  `end`. The counts `coverage.ewma_7_days_not_logged` / `ewma_28_days_not_logged` are kept.
- `change_vs_previous_week_pct` / `change_vs_4_week_average_pct`: descriptors
  ("this week vs your 4-week average"), null when the baseline has no logged week or is 0.
  Never a ratio labelled as risk.
- `sport_mix[]`: per sport, load and share of the weekly total (shares sum to 100); empty when
  the total is 0.
- `regions[]`: every body region with a positive exposure this week, plus (engine 0.3.0) every
  region with a positive total in the previous week (`start-7..start-1`) and none this week,
  sorted by `total` desc then id (zero-total regions last, by id): `total`, `confidence` (value-weighted), `by_load_type{}` and `top_contributors[]` (one per
  knowledge-base activity: `value`, `pct` of the region total, `sessions` it appeared in;
  **all** contributors, sorted by value desc then id, the UI truncates). Each contributor
  carries `provenance` (2026-12-03, additive, default `"table"`): `"table"` for a
  knowledge-base activity, `"ai"` for an activity estimated from a stored AI profile. An
  `"ai"` contributor's `canonical_id` is an opaque `ai:<hex>` reference (never a
  knowledge-base id, never the athlete's words) and its `name` is the fixed text "Activity
  estimated by AI". `sum(by_load_type) =
  sum(contributor values) = total` and the `pct`s sum to 100 +- float noise (AC2.2).
  `by_day[7]` (engine 0.2.3, docs/LOAD_MODEL.md section 6.12): the region's total on each day
  of the week (`date`, `total`), exactly 7 entries in the same order and with the same dates as
  `days[]`; `0.0` on a day without sessions or without exposure in that region, so
  `sum(by_day[].total) = total`. Stale rows contribute as stored. The UI builds the week
  heatmap from one summary and the 28-day region chart from four consecutive weeks.
  `change_vs_previous_week_pct` / `change_vs_4_week_average_pct` (engine 0.2.4,
  docs/LOAD_MODEL.md section 6.9): the week-level descriptors applied to this region's weekly
  totals, `(total - previous) / previous x 100`. `previous` is the region's total over
  `start-7..start-1`, resp. the mean of its totals over the 4 weeks before `start` that have at
  least one logged day (a logged week without this region counts 0; weeks without any session
  are excluded, as for the week-level field). Null when no baseline week is logged or the
  baseline is 0 (for example a region first loaded this week). Descriptors only, never a ratio
  labelled as risk. One summary now carries "vs last week" and "vs your 4-week average" per
  region; the UI needs no second weekly fetch for deltas.
  **Regions that dropped to zero** (engine 0.3.0, docs/LOAD_MODEL.md section 6.9): `total =
  0.0`, `by_load_type = {}`, `top_contributors = []`, `sessions = 0` (`RegionSummary.sessions`
  is `>= 0`, it was `>= 1` before 0.3.0), seven `0.0` `by_day` entries, `confidence = null`,
  `side_split = null`, and both deltas `-100.0`. Only the previous week triggers a listing.
  Copy says the region "had no logged load this week", never "recovered" or "rested".
  `by_load_type_change_vs_previous_week_pct` (engine 0.3.2, docs/LOAD_MODEL.md section 6.9):
  `load_type -> change_pct(this week, previous week)` for every load type present in the region
  this week or last week (absent side counts 0), keys sorted; null for every key when the previous
  week has no logged day, null for a load type first loaded this week, -100.0 for one that
  dropped to zero (a region that dropped to zero lists last week's load types at -100.0). Lets a
  load-type filter on Body show "vs last week". No 4-week variant. Descriptors only.
  `side_split` (engine 0.3.0, docs/LOAD_MODEL.md section 8): for the upper-limb regions
  `shoulder`, `upper_arm`, `elbow`, `forearm_wrist` and `hand` only (`upper_arm` and `hand`
  from engine 0.5.1), a `SideSplit` `{dominant_side, dominant, non_dominant, unsplit,
  dominant_pct, confidence, unit: "AU", label: "Estimated"}` over the week's contributions:
  `dominant + non_dominant + unsplit = total`, `dominant_pct = dominant / (dominant +
  non_dominant) x 100` (the split part only; `unsplit` is exposure from activities without a
  `dominant_side_share`, e.g. strength work), `confidence` value-weighted over the split
  contributions. Null when the athlete has no `handedness` (set at signup or through
  `PATCH /auth/profile`), for every other region, for a zero-total region, and when no
  contribution has a share. `dominant_side` is the athlete's handedness; changing it changes only
  that label, never the numbers, and never makes an estimate stale. A relative descriptor shown
  with "expert estimate, not yet reviewed", never labelled as risk, imbalance or asymmetry.
  `surface_adjusted` (engine 0.3.1, docs/LOAD_MODEL.md sections 6.9 and 7.4): true when at least
  one of the week's contributions to the region came from an activity whose surface multiplier
  **for that contribution's load type** is not 1.0 (e.g. tennis footwork on clay sets it for the
  quadriceps via `deceleration`, not for the calves); false when the modifier did not apply, on
  `hard` / `indoor_hard` / `other`, and for a region that dropped to zero. History never sets it.
  A disclosure flag ("includes a surface adjustment, expert estimate, not yet reviewed"), never a
  risk signal.
- `sessions[]`: every session of the week (`session_id`, `session_date`, `sport`,
  `session_rpe_load`, `confidence`, `source` (the stored estimate's), `stale`, `unmapped` = that
  session's unmapped count), ordered by date then id, so the UI can link days, regions and
  unmapped items back to a session. `ai_estimated_activities` (int, 2026-12-03, additive,
  default 0): how many of the session's activities are estimated from an AI profile; they are
  counted neither in `unmapped` nor in `matched_activities`. **Launch final L4 (additive):**
  `canonical_ids`, the distinct contribution ids that contributed exposure in that session,
  sorted: knowledge-base activity ids and, for AI-estimated activities, `ai:<hex>` profile
  references (unmapped activities add none). The sessions behind a region's `top_contributors[]` entry
  ("What built it") are the refs whose `canonical_ids` contain its `canonical_id`; their number
  is at least `Contributor.sessions` (equal unless the activity contributed to other regions
  only in some session). Filled by the service, not the engine. **Empty (`[]`) in the shared
  view** `GET /shared/athletes/{id}/load/weekly`: which activities a session held is `training`
  data, not `load`.
- `unmapped[]`: every unmapped activity of the week with its session reference, its human
  `reason` and a stable `reason_code` (`no_match`, `unknown_id`, `missing_quantity`) for the UI
  to switch on (AC2.6). 2026-12-03, additive: `ai_state` (`"pending"` | `"not_estimated"` |
  null) and `ai_reason_code` (null, or one of `missing_quantity`, `cannot_estimate`,
  `check_failed`, `provider_failed`, `daily_cap`, `not_requested`), both null when
  `AI_ESTIMATE_POLICY` is off, for rows stored before it, and for a knowledge-base activity
  with a missing quantity. `pending`: an AI estimate is scheduled or running; `not_estimated`:
  there is none and the code says why (table in docs/LOAD_MODEL.md section 14.11). An activity
  that has an AI estimate is no longer in `unmapped[]`. The shared weekly view passes
  `ai_state`, `ai_reason_code`, `ai_estimated_activities` and contributor `provenance` through
  unchanged (codes and counts, no text).
- `stale_estimates`: how many of the week's stored rows are stale (see "Rules").
- `confidence`: value-weighted mean of the region confidences; null without regions.
- `source`: the least certain source among the week's sessions (`reported < wearable < video <
  ai_estimated`, the max of `sessions[].source`); null for an empty week. History does not
  influence it (docs/LOAD_MODEL.md section 6.3).
- `surface_adjusted` (engine 0.3.1): true when any `regions[].surface_adjusted` is true, i.e.
  some estimated exposure this week includes a surface multiplier; same disclosure-only wording.
- `serves` (`WeeklyServes`, engine 0.3.0, docs/LOAD_MODEL.md section 9.2): a **reported count**
  (unit `serves`, label `Reported`), not AU and never risk. `total` = sum of the week's
  sessions' `serve_count`; `by_day[7]` (`date`, integer `total`, same dates as `days[]`);
  `sessions` = sessions with at least one serve; `change_vs_previous_week_pct` /
  `change_vs_4_week_average_pct` with the region-delta windows and null rules (null when the
  baseline has no logged week or its total is 0); `confidence` = count-weighted mean of the
  counted activities' parser confidence and `source` = least certain source among them, both
  null when `total = 0`. Counted: `tennis_serve_practice` `count` (any unit), and
  `tennis_match` `count` whose unit normalises to `serve`/`serves` (a match count in games or
  points is not counted).
- `tennis` (`WeeklyTennisCounts`, 2026-12-02, additive; set by this endpoint for the athlete's
  own view; null in the engine's own output and in every shared view, because sets come from
  `matches`; docs/LOAD_MODEL.md section 9.4). Counts beside the load, not AU, never a limit:
  `sets` (set scores in the week's stored match scores), `matches`, `matches_without_score`,
  `match_minutes` (sum of `duration_min` of `tennis_match` activities),
  `match_activities_without_minutes`, `match_minutes_source` (least certain source among them,
  or null), `serves_estimated_from_sets` (`sets x serves_per_set_assumed` over the sessions that
  have sets and no stated match serve count; 0 when none; never added into `serves.total`),
  `sets_behind_serve_estimate`, `serves_per_set_assumed` (40), `serves_estimate_confidence`
  (fixed 0.5 placeholder; null when the estimate is 0), `serves_estimate_source` (`reported`, the
  source of its input; null when 0), `serves_estimate_label` (`Estimated`), `label`
  (`Reported`), `previous_week_sets` and `previous_week_match_minutes` (null when the week
  before has no session). 2026-12-04 (migration 0030): `games_played` (the sum of
  `matches.games_played` the athlete entered on the week's matches; entered by hand, never
  worked out from a score), `matches_without_games` (matches of the week with no games
  entered; they add 0) and `previous_week_games_played` (null when the week before has no
  session).
- `previous_week` (`PreviousWeek`, launch final L4, additive): the week `start - 7 .. start - 1`
  aggregated by the same engine call over that week's sessions only, so the "vs last week" UI
  needs no second request. `logged` (at least one session dated in it: the engine's rule for
  computing any previous-week delta), `total_session_rpe_load`, `days_logged`, `sessions`
  (count), `regions[]` (`region_id`, `name`, `total`, `by_load_type`; only regions with
  exposure that week, largest first), `confidence`, `source`, `unit` `AU`, label `Estimated`.
  Identical to the matching fields of `GET /load/weekly?start=<start - 7>` (its `regions` minus
  those listed at `total: 0`). Null only for `start` before `0001-02-05` (that week's own
  windows would leave the `date` type). The shared view carries it too (same `load` category).
- Disclosure fields (2026-12-02, additive; set by this endpoint like `previous_week`, the
  engine's own output leaves them null; docs/LOAD_MODEL.md section 6.14,
  docs/research/app-data-audit.md B1, B3, C1). Counts and a date that say what the week's numbers
  rest on; no load value changes and `ENGINE_VERSION` is not bumped.
  - `sessions_without_load` (int): how many of `sessions` have `session_rpe_load: null` (no
    duration or no session RPE). They add 0 AU to every total while their day still counts as
    logged.
  - `four_week_baseline_weeks` (0..4): how many of the 4 previous weeks entered the mean behind
    the week's `change_vs_4_week_average_pct` (logged, with a session-RPE total above 0). With 1
    the "4-week average" is that one week; with 0 the change is null.
  - `four_week_logged_weeks` (0..4): how many of the 4 previous weeks entered the means behind
    the regions' and the serves' `change_vs_4_week_average_pct` (any session logged).
  - `first_session_date` (date or null): the athlete's earliest session date up to `end`, the
    day the EWMA series starts; a client can say how many days of data `ewma_7` / `ewma_28` rest
    on. Null without any session.
- `sessions[].matched_activities` (int or null, 2026-12-02, additive; set by this endpoint): how
  many of the session's activities were matched to the knowledge base and so stand behind its
  region estimates. With `sessions[].unmapped` a client can say "N of M activities matched".
  Null when the stored estimate predates per-activity factors (it then says nothing rather than
  guess). Kept in shared views (a count, not which activities).
- `regional_reference` (`RegionalReference`, 2026-12-02, additive; set by this endpoint, the
  engine's own output leaves it null; docs/LOAD_MODEL.md section 6.15): what a region's level and
  colour are compared with. `weeks` (0..4: the logged weeks among the 4 before `start`),
  `region` (largest weekly total of any single mapped region in the shown week or those weeks;
  `whole_body` excluded), `region_day` (largest single-day total of any single mapped region),
  `whole_body`, and `by_load_type` / `whole_body_by_load_type` (the same per load type). Never
  below the shown week's own values. A client shows a region as `total / region` in coarse bands
  and never as an AU figure; with `weeks` 0 it says regions are compared with each other. Not a
  limit or a target. `GET /load/sessions/{id}` carries the same object for the session's
  Monday-to-Sunday week (`SessionLoadExplanation.regional_reference`), and the shared weekly
  view carries it too (same `load` category).
- `structures` (`StructureLoad[]`, engine 0.6.0, 2026-12-03, additive; set by this endpoint, the
  engine's own output leaves it empty; docs/LOAD_MODEL.md section 13): each region's `total`
  shared out between the region's muscles, tendons, fascia and ligaments. One row per structure
  with a value above 0, ordered by `value` descending then `structure_id`:
  `structure_id` (an id of `GET /kb/structures`), `region_id`, `value` (AU on the regional
  scale, above 0), `share_of_region` (`value` / the region's `total`, in (0, 1]), `confidence`
  (the region's `confidence` x 0.5) and `source` (the summary's `source`). The rows of one
  region sum to that region's `total`; `whole_body` has no rows; an empty list for a week
  without exposure. **Estimates from knowledge-base shares that are expert estimates pending a
  sport scientist's review: no validated method exists for splitting load between the muscles
  of a region. Not forces and not measurements.** A client shows them as estimates and does not
  print the values as AU figures (the rule for regions, LOAD_MODEL.md section 6.15). (The
  example above lists two of the quadriceps' four rows.)
- `structure_reference` (`StructureReference`, engine 0.6.0, additive; set by this endpoint,
  null in the engine's own output; LOAD_MODEL.md section 13.6): what a structure's colour is
  compared with, built like `regional_reference`. `weeks` (0..4, the same number as
  `regional_reference.weeks`) and `structure` (the largest weekly value of any single structure
  in the shown week or the logged weeks among the 4 before `start`). Never below any `value` in
  `structures`; 0 when there is no exposure. Not a limit or a target.
- Shared views: `structures` and `structure_reference` are part of the same `WeeklySummary`
  the shared weekly view returns, under the same `load` category as `regions`. Whoever can see
  the regions sees the structures; nobody else does. They carry no athlete text.
- `days[].state` and `coverage` (`WeekCoverage`, 2026-12-02, additive; set by this endpoint
  for the athlete's own view; null in the engine's own output and in every shared view;
  docs/LOAD_MODEL.md section 6.16). `state` is `logged` (a session is dated on the day),
  `rest` (no session, the athlete marked it, see "Rest days"), `not_logged` (no session, no
  mark, not after today) or `upcoming` (after today in the athlete's timezone). `coverage`:
  `today`, `days_elapsed`, `days_logged`, `rest_days`, `days_not_logged`, `days_upcoming` (the
  four state counts add up to 7), `completeness` ((elapsed days with a session + rest days) /
  `days_elapsed`; null before the week starts), `previous_week_days_not_logged` and
  `four_week_days_not_logged` (the windows behind the two `change_vs_*` fields),
  `ewma_7_days_not_logged` and `ewma_28_days_not_logged` (the 7 and 28 days ending at `end`).
  The four window counts run from `first_session_date` and stop at today; null when there is
  nothing to count. Counts only: `days[].session_rpe_load`, `total_session_rpe_load`, the
  changes, `ewma_*`, `days_logged` and the top-level `completeness` (`days_logged / 7`) are what
  they were, whatever is marked. A rest day and a day not logged both add 0 AU.
  Clients must not show the regions' `confidence` beside `total_session_rpe_load`, `ewma_*`,
  `monotony` or `strain`: it is the value-weighted mean of the region confidences and says
  nothing about session-RPE numbers. The field stays in the payload (CLAUDE.md rule 3).

#### Engine 0.8.0 additions to `WeeklySummary` (2026-12-04)
All additive; every older field is still returned. The app shows `muscle_view` in place of the
all-types `regions` / `regional_reference`, which stay for older clients. Formulas:
docs/LOAD_MODEL.md sections 6.17, 6.18, 15 and 16. Types: `MuscleView`, `MuscleRegion`,
`MuscleReference`, `SessionTypeLoad`, `WeeklyStrength`, `StrengthLift`, `StrengthLiftTotals`,
`SiteSummary`, `SiteFact` (`schemas/load.py`).

```json
{
  "ewma_settling_days": 42,
  "ewma_days_fed": 31,
  "muscle_view": {
    "load_type": "muscular",
    "regions": [
      {
        "region_id": "quadriceps",
        "name": "Quadriceps",
        "value": 22.35,
        "confidence": 0.63,
        "sessions": 2,
        "by_day": [{"date": "2026-10-05", "total": 6.76}, {"date": "2026-10-06", "total": 15.59}]
      }
    ],
    "reference": {"weeks": 1, "region": 31.2, "region_day": 15.59},
    "confidence": 0.61,
    "source": "reported",
    "unit": "AU",
    "label": "Estimated"
  },
  "by_session_type": [
    {"type": "court", "session_rpe_load": 420.0, "minutes": 60.0, "sessions": 1},
    {"type": "match", "session_rpe_load": 0.0, "minutes": 0.0, "sessions": 0},
    {"type": "gym", "session_rpe_load": 320.0, "minutes": 40.0, "sessions": 1},
    {"type": "conditioning", "session_rpe_load": 160.0, "minutes": 40.0, "sessions": 1},
    {"type": "other", "session_rpe_load": 0.0, "minutes": 0.0, "sessions": 0}
  ],
  "hard_days": 2,
  "rest_days": 1,
  "strength": {
    "lifts": [
      {
        "canonical_id": "back_squat",
        "name": "Back squat",
        "sets": 7,
        "reps": 50,
        "heaviest_kg": 100.0,
        "volume_load_kg": 3800.0,
        "hard_sets": 4,
        "entries": 2,
        "entries_without_volume": 0,
        "previous_week": {
          "sets": 2, "reps": 10, "heaviest_kg": 90.0, "volume_load_kg": 900.0,
          "hard_sets": 0, "entries": 1, "entries_without_volume": 0
        }
      }
    ],
    "sets": 7,
    "volume_load_kg": 3800.0,
    "hard_sets": 4,
    "previous_week_logged": true,
    "previous_week_sets": 2,
    "previous_week_volume_load_kg": 900.0,
    "previous_week_hard_sets": 0,
    "hard_effort_from": 7.0,
    "unit": "kg",
    "label": "Reported"
  },
  "sites": [
    {
      "id": "shoulder_elbow",
      "name": "Shoulder and elbow (racket arm)",
      "facts": [
        {"key": "serves_counted", "label": "Serves counted", "value": 190.0, "unit": "serves",
         "basis": "stated", "previous_week_value": 240.0},
        {"key": "match_serves_estimated", "label": "Match serves estimated from sets",
         "value": 120.0, "unit": "serves", "basis": "estimated", "previous_week_value": 0.0},
        {"key": "serve_overhead_minutes", "label": "Minutes of serve and overhead practice",
         "value": 45.0, "unit": "min", "basis": "logged", "previous_week_value": 30.0}
      ]
    },
    {
      "id": "wrist",
      "name": "Wrist",
      "facts": [
        {"key": "court_minutes", "label": "Court minutes", "value": 310.0, "unit": "min",
         "basis": "logged", "previous_week_value": 280.0},
        {"key": "playing_hand", "label": "Playing hand", "value": "right", "unit": null,
         "basis": "stated", "previous_week_value": null}
      ]
    }
  ]
}
```

- `muscle_view` (every view, same `load` category as `regions`): per region the `muscular`
  exposure only; `whole_body` never listed; only regions above 0; value desc then id.
  `by_day` has the 7 dates of `days` (the example is shortened). `reference` is the view's own
  (largest muscular region value, weekly and single-day, over the shown week and the logged
  weeks among the 4 before; `weeks` = how many of those). Levels: `value / reference.region`
  with the existing cut-offs. `confidence` and `source` are null for a week without muscular
  exposure; `reference` is always set by this endpoint.
- `by_session_type`, `hard_days`, `rest_days`, `strength`, `sites`: **the athlete's own view
  only**. In shared views, reports and the fact pack `by_session_type` and `sites` are `[]`
  and the other three are null.
- `by_session_type`: always the five types in this order. A session with several activity
  kinds is split by activity minutes, or in equal parts when any activity has no minutes; the
  five loads add up to `total_session_rpe_load`; `sessions` counts a session once in every
  type it holds.
- `hard_days`: days with a session rated 7 or more. `rest_days`: days marked as rest (equals
  `coverage.rest_days`). Plain counts; clients add no wording about limits.
- `strength`: one row per lift (activities of kind `strength`) logged this week or last week.
  `volume_load_kg` = sum of sets x reps x kg, in kg, over entries stating all three
  (`entries_without_volume` counts the rest); never converted to AU. `canonical_id` is null
  and `name` is the athlete's own words for a lift the knowledge base does not know.
  `previous_week` (and the `previous_week_*` totals) are null when last week has no logged
  session. `hard_sets`: sets of entries rated 7 or more, or with intensity `high` /
  `very_high` (the entry's own rating, else the session's).
- `sites`: joint, tendon and bone sites as plain counts; defined in the knowledge base
  (`sites.yaml`, expert-set). `value` is a number, or text for the two profile facts
  (`backhand`, `playing_hand`; raw profile values such as `right`, `two_handed`), which carry
  `unit` null. `unit` is `serves`, `sets`, `min` or `m` (running distance is in metres).
  `basis` is `stated`, `estimated` or `logged`. `previous_week_value` is the same count over
  the last completed week, null when that week has no logged session. A count with nothing
  logged in both weeks is omitted, as is a site without counts. Court minutes for Shin and
  foot come per surface: keys `court_minutes_hard`, `_indoor_hard`, `_clay`, `_grass`,
  `_carpet`, `_other`, `_surface_not_stated`. Sites carry no level, share, percentage or
  colour, and clients add no comparison wording beyond the two numbers.
- `structures[].display` is always `"group"`: shade a structure by its muscle group
  (`region_id`, using `muscle_view`), never by the row's own `value`.
- `tennis.serves_estimate_note`: "Assumes about 40 serves per set. Counts per set vary a lot
  between players and are usually lower in women's matches."

### `GET /load/sessions/{id}` -> `200 SessionLoadExplanation`

"How was this calculated?" for one session (AC2.4): the stored estimate plus one row per
activity in position order. Unknown or not-owned id -> `404 not_found`.

```json
{
  "estimate": {
    "session_id": "7d0f4a2c-1b3e-4d5f-8a9b-0c1d2e3f4a58",
    "session_date": "2026-10-05",
    "kb_version": "0.2.0",
    "engine_version": "0.3.2",
    "session_rpe_load": 630.0,
    "session_rpe_confidence": 0.8,
    "regional": {
      "kb_version": "0.2.0",
      "exposures": [
        {"region_id": "quadriceps", "load_type": "deceleration", "value": 8.45, "confidence": 0.6,
         "contributions": [{"activity_index": 0, "canonical_id": "tennis_side_to_side_drill", "value": 8.45}]}
      ],
      "region_totals": {"quadriceps": 15.21, "shoulder": 3.38, "forearm_wrist": 3.38},
      "unmapped": [{"activity_index": 1, "name_raw": "mystery shadow drill", "reason": "no confident knowledge-base match", "reason_code": "no_match"}],
      "activity_factors": [
        {"activity_index": 0, "canonical_id": "tennis_side_to_side_drill", "base_unit": "minutes",
         "base_units": 5.0, "intensity": "high", "intensity_defaulted": false,
         "intensity_multiplier": 1.3, "unit_scale": 1.3, "mapping_confidence": "moderate",
         "mapping_factor": 0.75, "scaled_units": 8.45, "confidence": 0.6,
         "surface": "clay",
         "surface_multipliers": {"deceleration": 1.0, "joint": 1.0, "metabolic": 1.0, "muscular": 1.0, "neuromuscular": 1.0, "repetition": 1.0, "rotational": 1.0, "tendon": 1.0},
         "dominant_side_share": 0.75}
      ],
      "serve_count": 0,
      "serve_confidence": null,
      "serve_source": null,
      "unit": "AU",
      "label": "Estimated relative exposure"
    },
    "confidence": 0.6,
    "source": "reported",
    "computed_at": "2026-10-09T08:00:00Z",
    "stale": false,
    "unit": "AU",
    "label": "Estimated"
  },
  "activities": [
    {
      "position": 0,
      "name_raw": "side to side hitting",
      "canonical_id": "tennis_side_to_side_drill",
      "name": "Side-to-side groundstroke drill",
      "factors": {"activity_index": 0, "canonical_id": "tennis_side_to_side_drill", "base_unit": "minutes", "base_units": 5.0, "intensity": "high", "intensity_defaulted": false, "intensity_multiplier": 1.3, "unit_scale": 1.3, "mapping_confidence": "moderate", "mapping_factor": 0.75, "scaled_units": 8.45, "confidence": 0.6, "surface": "clay", "surface_multipliers": {"deceleration": 1.0, "joint": 1.0, "metabolic": 1.0, "muscular": 1.0, "neuromuscular": 1.0, "repetition": 1.0, "rotational": 1.0, "tendon": 1.0}, "dominant_side_share": 0.75},
      "unmapped_reason": null,
      "assumptions": ["Assumed 5 min."],
      "exposures": [
        {"region_id": "quadriceps", "load_type": "deceleration", "value": 8.45, "confidence": 0.6,
         "contributions": [{"activity_index": 0, "canonical_id": "tennis_side_to_side_drill", "value": 8.45}]}
      ]
    },
    {
      "position": 1,
      "name_raw": "mystery shadow drill",
      "canonical_id": null,
      "name": null,
      "factors": null,
      "unmapped_reason": "no confident knowledge-base match",
      "assumptions": [],
      "exposures": []
    }
  ],
  "formula": "exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight (surface_multiplier: tennis activities only, 1.0 otherwise); session load = duration_min x session_rpe",
  "kb_version": "0.2.0",
  "engine_version": "0.3.2",
  "side_split": {
    "forearm_wrist": {"dominant_side": "right", "dominant": 2.535, "non_dominant": 0.845, "unsplit": 0.0, "dominant_pct": 75.0, "confidence": 0.6, "unit": "AU", "label": "Estimated"},
    "shoulder": {"dominant_side": "right", "dominant": 2.535, "non_dominant": 0.845, "unsplit": 0.0, "dominant_pct": 75.0, "confidence": 0.6, "unit": "AU", "label": "Estimated"}
  }
}
```

(A clay session of a right-handed athlete; `exposures` cut to one entry per list,
`region_totals` to three.) Semantics:
- `estimate` is the stored `LoadEstimate`: `session_rpe_load` (null when the session has no
  duration or no RPE), `session_rpe_confidence` (engine 0.3.2, docs/LOAD_MODEL.md section 6.3:
  the session's parse `overall_confidence` when duration and RPE are both present, else null;
  computed at read from the session, so stored rows expose it too; shown next to the session
  load), `regional` (the engine's `RegionalLoadResult`, docs/LOAD_MODEL.md
  section 4: exposures per region x load type with per-activity contributions, `region_totals`,
  `unmapped`, `activity_factors`), `confidence` (value-weighted mean of the exposure
  confidences; null when nothing was mapped), `source` (the least certain source among the
  session and its activities, ordered `reported < wearable < video < ai_estimated`;
  docs/LOAD_MODEL.md section 6.3; `ai_estimated` when the session has an AI-estimated
  activity), `computed_at`, `stale`. 2026-12-03, additive:
  `estimator_version` (string or null: the AI estimator's rulebook, prompt and schema versions,
  for example `rules-0.3.0+prompt-1.2.0+schema-1.1.0`, when the estimate has AI parts (an
  AI-estimated activity or an `ai_adjustment`, moved or not), else null) and `estimator_model` (the model id behind the AI parts, else null). Inside `regional`:
  `ai_estimates[]` (default `[]`), `exposures[].contributions[].provenance` (default
  `"table"`; `"ai"` contributions have an `ai:<hex>` `canonical_id`) and
  `unmapped[].ai_state` / `ai_reason_code` (as on the weekly response).
- `regional.ai_estimates[]` (`AiActivityEstimate`, one per AI-estimated activity, in activity
  order): `activity_index`, `profile_ref` (the `ai:<hex>` reference its contributions carry),
  `source` (always `"ai_estimated"`), `confidence` (value-weighted mean of its levels'),
  `base_unit`, `base_units`, `intensity`, `intensity_defaulted`, `intensity_multiplier`,
  `unit_scale_class` (`very_low` | `low` | `standard` | `high`), `unit_scale`, `scaled_units`,
  `anchor_id` (nearest knowledge-base activity or null), `anchor_fit` (`exact` | `close` |
  `none`), `levels[]` (`region_id`, `load_type`, `level` 1 to 5, `weight` = level / 5, `rule`
  (`published_exact` | `analogy` | `resistance_rule` | `expert`), `value` in AU computed by the
  engine, `confidence`), `ranked_regions[]` (`region_id`, `value` = the region's sum over load
  types, `rank`; regions within 10% of a group's top value share its rank),
  `structure_emphasis` (`structure_id -> 0.5 | 1.5 | 2.0`), `model`, `rulebook_version`,
  `prompt_version`, `schema_version`, `sample_count`, `agreement` (share of cells with the same
  level in every sample, 0 to 1), `arithmetic_mismatches` and `clamps` (counts of recorded
  check events). The model's own numbers and its text are not in the response.
- `activities[].estimate_state` (2026-12-03; always present): `"table"` (matched in the
  knowledge base and computed from its entry), `"ai_estimated"` (not in the table; computed
  from a stored AI profile, see `ai`), `"ai_pending"` (not in the table; an AI estimate is
  scheduled or running) or `"not_estimated"` (no region estimate).
  `activities[].not_estimated_reason` (null unless `not_estimated`): the AI reason code when
  there is one (`missing_quantity`, `cannot_estimate`, `check_failed`, `provider_failed`,
  `daily_cap`, `not_requested`), else the unmapped `reason_code` (`no_match`, `unknown_id`,
  `missing_quantity`). `activities[].ai` (`AiActivityEstimate` or null): the same object as in
  `regional.ai_estimates[]` for that activity. An AI-estimated activity has `factors: null`,
  `unmapped_reason: null`, `canonical_id` as stored (null or an unknown id), `name: null`, and
  its own `exposures`, each with the confidence of that cell.
- `activities[]`: one row per activity. A mapped activity carries its `factors` (the numbers
  section 4 used) and only **its own** `exposures` (value = its contribution); an unmapped one
  carries `unmapped_reason` and empty `exposures`. `name` is the knowledge-base display name
  whenever the id is known to the current KB, `assumptions` are the parser's notes for that
  activity. The stable key for an unmapped row is `estimate.regional.unmapped[].reason_code`
  (`no_match`, `unknown_id`, `missing_quantity`, matched by `activity_index`); `unmapped_reason`
  is the human text.
- `activity_factors[].ai_adjustment` (`AiAdjustment` or null, 2026-12-04, additive, default
  null; policy `always`, docs/LOAD_MODEL.md section 14.16): the stored AI profile applied to
  this table activity. `profile_ref` (`ai:<hex>`), `changed[]` (`region_id`, `load_type`,
  `table_level` 0 to 5 = the knowledge-base weight x 5, `level` 0 to 5 = the level used, at
  most 1 from the table's; empty when the samples confirmed the table, in which case every
  number is the table's own), `model`, `rulebook_version`, `prompt_version`,
  `schema_version`, `sample_count`, `agreement`, `clamps`. The dose, `unit_scale`, surface
  multipliers and `dominant_side_share` in the factors are always the table's. When `changed`
  is not empty, `confidence` in the factors includes the profile's confidence factor. Null
  when no profile was applied (policy `off` or `unmatched`, an estimate that is pending,
  failed or deferred, or a row stored earlier): the estimate is then the table's alone.
- `activity_factors[]` (engine 0.3.0) also carry `surface` (the session's surface when the
  surface modifier applied: a tennis KB entry in a session with a `surface`; else null),
  `surface_multipliers` (`load_type -> multiplier` for every load type in the entry's regions,
  keys sorted, including `1.0` entries; null when the modifier did not apply) and
  `dominant_side_share` (the KB entry's share for tennis entries, else null). Exposures and
  contributions carry the surface-adjusted values (docs/LOAD_MODEL.md section 7).
- `regional.serve_count` (engine 0.3.0, docs/LOAD_MODEL.md section 9.1): reported serves in the
  session (integer, unit `serves`, not AU; 0 when none and for a stale pre-0.3.0 row);
  `serve_confidence` (count-weighted parser confidence of the counted activities) and
  `serve_source` (least certain source among them), both null when `serve_count` is 0.
- `side_split` (engine 0.3.0, docs/LOAD_MODEL.md section 8.4): `region_id -> SideSplit` for the
  session's upper-limb regions that have a split (keys sorted), computed from the stored
  factors and the athlete's current `handedness`; `{}` when the athlete has no handedness or no
  activity has a `dominant_side_share`. Same shape and wording rules as
  `RegionSummary.side_split`. Shown on the session explain sheet (Phase 4 review fix) with the
  section 8.5 descriptor and "expert estimate, not yet reviewed".
- `formula` is the fixed text from docs/LOAD_MODEL.md sections 6.2 and 7.4. When the session has
  an AI-estimated activity, a fixed sentence is appended: "; for an activity estimated by AI:
  exposure = base_units x intensity_multiplier x unit_scale x level / 5, with the levels from a
  stored AI profile and every number computed by the engine; for a table activity checked by
  AI, a level may differ from the table's by at most one" (sections 14.7 and 14.16). It is
  also appended when a table activity has an `ai_adjustment`.
- `muscle_view` (engine 0.8.0): this session's body estimate as muscle groups only, the same
  `MuscleView` shape as on `GET /load/weekly` except that its rows have no `by_day` (schema
  `SessionMuscleView`): `regions[]` holds the session's `muscular` exposure per region
  (`sessions` is 1) and `reference` is the muscle
  reference of the Monday-to-Sunday week that holds the session (null where
  `regional_reference` is null). `estimate.regional.activity_factors[].base_unit` may now be
  `sets` (strength entries; `base_units` is then the number of sets).

### `POST /load/recompute?force=false` -> `200 RecomputeResponse`

Recomputes the calling athlete's **stale** rows (knowledge base or engine version changed, or,
for a row with AI parts, the estimator version changed or the policy was switched off) and
creates the missing ones; `force=true` recomputes every session. Idempotent with
`AI_ESTIMATE_POLICY=off`: a second call without changes recomputes 0. No body.

```json
{"recomputed": 2, "skipped": 0, "kb_version": "0.2.0", "engine_version": "0.3.2",
 "ai_estimates_scheduled": 0, "ai_estimates_deferred": 0}
```

`recomputed` = rows written (stale, missing, or all with `force`); `skipped` = rows left
untouched. Only the caller's sessions are touched.

AI estimates (2026-12-03, additive; both fields are 0 when `AI_ESTIMATE_POLICY` is off). Under
`always` (2026-12-04), Recompute in addition rewrites every current row that holds a
knowledge-base activity without an `ai_adjustment` and schedules its estimate. Under
`unmatched` or `always`, Recompute also rewrites every current row that still lists a `no_match` or
`unknown_id` activity (so such rows count in `recomputed` on every call, also when nothing
else changed) and schedules an AI estimate for each such activity that has a stated quantity
and no stored profile, most recent sessions first, within the athlete's daily cap.
- `ai_estimates_scheduled`: distinct activity descriptions scheduled by this call. They run
  after the response; no model call is made during the request. The affected sessions are
  recomputed when the estimates are stored, so the client reads again later.
- `ai_estimates_deferred`: distinct activity descriptions left for later by the daily cap
  (`unmapped[].ai_reason_code: "daily_cap"` on those sessions). A later Recompute, on another
  UTC day, schedules them.
An activity whose earlier estimate failed is scheduled again only after the retry wait
(`ESTIMATOR_RETRY_AFTER_SECONDS`, default one hour); a `cannot_estimate` result is not asked
again.

### Body regions (KB 0.5.0)

Every `region_id` in the load, soreness, planning, digest and coach-facts responses is an id of
`backend/knowledge_base/body_regions.yaml`; `name` is that file's display name. There is no
endpoint that lists the regions: a client that draws a body map keeps its own id-to-shape table
and must know every id below. The shape of every response is unchanged by KB 0.5.0; only the
set of `region_id` values and one display name changed.

| `region_id` | `name` | since |
|---|---|---|
| `neck` | Neck | KB 0.5.0 |
| `shoulder` | Shoulder | |
| `upper_arm` | Upper arm (biceps and triceps) | KB 0.5.0 |
| `elbow` | Elbow | |
| `forearm_wrist` | Forearm and wrist | |
| `hand` | Hand and fingers | KB 0.5.0 |
| `upper_back` | Upper back and scapular muscles | |
| `chest` | Chest | |
| `trunk_obliques` | Trunk and obliques | |
| `lumbar` | Lower back | |
| `hip_glutes` | Glutes and hip abductors | |
| `hip_adductors` | Adductors and groin | |
| `hip_flexors` | Hip flexors | |
| `quadriceps` | Quadriceps | |
| `hamstrings` | Hamstrings | |
| `knee` | Knee (incl. patellar tendon) | |
| `calves` | Calves | |
| `shin` | Shin (tibialis anterior and tibia) | KB 0.5.0 |
| `achilles` | Achilles tendon | |
| `ankle_foot` | Ankle | id unchanged; `name` was "Ankle and foot" before KB 0.5.0 |
| `foot` | Foot (incl. plantar fascia) | KB 0.5.0 |
| `whole_body` | Whole body (systemic) | |

Changes a client must follow for KB 0.5.0 / engine 0.5.1:
- five new `region_id` values (`neck`, `upper_arm`, `hand`, `shin`, `foot`) can appear wherever a
  region id appears, and `POST /soreness` accepts them;
- `ankle_foot` now means the ankle only and is named "Ankle"; foot exposure is on `foot`;
- `side_split` (weekly `regions[].side_split`, session `side_split{}`) can now be present for
  `upper_arm` and `hand` as well as `shoulder`, `elbow` and `forearm_wrist`;
- `kb_version` is `"0.5.0"` and `engine_version` is `"0.5.1"`; every estimate stored before is
  reported stale (`stale`, `stale_estimates`) until `POST /load/recompute` rewrites it. A stale
  row has no exposure on the five new regions and still carries the old `ankle_foot` values.
- From 2026-12-03 `kb_version` is `"0.6.0"` and `engine_version` is `"0.6.0"` (per-structure
  estimates, LOAD_MODEL.md section 13). Every estimate stored before is reported stale until
  `POST /load/recompute` rewrites it; recomputing changes only the two versions (no exposure
  value changes), and `structures` is computed the same for a stale row.
- From the AI estimator change (2026-12-03, ADR 0003) `engine_version` is `"0.7.0"`;
  `kb_version` stays `"0.6.0"`. An output-shape change only (the AI estimate fields under
  "Load endpoints", "AI estimates"). Every estimate stored with 0.6.0 is reported stale until
  `POST /load/recompute` rewrites it, and with `AI_ESTIMATE_POLICY=off` recomputing changes
  only `engine_version`.
(The JSON examples in this document keep the versions and regions they were written with.)

### `GET /kb/structures` -> `200 KBStructuresResponse`

The muscles, tendons, fascia and ligaments of the knowledge base (KB 0.6.0, 2026-12-03): the
names behind the `structure_id`s of `GET /load/weekly` `structures` and the ids of the 3D
anatomy model. Requires auth (401 `not_authenticated` otherwise); static per deployment, no
athlete data. Items are in knowledge-base order (grouped by region). Base shares, volumes,
emphasis factors and evidence notes stay server-side.

```json
{
  "kb_version": "0.6.0",
  "items": [
    {"id": "sternocleidomastoid", "name": "Sternocleidomastoid", "kind": "muscle", "region_id": "neck"},
    {"id": "patellar_tendon", "name": "Patellar tendon", "kind": "tendon", "region_id": "knee"},
    {"id": "plantar_fascia", "name": "Plantar fascia", "kind": "fascia", "region_id": "foot"}
  ]
}
```

(114 items; three shown.) `kind` is `muscle`, `tendon`, `fascia` or `ligament`. `region_id` is
a body region id; no structure is on `whole_body`. Structure ids are permanent, like region ids.

### `GET /kb/activities` -> `200 KBActivitiesResponse`

The knowledge-base activities for the "help us understand this drill" picker (AC2.6) and the
parse-review chips (movement patterns and body parts, docs/DESIGN.md section 7). Requires auth;
the content is static per deployment and contains no athlete data. Each item carries names, its
`movement_patterns` and one summary `weight` per region; the per-load-type weight tables,
aliases, unit scales, mapping confidence and evidence notes stay server-side. Sorted by `name`,
then `id`.

```json
{
  "kb_version": "0.2.0",
  "items": [
    {
      "id": "back_squat", "name": "Back squat", "sport": "strength", "kind": "strength", "base_unit": "sets",
      "movement_patterns": [{"id": "squat", "name": "Squat"}],
      "regions": [
        {"region_id": "quadriceps", "name": "Quadriceps", "weight": 1.0},
        {"region_id": "hip_glutes", "name": "Glutes and hip abductors", "weight": 0.8},
        {"region_id": "knee", "name": "Knee (incl. patellar tendon)", "weight": 0.6},
        {"region_id": "whole_body", "name": "Whole body (systemic)", "weight": 0.6},
        {"region_id": "hip_adductors", "name": "Adductors and groin", "weight": 0.4},
        {"region_id": "lumbar", "name": "Lower back", "weight": 0.4}
      ]
    },
    {
      "id": "tennis_side_to_side_drill", "name": "Side-to-side groundstroke drill", "sport": "tennis", "kind": "sport_drill", "base_unit": "minutes",
      "movement_patterns": [{"id": "lateral_push_off", "name": "Lateral push-off"}, {"id": "crossover_step", "name": "Crossover / recovery step"}],
      "regions": [{"region_id": "quadriceps", "name": "Quadriceps", "weight": 1.0}, {"region_id": "whole_body", "name": "Whole body (systemic)", "weight": 1.0}]
    }
  ]
}
```

(The second item's `movement_patterns` and `regions` are cut short here.)

Field semantics:
- `base_unit`: `minutes`, `sets`, `count` or `reps`. From KB 0.7.0 every strength entry is
  `sets` (it was `reps`); no entry is `reps` today. An activity with a `sets` entry is still
  written with `sets` and `reps` together (the activity schema requires both); only the number
  of sets enters the estimate.
- `movement_patterns[]`: the entry's movement patterns (`id`, `name` from the knowledge-base
  vocabulary) in the entry's order; never empty.
- `regions[]`: every body region the entry loads, including `whole_body` when the entry has it
  (the UI decides how to show it); `weight` = the maximum of the entry's per-load-type weights
  for that region, rounded to 2 decimals, in `[0, 1]`. It is a relative demand, not a force, and
  not an estimate of anything the athlete did. Sorted by `weight` desc, then `region_id`; never
  empty.

To map an unmapped activity the client sends `PATCH /sessions/{id}/activities/{position}` with
`{"canonical_id": "<item.id>"}`; that writes a correction and recomputes the estimate, so the
next `GET /load/weekly` / `GET /load/sessions/{id}` reflects it.

## Waitlist (pre-launch, unauthenticated)

The public landing page's early-access form (docs/DESIGN.md section 8). It exists before any
account does, stores an email, a 13-or-older self-declaration, the time and an allowlisted entry-point tag
(`source`) and nothing else, and is never
joined to athlete data (docs/DATA_MODEL.md "Pre-launch: waitlist"); the only link is that
deleting an account also deletes a waitlist row with the same email (`POST /account/delete`).

### `POST /waitlist` -> `202 WaitlistResponse`

Body: `WaitlistRequest` (`backend/app/schemas/waitlist.py`, `extra="forbid"`):

```json
{"email": "ana@example.com", "age_confirmed": true, "source": "landing"}
```

- `email`: validated like signup (`EmailStr`), trimmed and lowercased before storage.
- `age_confirmed`: must be the JSON boolean `true` (strings and numbers are 422 validation
  errors). It is the "I'm 13 or older" checkbox, a self-declaration,
  not age verification. `false` -> `422 age_confirmation_required` (business-error shape) and
  nothing is stored.
- `source` (optional): which entry point showed the form, one of the fixed values in
  `WAITLIST_SOURCES` (`backend/app/schemas/waitlist.py`): `landing`, `instagram`. Never free
  text: any other value, including an empty or whitespace-only string, is a `422` validation
  error; `null` or omitted stores null.

Responses:
- `202 {"status": "accepted"}` for a new email **and** for an email already on the list: the
  duplicate simply does not create a second row (the first signup wins; nothing is updated) and
  the response is identical in both cases (no account enumeration).
- `422` in the standard validation shape for an invalid email, a `source` outside
  `WAITLIST_SOURCES`, a missing `age_confirmed` or an unknown field.
- `422 age_confirmation_required` (business-error shape) when `age_confirmed` is `false`.
- `429 rate_limited` with a `Retry-After` header (seconds) and the message "Too many requests.
  Please try again later." once the limit below is exceeded; nothing is stored.

Rate limit: every request that passes body validation counts, not only failures (duplicates and refused age confirmations
included). Keys: the per-email bucket plus, when it is known, the per-client-IP bucket, with the
same client-IP resolution as `POST /auth/login` (`TRUSTED_PROXY_IPS`, rightmost
`X-Forwarded-For` entry); when the IP is unknown only the per-email bucket applies, and there
is no shared "unknown" bucket. `WAITLIST_RATE_LIMIT_ATTEMPTS` (default 5) requests per
`WAITLIST_RATE_LIMIT_WINDOW_SECONDS` (default 3600). Database-backed and shared by every
process (see "Rate limits").

No cookie is read or set. Logging: row ids only; the email and the source are never logged
(test-guarded), and the SQLAlchemy engine hides bound parameters (see "Logging" below).

## Vocabulary (Phase 3)

The athlete's personal vocabulary: a confirmed phrase -> knowledge-base activity mapping
(docs/ROADMAP.md Phase 3, AC3.1). Phase 3 T4 wires it into `POST /sessions/parse`: a log whose
normalised text equals a confirmed phrase resolves without an LLM call, and phrases found inside
longer text are enforced after validation. This section covers storage only. All three routes
require auth (`401 not_authenticated`), act on the calling athlete's rows only and answer `404`
(never `403`) for another athlete's entry. Data category: `training` (`app/core/sharing.py`).

Rules:
- The phrase is normalised exactly like a knowledge-base alias
  (`app.knowledge.models.normalize_alias`: lowercase, letters and digits only, single spaces):
  `"X-Drill!"`, `"x   drill"` and `"x_drill"` are one entry, stored as `"x drill"`. The original
  wording is not kept and never logged.
- `phrase` is 1..120 characters after trimming and must contain at least one letter or digit
  (`"!!!"` is a `422` validation error).
- `canonical_id` must be a knowledge-base activity id (`GET /kb/activities`); anything else is
  `422 unknown_activity`. A phrase that equals an existing knowledge-base alias is allowed (it
  simply confirms it).
- A phrase that the parser recognises as a repeat phrase (`app.parser.vocabulary.detect_repeat`:
  "the usual", "same as last time", "the usual tennis session") is `422 reserved_phrase` and
  nothing is stored: the repeat path is tried before the vocabulary path, so such an entry could
  never be used. A phrase that merely contains such a word ("my usual drill warmup") is allowed.
- One row per athlete and normalised phrase (unique); confirming it again replaces the mapping
  and refreshes `confirmed_at`.

### `GET /vocabulary` -> `200 VocabularyListResponse`

```json
{
  "kb_version": "0.2.0",
  "items": [
    {
      "id": "2a7c1d3e-5f6b-4a8c-9d0e-1f2a3b4c5d6e",
      "phrase_normalized": "x drill",
      "canonical_id": "tennis_side_to_side_drill",
      "activity_name": "Side-to-side groundstroke drill",
      "confirmed_at": "2026-10-10T08:00:00Z"
    }
  ]
}
```

Sorted by `phrase_normalized`. `activity_name` is the knowledge-base display name of
`canonical_id` (the id itself if a later knowledge base dropped the activity, so the athlete can
still see and delete the entry).

### `POST /vocabulary` -> `201 VocabularyEntryOut` (created) or `200` (updated)

Body: `VocabularyEntryIn` (`extra="forbid"`): `{"phrase": "X-Drill!", "canonical_id":
"tennis_side_to_side_drill"}`. Upsert on the normalised phrase: `201` with the new entry, or
`200` with the existing entry (same `id`) when the athlete already had that phrase and its
mapping was replaced. `422` for an unknown activity (`unknown_activity`), a repeat phrase
(`reserved_phrase`), a phrase with no
letters or digits, a malformed `canonical_id`, a phrase over 120 characters or unknown keys.

### `DELETE /vocabulary/{id}` -> `204`

Forgets the phrase. Unknown or not owned -> `404 not_found`.

## Wellness (Phase 3)

Daily check-ins: four self-ratings on a 1-7 scale (`sleep_quality`, `fatigue`, `stress`,
`soreness`), optional self-reported hours slept (`sleep_hours`, 0 to 16 in steps of 0.5; migration
0028) and an optional private note (<= 500 characters), one per athlete and day. The
response compares each rating with the athlete's own recent history ("vs your usual"); it is a
description relative to that history, never a score against a norm and never a health assessment.

**Privacy.** Wellness data is private: it belongs to the `wellness` category in
`backend/app/core/sharing.py`, which is one of the `SENSITIVE_CATEGORIES` and is never in any
default-visible set. It is never shared with anyone (coach, guardian or otherwise) without an
explicit per-category grant, which arrives in Phase 5 (docs/SAFETY_AND_LANGUAGE.md "Privacy";
AC3.3). Minors' check-ins are subject to the same rule. All three routes require auth, act on the
calling athlete's rows only, and never reveal another athlete's rows. Rows are deleted per entry
on request (below) and with the account in Phase 6; there is no retention window.

**Baselines and "different from your usual"** (changed 2026-12-04 by the medical and
biomechanics review, package H4; it was "+-0.5 from the mean of 3 or more days"). For a check-in
dated `date` and each of the four ratings and `sleep_hours`:
- the window is the 28 days before `date` (`date - 28 .. date - 1`), excluding `date` itself and
  anything older; only days on which that value was logged count (a check-in without
  `sleep_hours` is not a logged night);
- `mean_28d` is the mean over those days (rounded to 2 decimals in the response), or `null` when
  fewer than 3 days were logged; `sd_28d` is their sample standard deviation (n - 1), or `null`
  when fewer than 14 days were logged;
- the comparison has four statuses, each with fixed words:

  | `status` | `label` | When |
  |---|---|---|
  | `not_enough_days` | "not enough days yet" | fewer than 14 logged days in the window |
  | `above` | "above your usual" | 14 or more days and the value is at least one standard deviation above the (unrounded) mean; with a standard deviation of 0, any value above the mean |
  | `below` | "below your usual" | the same, below the mean |
  | `about` | "about your usual" | 14 or more days and closer to the mean than one standard deviation |

- `comparison[metric]` is `{status, label, days_used, mean_28d, sd_28d}`; `days_used` is the
  number of logged days the comparison used (0..28); `mean_28d` and `sd_28d` are `null` with
  `not_enough_days`. `comparison.sleep_hours` is `null` on a day without hours.
- `vs_usual` (older clients; the four ratings only) is the `label` of `above` / `below` / `about`,
  and `null` where the status is `not_enough_days`. Same keys and value set as before; it is now
  `null` until 14 days are logged (it was 3) and "above" / "below" need one standard deviation.
- `sleep` is `{mean_7d, days_7d, mean_28d, sd_28d, days_logged}` for hours slept: `mean_7d` is the
  mean over the days with hours in the 7 days **ending on** the date (inclusive; `null` when
  none), the other three are the 28-day window above. No target and no recommended amount is
  returned.

It describes the athlete's own entries, is never an alert, and there is no summed score. Pure
functions in `backend/app/services/wellness.py` (`baseline_window`, `baseline`,
`compare_with_usual`, `describe_vs_usual`, `sleep_summary`); only the athlete's own check-ins
feed them. The weekly narrative facts use the same rule on the week mean
(`app.services.reports.build_wellness`), so they too stay silent under 14 baseline days.

### `PUT /wellness/{date}` -> `200 WellnessOut`

Body: `WellnessIn` (`extra="forbid"`); `sleep_hours` and `note` are optional:

```json
{"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4, "sleep_hours": 7.5, "note": "slept badly"}
```

Creates or replaces the check-in for `date` (ISO date in the path; one row per athlete and
day). `date` after today in the athlete's timezone -> `422 date_in_future`. Each rating must be
an integer 1..7, `sleep_hours` a number 0..16 in steps of 0.5 (left out or `null` stores `null`;
a replace without it clears it) and `note` at most 500 characters (blank stores `null`);
violations are `422` validation errors and nothing is stored. Response:

```json
{
  "date": "2026-10-10",
  "sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4,
  "sleep_hours": 7.5,
  "note": "slept badly",
  "vs_usual": {"sleep_quality": "above your usual", "fatigue": "about your usual", "stress": null, "soreness": "below your usual"},
  "comparison": {
    "sleep_quality": {"status": "above", "label": "above your usual", "days_used": 20, "mean_28d": 3.8, "sd_28d": 0.9},
    "fatigue": {"status": "about", "label": "about your usual", "days_used": 20, "mean_28d": 3.25, "sd_28d": 1.1},
    "stress": {"status": "not_enough_days", "label": "not enough days yet", "days_used": 9, "mean_28d": null, "sd_28d": null},
    "soreness": {"status": "below", "label": "below your usual", "days_used": 20, "mean_28d": 5.1, "sd_28d": 0.7},
    "sleep_hours": {"status": "about", "label": "about your usual", "days_used": 16, "mean_28d": 7.8, "sd_28d": 0.6}
  },
  "sleep": {"mean_7d": 7.4, "days_7d": 6, "mean_28d": 7.8, "sd_28d": 0.6, "days_logged": 16},
  "baselines": [
    {"metric": "sleep_quality", "mean_28d": 3.8, "days_logged": 20, "sd_28d": 0.9},
    {"metric": "fatigue", "mean_28d": 3.25, "days_logged": 20, "sd_28d": 1.1},
    {"metric": "stress", "mean_28d": 4.0, "days_logged": 9, "sd_28d": null},
    {"metric": "soreness", "mean_28d": 5.1, "days_logged": 20, "sd_28d": 0.7}
  ]
}
```

`baselines` always lists the four ratings in that order (never `sleep_hours`; its numbers are in
`sleep`); `vs_usual` has the same four keys; `comparison` has those four plus `sleep_hours`.

### `GET /wellness?start=YYYY-MM-DD&end=YYYY-MM-DD` -> `200 WellnessRangeResponse`

Both parameters are required and inclusive. `start > end` or `end - start > 90` days ->
`422 invalid_range`. Returns `{items, baselines, sleep, start, end}`: `items` are the check-ins
in the range, oldest first, each a `WellnessOut` with its own `vs_usual` / `comparison` / `sleep`
/ `baselines` (computed from the 28 days before that item's date); `baselines` are the four
means as of `end` (the 28 days before `end`, excluding it); `sleep` is the hours-slept summary as
of `end` (`mean_7d` over the 7 days ending on `end`).

### `DELETE /wellness/{date}` -> `204`

Deletes the check-in for `date`. None -> `404 not_found` (nothing else is deleted). It also
deletes every stored weekly narrative (`weekly_reports` row) of the calling athlete written from
it: those whose week `week_start..week_start+6` contains `date`, and those whose 28-day
`vs_usual` baseline (`week_start-28..week_start-1`) includes it (reports are keyed by the
caller's `start`, so that is every row with `date - 6 <= week_start <= date + 28`), so no AI text
written from the deleted check-in outlives it; the next `GET /reports/weekly` for such a week
writes a new one from the remaining data (a first narrative: not counted against the
automatic-rewrite budget, but counted against the 30/day total of narrative model calls; see
"Weekly report" "Caching").

## Rest days (2026-12-02)

A rest day is a day the athlete says they did not train. It is a stated fact with no number: it
tells a known rest day from a day that was simply not logged (docs/LOAD_MODEL.md section 6.16)
and changes no load value. All three endpoints need a signed-in athlete (`401
not_authenticated`) and only ever touch the caller's own rows. Data category: `training`
(private by default; no shared read returns rest days in this version, and
`GET /shared/athletes/{id}/load/weekly` carries no day states). Included in the account export
(`tables.rest_days`) and removed with the account.

### `PUT /rest-days/{date}` -> `200 RestDayOut`
Marks `date` as a rest day. No body. Idempotent: marking a marked day returns the same `200`
and keeps one row. `date` after today in the athlete's timezone: `422 date_in_future`. A day
that has a session can be marked; the mark is ignored while a session is dated on that day (the
day reads `logged`). Response: `{"date": "2026-10-06"}`.

### `GET /rest-days?start=YYYY-MM-DD&end=YYYY-MM-DD` -> `200 RestDayListResponse`
The caller's rest days in `start..end`, oldest first: `{"items": [{"date": ...}], "start",
"end"}`. `start` after `end` or more than 90 days apart: `422 invalid_range`.

### `DELETE /rest-days/{date}` -> `204`
Removes the mark. None (never marked, or another athlete's): `404 not_found`.

## Soreness and pain (Phase 3; pain log 2026-12-04)

One entry is one place on the body on one day with a `severity` 0..10 (0 = none, 10 = worst
imaginable), a `kind` (`soreness` or `pain`) and an optional private note (<= 500 characters).
Since the medical and biomechanics review (2026-12-04, package H, migration 0028) the place is a
**body area** and the entry may carry more:

| Field | Values | Note |
|---|---|---|
| `area` | one of the 18 body areas (`GET /soreness/areas`) | new clients |
| `region_id` | a knowledge-base load region (`body_regions.yaml`) | older clients and taps on the body map; still accepted on its own |
| `side` | `left`, `right`, `both`, `centre` | optional |
| `participation` | `none`, `full_with_symptoms`, `reduced`, `could_not_train` | optional; the answer to "Did it change your training?": "No" / "Trained fully but felt it" / "Did less or changed it" / "Could not train" |
| `flags` | zero or more of `night_pain`, `hurts_to_walk`, `swelling`, `locking_giving_way`, `numbness_weakness`, `sudden_onset` | optional ticks; the athlete's own statements |

An entry carries `area`, `region_id` or both; at least one is required. Every new field is
optional, so a body with only `region_id`, `date`, `severity` and `kind` is valid exactly as
before, and rows written before the change read as before. The 18 areas are not load regions: no
estimate exists for an area and they were not added to the 21 regions. Every load region except
`whole_body` maps to one area (`region_to_area` below), so an entry with only a `region_id` shows
under an area; an entry is grouped by the area it was sent with, else the area its region maps
to, and by its side (an entry without a side is its own group). Several entries per area and day
are allowed. Every response carries server-computed `guidance` (AC3.4).

**Privacy.** Same rule as wellness: the `soreness` category is one of the
`SENSITIVE_CATEGORIES` in `backend/app/core/sharing.py`, private by default, never shared
without an explicit per-category grant (for a minor: approved by a guardian with an active
link), never visible to another athlete, deleted per entry on request and with the account, no
retention window. A shared viewer with the `soreness` grant gets the same response with every
`note` null: the area, side, ticks, training answer and the guidance reasons, never free text.

**The guidance rules** (`app.services.soreness.evaluate_guidance`; docs/SAFETY_AND_LANGUAGE.md
"Always"). These replace "pain rated 7 or more, or 3 consecutive days" (2026-12-04). They are
evaluated for one body area and side as of a reference date, over the athlete's own entries.
Each reason is a stable code plus one fixed sentence that repeats what the athlete logged:

| `code` | `text` | Rule |
|---|---|---|
| `changed_training` | "You said it stopped or changed your training." | In the 14 days ending on the date: `participation` is `reduced` or `could_not_train` on 2 or more entries, or `could_not_train` on one. Any `kind`. |
| `flag:night_pain` | "You ticked: woke me at night." | That tick on any entry in those 14 days. Any `kind`. |
| `flag:hurts_to_walk` | "You ticked: hurts to walk on." | as above |
| `flag:swelling` | "You ticked: swollen." | as above |
| `flag:locking_giving_way` | "You ticked: locks, catches or gives way." | as above |
| `flag:numbness_weakness` | "You ticked: numbness, tingling or weakness." | as above |
| `flag:sudden_onset` | "You ticked: started with a specific moment." | as above |
| `several_days` | "Logged on 3 or more days this week." | `pain` entries on 3 or more days of the 7 ending on the date (not necessarily consecutive; two entries on one day are one day). |
| `over_three_weeks` | "Logged for more than 3 weeks." | 3 or more `pain` entries in the 42 days ending on the date, the first and last more than 21 days apart, the last within the 14 days ending on the date. |
| `rated_high` | "You rated it 7 or more." | A `pain` entry with `severity >= 7` in the 7 days ending on the date. |

`soreness` entries count only through the ticks and the training answer. Entries dated after the
reference date never count; no rule reads further back than 42 days. Reasons are reported in the
order of the table.

`guidance` is

```json
{
  "show": true,
  "reasons": ["changed_training", "flag:night_pain"],
  "reason_details": [
    {"code": "changed_training", "text": "You said it stopped or changed your training."},
    {"code": "flag:night_pain", "text": "You ticked: woke me at night."}
  ],
  "message": "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."
}
```

`show` is true when at least one reason holds; `message` is then exactly the backend constant
`GUIDANCE_MESSAGE` above, which the UI renders verbatim, else `null`; with no reason `reasons`
and `reason_details` are empty. The sentence and every reason text name no condition and no
cause and pass `app.safety.language.find_violations` (test-guarded).

**For clients written against the older shape.** `guidance.show` and `guidance.message` are
unchanged in meaning. `guidance.reasons` is still a list of strings, but the values `severe` and
`persistent` are no longer produced: the codes are the ones above (the nearest equivalents are
`rated_high` and `several_days`, which no longer needs consecutive days). `reason_details` is
new. The message text changed (it no longer says "severe or has lasted several days").
`guidance_by_region` is still returned (see `GET /soreness`) and is superseded by
`guidance_by_area`. `region_id` in a response can now be `null` (an entry that names only an
area); `region_name` is always a string.

### `GET /soreness/areas` -> `200 BodyAreasResponse`

The fixed lists the pain log is entered from. Static per deployment; auth required. `areas` are
the 18 body areas of `backend/knowledge_base/body_areas.yaml` in display order; `region_to_area`
maps each of the 21 load regions to its area (`whole_body` is absent: it has none).

```json
{
  "kb_version": "0.7.0",
  "areas": [
    {"id": "head", "name": "Head"}, {"id": "neck", "name": "Neck"},
    {"id": "shoulder", "name": "Shoulder"}, {"id": "upper_arm", "name": "Upper arm"},
    {"id": "elbow", "name": "Elbow"}, {"id": "forearm", "name": "Forearm"},
    {"id": "wrist", "name": "Wrist"}, {"id": "hand", "name": "Hand and fingers"},
    {"id": "chest", "name": "Chest"}, {"id": "thoracic_spine", "name": "Upper and middle back"},
    {"id": "lumbosacral", "name": "Lower back"}, {"id": "abdomen", "name": "Abdomen"},
    {"id": "hip_groin", "name": "Hip and groin"}, {"id": "thigh", "name": "Thigh"},
    {"id": "knee", "name": "Knee"}, {"id": "lower_leg", "name": "Lower leg"},
    {"id": "ankle", "name": "Ankle"}, {"id": "foot", "name": "Foot and toes"}
  ],
  "region_to_area": {
    "neck": "neck", "shoulder": "shoulder", "upper_arm": "upper_arm", "elbow": "elbow",
    "forearm_wrist": "forearm", "hand": "hand", "upper_back": "thoracic_spine", "chest": "chest",
    "trunk_obliques": "abdomen", "lumbar": "lumbosacral", "hip_glutes": "hip_groin",
    "hip_adductors": "hip_groin", "hip_flexors": "hip_groin", "quadriceps": "thigh",
    "hamstrings": "thigh", "knee": "knee", "calves": "lower_leg", "shin": "lower_leg",
    "achilles": "lower_leg", "ankle_foot": "ankle", "foot": "foot"
  },
  "sides": [
    {"id": "left", "label": "Left"}, {"id": "right", "label": "Right"},
    {"id": "both", "label": "Both sides"}, {"id": "centre", "label": "Centre"}
  ],
  "participation": [
    {"id": "none", "label": "No"},
    {"id": "full_with_symptoms", "label": "Trained fully but felt it"},
    {"id": "reduced", "label": "Did less or changed it"},
    {"id": "could_not_train", "label": "Could not train"}
  ],
  "flags": [
    {"id": "night_pain", "label": "Woke me at night"},
    {"id": "hurts_to_walk", "label": "Hurts to walk on"},
    {"id": "swelling", "label": "Swollen"},
    {"id": "locking_giving_way", "label": "Locks, catches or gives way"},
    {"id": "numbness_weakness", "label": "Numbness, tingling or weakness"},
    {"id": "sudden_onset", "label": "Started with a specific moment"}
  ]
}
```

### `POST /soreness` -> `201 SorenessCreateResponse`

Body: `SorenessIn` (`extra="forbid"`). Required: `date`, `severity`, `kind`, and at least one
of `area` / `region_id`. A new client:

```json
{"date": "2026-10-10", "area": "abdomen", "side": "left", "severity": 4, "kind": "pain",
 "participation": "reduced", "flags": ["night_pain"], "note": "after the match"}
```

An older client (still valid):

```json
{"date": "2026-10-10", "region_id": "knee", "severity": 7, "kind": "pain", "note": "after the match"}
```

`region_id` sent and not a knowledge-base body region -> `422 unknown_region`; `area` sent and
not a body area -> `422 unknown_area`; `date` after today in the athlete's timezone -> `422
date_in_future`; neither `area` nor `region_id`, `severity` outside 0..10, a `kind`, `side`,
`participation` or flag other than the listed values, a note over 500 characters or unknown keys
-> `422` validation error. Nothing is stored on any error. Duplicate flags are dropped and flags
are stored and returned in the fixed order. When both `area` and `region_id` are sent the entry
shows under the `area` sent. Response (`SorenessCreateResponse`: `SorenessOut` plus one field):
the entry plus the guidance of its area and side **as of the entry's date** in `guidance` (so a
back-filled entry is judged on its own date), and **as of today** in the athlete's timezone in
`guidance_today`. They are equal for an entry dated today; for a back-filled entry
`guidance_today` shows at once whether the guidance applies now (e.g. pain on D-2 and D, then
back-filling D-1: `guidance` has no reason, as of D-1 there are only two pain days;
`guidance_today` is `several_days`). `GET /soreness` items carry `guidance` only:

```json
{
  "id": "6d1e2f3a-4b5c-4d6e-8f90-a1b2c3d4e5f6",
  "date": "2026-10-10",
  "region_id": null,
  "region_name": "Abdomen",
  "area": "abdomen",
  "area_name": "Abdomen",
  "side": "left",
  "severity": 4,
  "kind": "pain",
  "participation": "reduced",
  "flags": ["night_pain"],
  "note": "after the match",
  "guidance": {"show": true, "reasons": ["flag:night_pain"], "reason_details": [{"code": "flag:night_pain", "text": "You ticked: woke me at night."}], "message": "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."},
  "guidance_today": {"show": true, "reasons": ["flag:night_pain"], "reason_details": [{"code": "flag:night_pain", "text": "You ticked: woke me at night."}], "message": "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."}
}
```

`region_id` is the load region the entry was logged against, or `null`; `region_name` is that
region's display name, or the area's display name when `region_id` is `null`. `area` /
`area_name` are the area sent, else the one `region_id` maps to; both are `null` only for an
entry logged against the `whole_body` region. `side` and `participation` are `null` and `flags`
is `[]` when not sent (every row written before migration 0028).

### `GET /soreness?start=YYYY-MM-DD&end=YYYY-MM-DD` -> `200 SorenessRangeResponse`

Both parameters required and inclusive; `start > end` or more than 90 days -> `422
invalid_range`. Returns `{items, start, end, guidance_by_area, guidance_by_region}`:
- `items`: the entries in the range, oldest first (then creation order), each with the guidance
  of its area and side as of its own date.
- `guidance_by_area`: the guidance **as of `end`**, one row per body area and side that has an
  entry in the range or in the 42 days ending on `end` (a short range still looks back from
  `end`), sorted by area in list order, then side (`left`, `right`, `both`, `centre`, not
  stated). Each row is a guidance object plus `area`, `area_name` and `side`:

  ```json
  {"area": "knee", "area_name": "Knee", "side": "right", "show": true,
   "reasons": ["several_days"],
   "reason_details": [{"code": "several_days", "text": "Logged on 3 or more days this week."}],
   "message": "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."}
  ```

  Rows with nothing to show are included with `show: false`. Entries logged against the
  `whole_body` region form one row with `area: "whole_body"`.
- `guidance_by_region` (older clients; superseded by `guidance_by_area`): a map from every
  region id that has an entry in the range or in the 42 days ending on `end` (it was 7) to a
  guidance object as of `end`, holding the reasons of every area and side that region's entries
  belong to. Entries that name only an area do not appear here.

### `DELETE /soreness/{id}` -> `204`

Deletes one entry; unknown or not owned -> `404 not_found`. A reason that rested on the deleted
entry is gone on the next read.

## Illness notes (2026-12-04, migration 0028)

Routes are under `/illness-log` (and the static notes under `/safety-info`): no route path may
contain the word "note", which the Phase 5 route inventory reserves as a sign of a free-text
channel between accounts (`tests/test_permissions.py`).

A note is the symptoms an athlete ticked on one day, whether they trained, and an optional
private note (<= 500 characters). Symptoms present and nothing else: there is no field for a
cause or a condition name. Several notes per day are allowed.

**Privacy.** Owner-only (`OWNER_ONLY_TABLES` in `backend/app/core/sharing.py`): no data category
maps to `illness_notes`, so no grant, guardian link or team role exposes it, for adults and
minors alike, and no shared route reads it. All routes require auth and act on the calling
athlete's rows only (another athlete's note is a `404`). Exported and deleted with the account.

`symptoms`: one or more of `fever`, `sore_throat`, `cough`, `blocked_nose`, `chest_symptoms`,
`breathless_at_rest`, `stomach`, `aches`, `fatigue`, `other` (duplicates dropped, stored in this
order). `trained`: `yes`, `reduced` or `no`.

**Guidance.** From the note's own ticks only: when `fever`, `chest_symptoms` or
`breathless_at_rest` is ticked, `guidance` shows the same fixed sentence as the pain log with one
reason per tick, in that order: `symptom:fever` "You ticked: fever.", `symptom:chest_symptoms`
"You ticked: chest symptoms.", `symptom:breathless_at_rest` "You ticked: breathless at rest."
Same object shape as soreness `guidance`. No other symptom shows it.

### `GET /illness-log/options` -> `200 IllnessOptionsResponse`

```json
{
  "symptoms": [
    {"id": "fever", "label": "Fever"}, {"id": "sore_throat", "label": "Sore throat"},
    {"id": "cough", "label": "Cough"}, {"id": "blocked_nose", "label": "Blocked or runny nose"},
    {"id": "chest_symptoms", "label": "Chest symptoms"},
    {"id": "breathless_at_rest", "label": "Breathless at rest"},
    {"id": "stomach", "label": "Stomach upset"}, {"id": "aches", "label": "Aches"},
    {"id": "fatigue", "label": "Unusually tired"}, {"id": "other", "label": "Something else"}
  ],
  "trained": [
    {"id": "yes", "label": "Trained as planned"},
    {"id": "reduced", "label": "Did less or changed it"},
    {"id": "no", "label": "Did not train"}
  ]
}
```

### `POST /illness-log` -> `201 IllnessNoteOut`

Body (`IllnessNoteIn`, `extra="forbid"`; `note` optional):

```json
{"date": "2026-10-10", "symptoms": ["fever", "cough"], "trained": "no", "note": "stayed in bed"}
```

`date` after today in the athlete's timezone -> `422 date_in_future`; an empty `symptoms`, an
unknown symptom, a `trained` other than the three values, a note over 500 characters or unknown
keys -> `422` validation error. Response:

```json
{
  "id": "0b6c2c1e-6f0a-4a57-9a55-1f6f0f1f7a11",
  "date": "2026-10-10",
  "symptoms": ["fever", "cough"],
  "trained": "no",
  "note": "stayed in bed",
  "guidance": {"show": true, "reasons": ["symptom:fever"], "reason_details": [{"code": "symptom:fever", "text": "You ticked: fever."}], "message": "This may be worth having checked by a qualified professional, such as a physio or doctor. Zamor can't tell you what is causing it."}
}
```

### `GET /illness-log?start=YYYY-MM-DD&end=YYYY-MM-DD` -> `200 IllnessNoteListResponse`

Both required and inclusive; `start > end` or more than 90 days -> `422 invalid_range`. Returns
`{items, dates, start, end}`: `items` are the notes in the range, oldest first (then creation
order); `dates` are the distinct days in the range that have a note, oldest first (for marking
days on the Recovery screen).

### `PUT /illness-log/{id}` -> `200 IllnessNoteOut`

Replaces one note (same body and errors as `POST`). Unknown or not owned -> `404 not_found`.

### `DELETE /illness-log/{id}` -> `204`

Deletes one note; unknown or not owned -> `404 not_found`.

## Health problems (2026-12-04, migration 0028)

A record the athlete keeps about themselves: when a problem started, the body area and side,
whether it began with a specific moment, the days of training or competition missed, an optional
end date and a private note. There is deliberately no field for a cause or a condition name, on
the request, the response or the table; unknown keys are a `422`.

These are two small tables of their own (`health_problems`, `measurements`), not `records` rows:
the Phase 7b record model is versioned, staff-authored and adult-only, and none of that fits a
private log every athlete, including a minor, keeps for themselves.

**Privacy.** Owner-only, exactly as illness notes: no grant, guardian link or team role exposes
it; no shared route; another athlete's record is a `404`. Exported and deleted with the account.

### `POST /health-problems` -> `201 HealthProblemOut`

Body (`HealthProblemIn`, `extra="forbid"`; only `onset_date` and `area` are required):

```json
{"onset_date": "2026-10-01", "area": "shoulder", "side": "right", "sudden_onset": false,
 "days_missed": 9, "end_date": null, "note": "started after the long serve session"}
```

`area` not one of the 18 body areas -> `422 unknown_area`; `onset_date` or `end_date` after today
in the athlete's timezone -> `422 date_in_future`; `end_date` before `onset_date`, `days_missed`
outside 0..3650 or not an integer, a `side` other than `left` / `right` / `both` / `centre`, a
note over 500 characters or unknown keys -> `422` validation error. `days_missed` defaults to 0;
`sudden_onset` may be `null` (not said). Response:

```json
{
  "id": "5f0e7c7e-52f7-4c1c-8a0e-3d2b1a0f9e8d",
  "onset_date": "2026-10-01",
  "area": "shoulder",
  "area_name": "Shoulder",
  "side": "right",
  "sudden_onset": false,
  "days_missed": 9,
  "days_missed_band": "8-28",
  "end_date": null,
  "note": "started after the long serve session"
}
```

`days_missed_band` is `none` (0), `1-7`, `8-28` or `over-28` (29 or more). It is the only derived
value.

### `GET /health-problems` -> `200 HealthProblemListResponse`

`{items, total}`: the athlete's records, newest `onset_date` first (at most 500).

### `GET /health-problems/{id}` -> `200 HealthProblemOut`

### `PUT /health-problems/{id}` -> `200 HealthProblemOut`

Replaces one record (same body and errors as `POST`), for example to add the end date or update
the days missed.

### `DELETE /health-problems/{id}` -> `204`

For all three: unknown or not owned -> `404 not_found`.

## Measurements (2026-12-04, migration 0028)

A measurement a professional took of the athlete, kept by the athlete: the date, who measured
(free text, <= 80 characters), the kind, a left and a right value, the unit and a private note.
**Stored and returned exactly as entered.** The API computes nothing from the two values: no
difference, ratio, threshold, band, flag or colour, on any route. Owner-only, as above.

`kind`: `shoulder_internal_rotation_deg`, `shoulder_external_rotation_deg`,
`shoulder_er_strength`, `shoulder_ir_strength`, `hip_internal_rotation_deg`, `grip_strength_kg`,
`other`.

### `GET /measurements/kinds` -> `200 MeasurementKindsResponse`

```json
{"kinds": [
  {"id": "shoulder_internal_rotation_deg", "label": "Shoulder internal rotation range", "default_unit": "deg"},
  {"id": "shoulder_external_rotation_deg", "label": "Shoulder external rotation range", "default_unit": "deg"},
  {"id": "shoulder_er_strength", "label": "Shoulder external rotation strength", "default_unit": null},
  {"id": "shoulder_ir_strength", "label": "Shoulder internal rotation strength", "default_unit": null},
  {"id": "hip_internal_rotation_deg", "label": "Hip internal rotation range", "default_unit": "deg"},
  {"id": "grip_strength_kg", "label": "Grip strength", "default_unit": "kg"},
  {"id": "other", "label": "Other", "default_unit": null}
]}
```

`default_unit` is only a suggestion for the form; `unit` is always sent.

### `POST /measurements` -> `201 MeasurementOut`

Body (`MeasurementIn`, `extra="forbid"`; required: `date`, `kind`, `unit` and at least one of
`left_value` / `right_value`):

```json
{"date": "2026-10-01", "measured_by": "Club physio", "kind": "shoulder_internal_rotation_deg",
 "left_value": 62, "right_value": 48, "unit": "deg", "note": "seated, arm at 90 degrees"}
```

`date` after today in the athlete's timezone -> `422 date_in_future`; no value at all, a value
outside -1000..100000, an unknown `kind`, a `unit` that is empty or over 16 characters,
`measured_by` over 80 or `note` over 500 characters, or unknown keys -> `422` validation error.
Blank `measured_by` / `note` store `null`. Response:

```json
{
  "id": "a3c1d2e4-1b2c-4d3e-9f8a-7b6c5d4e3f2a",
  "date": "2026-10-01",
  "measured_by": "Club physio",
  "kind": "shoulder_internal_rotation_deg",
  "kind_label": "Shoulder internal rotation range",
  "left_value": 62.0,
  "right_value": 48.0,
  "unit": "deg",
  "note": "seated, arm at 90 degrees"
}
```

### `GET /measurements?kind=` -> `200 MeasurementListResponse`

`{items, total}`: the athlete's measurements, oldest `date` first (at most 500), optionally only
one `kind` (an unknown kind -> `422`).

### `PUT /measurements/{id}` -> `200 MeasurementOut`

### `DELETE /measurements/{id}` -> `204`

Replace (same body and errors as `POST`) or delete one measurement; unknown or not owned ->
`404 not_found`.

## Safety notes (2026-12-04)

### `GET /safety-info` -> `200 SafetyNotesResponse`

The two static safety notes (docs/SAFETY_AND_LANGUAGE.md "Static safety notes"). Fixed text, the
same for every athlete, not chosen from anything the athlete logged; auth required. The app
renders `text` verbatim. `shown_when`: `area_head` = show when a soreness, pain or health-problem
entry's body area is `head`; `always` = a standing note reachable from the log sheet.

```json
{"items": [
  {"id": "head_knock", "title": "A knock to the head", "shown_when": "area_head",
   "text": "After a knock to the head: neck pain, double vision, weakness or tingling in arms or legs, a severe or worsening headache, a seizure, passing out, repeated vomiting, or growing confusion are reasons to get urgent medical help. After any knock to the head with symptoms, sports medicine guidance is to stop activity until assessed by a doctor."},
  {"id": "exertion_symptoms", "title": "Symptoms during exercise", "shown_when": "always",
   "text": "During exercise: chest pain or pressure, fainting or nearly fainting, a racing or irregular heartbeat, or breathlessness far beyond the effort are reasons to stop and get medical assessment."}
]}
```

## Weekly report (Phase 3)

An AI-written summary of one week, generated from structured facts and cited back to the
athlete's own sessions (AC3.5). Both endpoints require auth (401 before anything else, including
`start` validation) and only ever read the calling athlete's rows. `start` follows exactly the
`GET /load/weekly` rules (first day of the 7-day window; out-of-range or malformed -> `422`).
The UI shows the paragraphs under the label **"Written by AI from your logged sessions and check-ins"**
(`label` in the response) with one citation chip per session id linking to `/sessions/{id}`; the
week's numbers come from `GET /load/weekly`, never from the text.

**Facts** (`app.parser.narrative.NarrativeFacts`, built server-side, never the athlete's identity
or free text): from `GET /load/weekly`'s computation: `week_start`, `week_end`,
`total_session_rpe_load`, `days_logged`, `completeness`, both week-level change descriptors, the
week's sessions (`session_id`, `session_date`, `sport`, `session_rpe_load`, `confidence`,
`unmapped`), the top 5 regions (`region_id`, `name`, `total`, `change_vs_previous_week_pct`),
`sport_mix`, `stale_estimates`, `unmapped_count`, `kb_version`, `engine_version`; plus wellness:
`days_logged` (check-ins in the week), `means` (week mean per metric) and `vs_usual` (per metric,
the week mean against the mean of the 28 days before `start` as the check-in descriptor: "about
your usual" within +-0.5, else "above your usual" / "below your usual" (same rule as "Wellness");
null under 3 logged baseline days; `vs_usual` null when no metric has a baseline); `wellness` is null without a check-in that week.

**Caching.** `inputs_hash` = sha256 of the facts JSON. `GET` returns the stored narrative when the
row's hash and narrative prompt version match the current ones (no model call); otherwise it
writes a new one and upserts the single `weekly_reports` row for that athlete and week. Any
change to a session, its estimate, a check-in, the KB or engine version therefore regenerates on
the next view, within a budget: rewriting a week that already has a stored row counts against
**10 automatic rewrites per athlete per UTC day** (the first narrative of a week is free). Once
the budget is spent, `GET` makes no model call and returns the stored narrative unchanged with
`stale: true` (still checked by the citation and safety guard below against the current week,
so a paragraph citing a session no longer in the week becomes the fallback); an unreadable
stored row is `unavailable` instead. `stale` is `false` everywhere else. A manual regeneration
(own quota) or the next UTC day clears it; the week's numbers on `GET /load/weekly` are always
current. A provider failure (`unavailable`) or any other narrator error (`500`) gives the
reserved use back. Database-backed like every limit (see "Rate limits").

**Total cap.** Every narrative model call (first narrative of a week, automatic rewrite and
manual regeneration together) also counts against **20 narrative model calls per athlete per
UTC day** (`NARRATIVE_DAILY_LIMIT`; 30 before launch readiness), so varying `start` or deleting and re-adding a check-in cannot buy unlimited "first"
narratives. A use is reserved before the call and given back on a provider failure or any other
narrator error. Once spent, there is no model call: a week with a stored row returns it with
`stale: true` (guarded as above; as-is with `stale: false` when its inputs are unchanged), a
week without one is `unavailable`. A regeneration refused by this cap does not count against
the 3/day manual quota. Database-backed (see "Rate limits").

A stored row served with `stale: true` may have been written under an older narrative prompt
version (its `prompt_version` says which); it still passes the citation and safety guard.

**Citation rule.** Every paragraph cites at least one session id of that week. The narrative
writer retries once on an invalid citation, then falls back; before returning (fresh or cached)
the service checks again that every cited id is one of this athlete's sessions of the week and
that every paragraph passes the safety checker, and otherwise returns the fallback.

### `GET /reports/weekly?start=YYYY-MM-DD` -> `200 WeeklyReportResponse`

```json
{
  "week_start": "2026-09-28",
  "status": "ok",
  "paragraphs": [
    {"text": "This week you logged 2 sessions, an estimated total of 720 AU.",
     "session_ids": ["3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19", "8d1f0a2b-1c3d-4e5f-8a9b-0c1d2e3f4a5b"]}
  ],
  "model": "claude-...",
  "prompt_version": "1.1.1",
  "generated_at": "2026-10-01T12:00:00Z",
  "errors": [],
  "label": "Written by AI from your logged sessions and check-ins",
  "stale": false
}
```

- `status: "ok"`: the paragraphs passed validation, citation and safety checks.
- `status: "fallback"`: exactly one paragraph, the `SAFE_FALLBACK` text, citing every session of
  the week; show the week's numbers under it. `errors` says why, as `<location>: <kind>` with
  kind `validation`, `citation` or `safety:<rule>` (never quoting model text).
- `status: "unavailable"`: `paragraphs: []`, `model` and `generated_at` null. Returned for a week
  without sessions (no model call, nothing stored), when no narrator is configured
  (`LLM_PROVIDER=anthropic` without a key) or when the provider fails. Reports never answer 503;
  the UI simply hides the card or shows the numbers.
- `errors` is empty when the first attempt was accepted (a successful retry lists the first
  attempt's problems).
- `stale: true` only when the inputs changed (or the narrative prompt version did) but the
  automatic-rewrite budget or the 30/day total cap is spent (see "Caching"); the UI may say the summary is from earlier data and offer a regeneration.
- `label` is the copy to show with the paragraphs: "Written by AI from your logged sessions and
  check-ins".

### `POST /reports/weekly/regenerate?start=YYYY-MM-DD` -> `200 WeeklyReportResponse`

Writes a new narrative even when the inputs are unchanged and stores it (same response and
statuses as `GET`). At most **3 per athlete per UTC day**; the 4th is `429 regenerate_limit` with
`Retry-After` until the next UTC midnight. Only a regeneration where the narrator returned (status
`ok` or `fallback`) counts; an empty week, a missing narrator or a provider failure returns
`unavailable` without counting, and any other exception from the narrator (`500`) gives the
reserved use back too. A regeneration also counts against the 20/day total cap (see
"Caching"); once that is spent it makes no model call and returns the stored narrative
(`stale: true` when its inputs changed) or `unavailable`, without counting against the 3/day
quota. Both counters are database-backed and shared by every process (see "Rate limits").

## Session extras and weather context (Phase 4)

`SessionExtras` (`schemas/tennis.py`) travels beside the unchanged `ParsedSession`:
`ParseResponse.extras` (the parser's proposal: filled on the `llm` path, `null` on the `repeat` and `vocabulary` paths and on a failed parse) and
`SessionCreateRequest.extras` (what the athlete confirmed). All keys optional:

```json
{
  "matches": [
    {"score": "6-4 7-6(5)", "result": "won", "retired_by": null, "opponent_level": "4.5",
     "surface": null, "self_rating": 7, "tournament_id": null},
    {"score": null, "result": "lost", "retired_by": null, "opponent_level": null,
     "surface": null, "self_rating": null, "tournament_id": null}
  ],
  "temperature_band": "hot",
  "humidity_band": "high",
  "indoor": false
}
```

- `matches`: 0..10 `MatchIn` (below), default `[]`. A match may have `score: null` (a result
  reported without a score, e.g. "lost in three"); `retired_by` follows the `MatchIn` rule.
- `temperature_band`: `cool|mild|warm|hot`; `humidity_band`: `low|moderate|high`; `indoor`:
  boolean. Each nullable; null means "not said".
- Weather is the athlete's own context, shown as context only. **It is never a load modifier**
  (Phase 4 decision 3): the stored estimate of a session is identical with or without it
  (test-guarded). It is stored on `sessions` and corrected through `PATCH /sessions/{id}`
  (corrections rows like every session-level field).

## Matches (Phase 4)

All require auth (`401 not_authenticated` first, before validation) and operate on the calling
athlete's rows only; another athlete's session, match or tournament is `404 not_found`, never
`403`. Data category `matches` (`app/core/sharing.py`): private by default. A match is the
athlete's own report: it carries no load number and does not change the session's estimate.

`MatchIn` (create; also `SessionExtras.matches[]`):

| Field | Type | Rule |
|---|---|---|
| `score` | string or null (default null) | Null (or absent) when the athlete reported a result without a score (Phase 5 T0; a score is never invented). Otherwise 1-5 sets `\d{1,2}-\d{1,2}`, each with an optional tiebreak `(\d{1,2})`, separated by spaces, optionally ending in ` ret`; or exactly `ret` or `w/o`. Normalised before validation and stored normalised: lowercase, en/em dashes and minus signs -> `-`, commas -> spaces, spaces around `-` and before `(` removed, single spaces (`"6-4, 7-6 (5)"` -> `"6-4 7-6(5)"`, `"W/O"` -> `"w/o"`). At most 60 characters once normalised. |
| `result` | `won|lost|retired|walkover|unfinished`, required | A `w/o` score needs result `walkover`; a `walkover` has score `w/o` or null |
| `retired_by` | `self|opponent` or null (default null) | Who retired, only from the athlete's explicit words (Phase 5 T0). Allowed only when `result` is `retired` or the score is `ret` / ends in ` ret`; otherwise `422` (on `PATCH`, `422 invalid_match`) |
| `opponent_level` | string 1..40 or null | The athlete's words ("4.5", "UTR 8", "club"), stripped; never logged |
| `surface` | `Surface` or null | Null: the session's surface applies |
| `self_rating` | integer 1..10 or null | The athlete's rating of their own play |
| `tournament_id` | UUID or null | One of the athlete's tournaments, else `404` |

`MatchOut`: `id`, `session_id`, `session_date` (the session's date), `position` (order within
the session), `score` (null when no score was reported), `result`, `retired_by`,
`opponent_level`, `surface`, `self_rating`, `tournament_id`, `format`, `games_played`, `doubles`,
`created_at`, `updated_at`.

**Match detail (2026-12-04, migration 0030).** Three optional fields entered by hand, all null
until entered:

| Field | Type | Rule |
|---|---|---|
| `format` | `best_of_3|best_of_5|pro_set|tiebreak_sets|other` or null | How the match was played |
| `games_played` | integer 0..200 or null | Games played, as the athlete entered them (0 for a walkover). Never derived from `score` |
| `doubles` | boolean or null | `true` doubles, `false` singles, null not said |

They are accepted by `POST /sessions/{id}/matches` (body `MatchCreate` = `MatchIn` plus these
three), by `PATCH /matches/{id}` and, when a session is saved with matches, by `match_details`
on `POST /sessions`. They are **not** fields of `MatchIn`: `MatchIn` is the shape the parser
proposes (`SessionExtras.matches[]`) and is unchanged, so `extras.matches[]` rejects them. They
travel with the match under the `matches` category, like `score`.

### `POST /sessions/{id}/matches` -> `201 MatchOut`

Appends a match to the session (`position` = last position + 1, or 0; positions of deleted
matches are not reused). At most 10 per session (`422 too_many_matches`). Session not owned or
unknown -> `404`. Invalid body -> `422`.

### `PATCH /matches/{id}` -> `200 MatchOut`

Body: `MatchPatch`, any subset of the `MatchIn` fields, at least one. Only keys present are
applied; an explicit `null` clears a nullable field, including `score` and `retired_by`
(`result` cannot be null: `422`). The merged match is re-validated against the `MatchIn` rules
(`w/o` <-> `walkover`; `retired_by` only with result `retired` or a score ending in `ret`, so
changing the result or score away from a retirement needs `"retired_by": null` in the same
body): `422 invalid_match`, nothing stored. A new
`tournament_id` must be the athlete's (`404`). `position` and `session_id` are not patchable.
`format`, `games_played` and `doubles` (2026-12-04) are applied as sent, with no cross-field
rule. No corrections rows are written for matches.

### `DELETE /matches/{id}` -> `204`

Hard-deletes the match. Matches are also deleted with their session (cascade) and with the
account.

## Tournaments and brief (Phase 4)

Same auth and ownership rules as matches; data category `matches`.

`TournamentIn`: `name` (1..120, stripped), `start_date`, `end_date` (`>= start_date`, at most 31
days later; else `422`), `surface` (`Surface` or null), `location` (1..120 or null).
`TournamentOut`: those fields plus `id`, `created_at`, `updated_at`.

- `POST /tournaments` -> `201 TournamentOut`.
- `GET /tournaments?limit=20&offset=0` -> `200 TournamentListResponse` (`items`, `total`,
  `limit` 1..100, `offset`), newest `start_date` first.
- `GET /tournaments/{id}` -> `200 TournamentDetail` (below).
- `PATCH /tournaments/{id}` -> `200 TournamentOut`: `TournamentPatch`, any subset, at least one;
  `name`, `start_date`, `end_date` cannot be null (`422`); merged dates out of order or longer
  than 31 days -> `422 invalid_range`.
- `DELETE /tournaments/{id}` -> `204`: its matches stay with their sessions with
  `tournament_id` set to null (`ON DELETE SET NULL`).

`TournamentDetail` = `TournamentOut` +
- `matches` (`MatchOut[]`): matches linked by `tournament_id`, plus matches **not linked to any
  tournament** whose session is dated within `start_date..end_date`; ordered by session date,
  session creation, then `position`. A multi-match day lists every match of every session of that
  date.
- `sessions` (`TournamentSessionRef[]`: `id`, `session_date`, `sport`, `duration_min`,
  `session_rpe`, `surface`, `match_count`): the athlete's sessions dated within the range,
  oldest first.
- `brief` (`TournamentBrief`): deterministic facts only, **no AI text and no advice** (Phase 4
  decision 4):

```json
{
  "today": "2026-10-15",
  "as_of": "2026-10-15",
  "days_until_start": 5,
  "last_7_days": {
    "start": "2026-10-09", "end": "2026-10-15",
    "sessions": 2, "sessions_with_load": 2,
    "total_session_rpe_load": 870.0,
    "load_label": "Estimated session-RPE load (AU)",
    "confidence": 0.62, "source": "reported",
    "matches": 3
  },
  "last_28_days": {"start": "2026-09-18", "end": "2026-10-15", "...": "same shape"},
  "surface_exposure_28d": {"clay": 110.0, "hard": 90.0},
  "matches_on_this_surface_28d": 1,
  "previous_tournament": {
    "id": "5b1e2c3d-4f5a-4b6c-8d7e-9f0a1b2c3d4e", "name": "September Open", "start_date": "2026-09-01", "end_date": "2026-09-07",
    "matches": 4,
    "result_summary": {"won": 2, "lost": 1, "retired": 0, "walkover": 1, "unfinished": 0}
  },
  "stale_estimates": 0
}
```

- `today` is today in the athlete's timezone; `as_of` = the day before `start_date`, or today
  if that is earlier (so a brief viewed during or after the tournament still describes the days
  before it). `days_until_start` = `start_date - today` (0 on the first day, negative once
  started).
- Windows are the 7 and 28 days ending `as_of`, inclusive. `sessions` counts every session in the
  window (any sport); `matches` counts their matches. `total_session_rpe_load` is the **estimated**
  session-RPE load in AU summed by the load engine (`window_load`, engine 0.3.1, docs/LOAD_MODEL.md
  section 6.13) from the stored per-session estimates (a session without duration or RPE counts 0; `sessions_with_load` says how many had
  one). `confidence` is the value-weighted mean of every regional exposure confidence of the
  window's estimates (null when nothing was mapped); `source` is the least certain estimate
  source (null without sessions). A session without a stored estimate gets one first (as on
  `GET /load/weekly`); stale estimates are used as they are and counted in `stale_estimates`.
- `surface_exposure_28d`: tennis minutes per surface in the 28-day window (`duration_min`, else
  the sum of the activities' durations); sessions without a surface are not listed.
- `matches_on_this_surface_28d`: matches in the 28-day window whose surface (the match's, else
  its session's) equals the tournament's; null when the tournament has no surface.
- `previous_tournament`: the athlete's tournament with the latest `end_date` before this one's
  `start_date` (its matches counted as in `TournamentDetail.matches`), or null.

## Equipment (Phase 4)

Same auth and ownership rules; data category `training`. Display only (Phase 4 decision 5): no
reminders, no wear or injury claims; descriptor text ("restrung N hours ago") is the frontend's.

`EquipmentIn`: `kind` (`racket|strings|shoes`), `name` (1..80, stripped), `details`
(`EquipmentDetails` or null: `model`, `string_type` (1..80 each), `tension` (> 0, <= 90) with
`tension_unit` (`kg|lb`; both or neither), `size` (1..20); no other keys), `active` (default
true).

`EquipmentOut`: `id`, `kind`, `name`, `details`, `active`, `created_at`, `updated_at`,
`last_event` (`EquipmentEventOut` or null: the latest event of any kind by date, then creation),
`usage_minutes_since_last_event` (number or null): the sum of the athlete's logged **tennis**
minutes (`duration_min`, else the sum of the activities' durations) over sessions dated
**strictly after** the latest `restrung`, `replaced` or `started_using` event. Null for an
inactive item or one without such an event (`retired` does not reset the count). Equipment is not
linked to sessions: every active item counts every tennis session.
`EquipmentDetail` = `EquipmentOut` + `events` (newest first).

- `POST /equipment` -> `201 EquipmentDetail`.
- `GET /equipment` -> `200 EquipmentListResponse` (`items`: active first, then racket, strings,
  shoes, then oldest first).
- `GET /equipment/{id}` -> `200 EquipmentDetail`.
- `PATCH /equipment/{id}` -> `200 EquipmentDetail`: `EquipmentPatch` (`name`, `details`,
  `active`; at least one; `name`/`active` not null; `details` replaced whole, null clears;
  `kind` is fixed).
- `DELETE /equipment/{id}` -> `204` (its events go with it).
- `POST /equipment/{id}/events` -> `201 EquipmentEventOut`: `EquipmentEventIn` = `kind`
  (`restrung|replaced|started_using|retired`), `date` (not after today in the athlete's
  timezone, else `422 date_in_future`), `note` (<= 300, stripped, blank -> null; private, never
  logged). Recording `retired` does not change `active`.
- `DELETE /equipment/events/{id}` -> `204`.

## Sharing (Phase 5)

Binding defaults: docs/PROGRESS.md "Decisions" 2026-10-11 (Phase 5 defaults) items 1-8. Nothing
is shared by default. A **grant** is one owner athlete -> one grantee account, one role (`coach`,
`s_and_c`, `physio`, `guardian`, `family`, and from Phase 7b `clinician`, `nutritionist`, `sport_psychologist`, `athletic_trainer`), a list of data categories, a purpose label and an end date
(at most 365 days), revocable at any time. Roles are distinct (a physio grant gives a coach
nothing). Categories are named one by one; the health-adjacent ones (`wellness`, `soreness`) are
separate opt-ins and never implied by another category. Phase 5 accepts `training`, `load`,
`wellness`, `soreness`, `matches` (`GRANTABLE_CATEGORIES`); `journal` and `cycle` are a
validation `422` (no journal sharing yet; cycle data is out of scope). Phase 7b adds `clinical`
(sensitive) and `restriction_summary`, T2b adds `nutrition` (sensitive), and an optional
`team_id` that scopes a grant to one team (see "Team-scoped grants (Phase 7b)"). T2b's
`mental_health` (sport-psychology notes) is never grantable: naming it is a validation `422` for
every role, like `journal`.

Which grant role may hold which category (`ROLES_FOR_CATEGORY`, docs/PROGRESS.md P7-D3, P7-D25;
anything else is a validation `422` on create and `422 category_not_allowed_for_role` on PATCH):

| Grant role | training | load | wellness | soreness | matches | clinical | restriction_summary | nutrition |
|---|---|---|---|---|---|---|---|---|
| `coach` | yes | yes | yes | yes | yes | - | yes | - |
| `s_and_c` | yes | yes | yes | yes | yes | - | yes | - |
| `physio` | yes | yes | yes | yes | yes | yes | yes | yes |
| `athletic_trainer` | yes | yes | yes | yes | yes | yes | yes | yes |
| `clinician` | yes | yes | yes | yes | yes | yes | yes | yes |
| `nutritionist` | yes | yes | yes | - | yes | - | - | yes |
| `sport_psychologist` | - | - | yes | - | - | - | - | - |
| `guardian` | yes | yes | yes | yes | yes | - | - | - |
| `family` | yes | yes | yes | yes | yes | - | - | - |

`clinician`, `nutritionist`, `sport_psychologist` and `athletic_trainer` are adults-only roles
(an owner under 18 gets `403 adults_only`). The athletic trainer otherwise has the physio's
rights everywhere (including the exception digest); nutritionist and sport psychologist never
join the digest or send planning proposals. There is no "all data" value and no team-wide
grant: a team-scoped grant is still one owner -> one grantee. A coach can never require a grant (error copy says so).

All endpoints require the cookie (`401 not_authenticated` first) and act on the caller's own
grants only; there is no field through which anyone names another owner (an unknown body field is
a `422`). Another athlete's grant or link is `404 not_found`, never `403`. Logs carry ids only.

**Minors (13-17).** Only the athlete creates grants. A minor's `coach` / `s_and_c` / `physio`
grant starts `pending_guardian` and works only once approved by a guardian who holds an ACTIVE
guardian link (below) **at the time of each read**: if that guardian's link is cancelled (by
either side) the approval is cleared (`guardian_approved_by_user_id` / `guardian_approved_at`
null, stored `pending_guardian`; revoked grants keep their record) and the grant stays
`pending_guardian` until an active guardian approves it; a re-linked guardian must approve it
again (Phase 5 T5). A minor's
`guardian` grant (to an active guardian) needs no co-approval. A guardian can revoke or block
(revoke while pending) any coach / S&C / physio grant of a minor they are actively linked to,
but cannot create grants for the minor. Minor status is computed from date of birth in the
athlete's timezone at request time (not the stored `is_minor` flag), so the 18th birthday takes
effect at local midnight.

**Acceptance (launch final L3).** Creating a grant never says whether the email has an account,
and no grant goes live until its grantee accepts it (see `POST /sharing/grants` and
"Invitations" below). Every new grant starts `pending_acceptance`; accepting makes it `active`,
or `pending_guardian` for a minor's coach / S&C / physio grant (the guardian approval above then
applies unchanged, with the grant as it is at that point); declining makes it `declined`
(terminal). Grants made before launch final were backfilled as accepted (migration 0018).

**Status** (`GrantStatus`, effective at request time): `pending_acceptance`, `declined`,
`active`, `pending_guardian`, `revoked`, `expired` (derived: `now > ends_at`; a pending grant
past its end date reads `expired` and can no longer be accepted). `needs_review` is true for a live grant made while the
athlete was under 18 and not reviewed since their 18th birthday; any PATCH (even `{}`) records
the review. At 18 every guardian link ends (`turned_18`); coach / S&C / physio grants keep
working and are flagged; a grant still `pending_guardian` stays pending (denied) until the
now-adult athlete reviews it with a PATCH, which activates it. A `guardian`-role grant made while
the athlete was a minor **ends** at the 18th birthday (local midnight): status `expired`,
`ended_reason: "turned_18"` (Phase 5 T3), so an adult's parent keeps no silent access; it no
longer counts as the live grant to that person, so the athlete can share with them again
explicitly.

**`family` role (adults only; safeguarding follow-up).** An adult athlete shares with a parent
or other family member with role `family`: the grantee is any adult account (attached and
accepted like coach / S&C / physio), the same per-category opt-ins apply, no guardian link is
involved and the grant becomes `active` when accepted. It is how an athlete who
turned 18 re-grants a parent after the `guardian` grant ended. An owner under 18 cannot use it
(`422 family_not_applicable`); they use `guardian`. `authorize` rejects a `family` grant outright
while the owner is a minor, whatever its stored approval, and the owner's list shows it as
`revoked` (defence in depth, Phase 5 T5).

**Unknown stored values** (Phase 5 T5, fail closed). A grant row whose stored `role` or `status`
is not a known value is inactive everywhere: it allows nothing, is not live (PATCH `409`,
revoke allowed) and never blocks a new grant. `GET /sharing/grants` still lists it (never a
`500`) with status `revoked` and `role: null` when the stored role is unknown; unknown category
values in a row are dropped from `categories` and unlock nothing. The access log shows
`role: null` for a row whose grant's stored role is unknown.

### `GET /sharing/grants` -> `200 GrantListResponse`
Every grant the caller made (any status), newest first:

```json
{"items": [{
  "id": "5c1f...", "role": "coach", "categories": ["training", "load"],
  "purpose": "Autumn block", "grantee_display_name": "Coach Kim",
  "grantee_email_hint": "k***@club.example",
  "starts_at": "2026-10-11T12:00:00Z", "ends_at": "2027-01-09T12:00:00Z",
  "status": "pending_guardian", "digest": false, "needs_review": false,
  "guardian_approved_at": null, "revoked_at": null, "revoked_by": null, "ended_reason": null,
  "accepted_at": "2026-10-12T08:00:00Z", "declined_at": null, "team_id": null,
  "created_at": "2026-10-11T12:00:00Z", "updated_at": "2026-10-12T08:00:00Z"
}]}
```
`grantee_display_name` is set only once the grantee accepted (`accepted_at` not null); before
that (`pending_acceptance`, `declined`, or revoked / expired before acceptance) it is null, so
the list never tells the owner whether the email belongs to an account. `grantee_email_hint` is
the email the owner typed, masked (first character of the local part, then `***@` and the
domain): the address itself is not stored (only a keyed hash), so it cannot be shown as typed;
null for grants made before launch final.
`role` is null only for a row with an unknown stored role (see "Unknown stored values").
`revoked_by` is `athlete` or `guardian` (who revoked), or (Phase 7b) `team` when the grant ended
because a team membership ended (`ended_by_membership_id` set) or someone other than the athlete
revoked a team-scoped grant; null otherwise. `team_id` (Phase 7b) is the team a grant is scoped
to, null for a personal grant. `ended_reason` is
`turned_18` for a guardian-role grant that ended at the 18th birthday (status `expired`), null
otherwise. The grantee's email is never returned.

### `POST /sharing/grants` -> `201 GrantOut`
Body `GrantCreate`: `grantee_email`, `role` (what the grantee is to the athlete; it limits the
categories. A `sport_psychologist` grant, which may name `wellness` only, **also lets that
person write sport-psychology notes (`psych_note`) about the athlete**, which only the athlete
and that person can read: see "Records (Phase 7b)"), `categories` (1-7, unique, grantable,
allowed for the role: `ROLES_FOR_CATEGORY`, else a validation `422`), `purpose`
(1-120 characters after trimming), `ends_at` (timezone-aware; after now and `<= now + 365
days`), `digest` (default false; for minors it is part of what the guardian approves).
`starts_at` is now. Launch final: the caller's email must be verified (`403
email_not_verified`, checked first). Errors: `422 grantee_not_eligible` (the caller's own
email; for `guardian`: the grantee is not the caller's active guardian), `422
guardian_not_applicable` (`guardian` role by an adult),
`422 family_not_applicable` (`family` role by a minor),
`422 invalid_grant_period`, `409 grant_exists` (one live grant per grantee and scope), `422`
validation. Phase 7b: optional `team_id` (see "Team-scoped grants": `404` when the caller is not
an active member of that team; roles `guardian` / `family` with a `team_id` are a validation
`422`), and `403 adults_only` for an owner under 18 asking for a team-scoped grant, an
adults-only role (`clinician`, `nutritionist`, `sport_psychologist`, `athletic_trainer`), or
`clinical` / `restriction_summary` / `nutrition` (checked after the rate limit, before the
other rules).

**Launch final L3: neutral creation.** For `coach`, `s_and_c`, `physio` and `family` the answer
is always `201` with the same `GrantOut` shape (`status: "pending_acceptance"`,
`grantee_display_name: null`, `accepted_at: null`) whether the email is unknown, unverified,
belongs to an under-18 or deactivated account, or to a verified adult; the stored row differs
only in `grantee_user_id` (never returned), and the answer is never faster than
`GRANT_CREATE_MIN_RESPONSE_SECONDS` (0.3 s; best effort). `grantee_not_eligible` is now only the
caller's own email ("That's your own email. Enter the email of the person you want to share
with.") and, for `guardian`, a grantee who is not the caller's active guardian (the minor knows
their linked guardians, so this reveals nothing new). `409 grant_exists`: a live grant
(pending acceptance, pending guardian or active) to the same typed email, matched by its keyed
hash, so it too answers the same for known and unknown emails. Rate limited per owner, 20 per
24 hours, every attempt counted (`429 rate_limited`, "You've sent a lot of sharing invitations
today. Please try again later."). Order: `401`, `403 email_not_verified`, body `422`, `429`,
then the rules above.

The invitation is attached at once only to an active account with a **verified** email that
is 18 or older; that person, and only that person, gets one email after the response ("Someone
would like to share some of their training information with you on Zamor. Open the app to see
who it is and to accept or decline", linking to `{PUBLIC_BASE_URL}/shared`, no name and no data). An
unknown or unverified address is **never emailed** (no spam or side channel). At most one
invitation email per owner and address in 7 days (final review): an owner who withdraws and
invites again creates the grant each time, but the person is emailed once a week at most. Otherwise the
invitation waits under the email's keyed hash and is attached when an account with that
verified email exists (on verification, password reset or email change confirmation, or when
the person opens their invitations).

### `PATCH /sharing/grants/{id}` -> `200 GrantOut`
Any of `categories`, `ends_at`, `purpose`, `digest` (none may be null). Phase 7b: a category
the stored role may not hold (`ROLES_FOR_CATEGORY`) that is not already on the grant is
`422 category_not_allowed_for_role` (nothing applied); a widening change that leaves a grant of
an owner under 18 naming `clinical` / `restriction_summary` is `403 adults_only` (narrowing is
always allowed). `team_id` cannot be changed (it is not a field). `ends_at` stays within
`starts_at + 365 days`. A grant still `pending_acceptance` stays so (the person accepts it as it
is when they answer); a `declined` grant is `409 invalid_grant_state`. A change that widens the
grant (a new category, `digest` turned on, a later `ends_at`) needs a confirmed email (`403
email_not_verified`, nothing applied; L6 decision a); narrowing, `purpose` and `{}` never do. While the athlete is a minor, a change that widens a coach / S&C /
physio grant (a new category, `digest` turned on, a later `ends_at`) sends it back to
`pending_guardian` and clears the approval; narrowing keeps it active. A revoked or expired
grant (including a guardian-role grant ended at 18) is `409 invalid_grant_state`. The grant row
is locked (Postgres `FOR UPDATE`) while the PATCH is decided and written, like a guardian
approval, so an approval racing a widening PATCH either lands first and is then cleared by the
PATCH, or waits and is refused as changed: a widened grant is never left approved (hardening
H6, `tests/test_hardening_postgres.py`).

### `POST /sharing/grants/{id}/revoke` -> `200 GrantOut`
Stops sharing; the grantee is denied on the next request. Idempotent. Also withdraws an
invitation still `pending_acceptance`; a `declined` grant stays `declined`. The row is locked
(Postgres `FOR UPDATE`) like an acceptance, so a revoke racing an accept is never undone.

### `GET /sharing/summary` -> `200 SharingSummary`
`{"shared_with_count": 2, "pending_guardian_count": 1, "needs_review_count": 0,
"pending_acceptance_count": 1}` (`pending_acceptance_count`, launch final: invitations not yet
answered and not expired).
`shared_with_count` = people with at least one effective `active` grant: the "Shared with N
people" indicator, shown whenever it is above 0.

## Invitations (launch final L3)

The grantee's side of a grant. All three endpoints need the cookie and a **verified** email
(`401`, then `403 email_not_verified`). Before answering, waiting invitations addressed to the
caller's verified email are attached to the caller when the caller is 18 or older. Logs carry ids
only.

### `GET /sharing/invitations` -> `200 InvitationListResponse`
Grants addressed to the caller that wait for their answer and have not expired, newest first:

```json
{"items": [{
  "id": "5c1f...", "owner_display_name": "Ana", "role": "coach",
  "categories": ["training", "load"], "digest": false,
  "ends_at": "2027-01-09T12:00:00Z", "team_id": null, "created_at": "2026-10-11T12:00:00Z"
}]}
```
No purpose text, no email and nothing of the athlete's data.

### `POST /sharing/invitations/{id}/accept` -> `200 InvitationDecision`
Body `InvitationAcceptRequest` (required, accept "as seen", L6 decision b): what the invitation
list showed, `{"role": "coach", "categories": ["training", "load"], "digest": false, "ends_at":
"2027-01-09T12:00:00Z"}` (categories in any order; a missing field, a naive datetime or an
unknown field is a `422`). When the stored role, categories (as a set), `digest` or `ends_at`
differ (the athlete edited it after the list was read): `409 invitation_changed` "This
invitation has changed since you opened it. Please review it again." and it stays pending; the
client re-reads `GET /sharing/invitations` and asks again. Then
`{"id": "5c1f...", "decision": "accepted"}`. The grant becomes `active`, or waits for a
verified guardian's approval when the athlete is under 18 and the role is coach / S&C / physio.
Which one is **not** returned (it would tell an adult that the athlete is a minor); the athlete
appears in `GET /shared/athletes` once sharing is active. Not the caller's invitation (another
person's, unknown id, or not attached to the caller): `404`. No longer waiting (accepted,
declined, revoked, expired, a guardian-role grant ended at 18): `409 invalid_grant_state`. The
same athlete already shares with the caller through another accepted, live grant (e.g. invited
again under a second email): `409 grant_exists` ("This athlete already shares with you. You can
decline this one; they can edit the sharing you already have."). The grant row and the
athlete's row are locked while this is decided, so two invitations from one athlete accepted at
the same moment leave one live grant. Phase 7b: a stored grant that its owner (under 18) could
not have made, or (T2b) whose role may not hold one of its categories or that names a category
no grant may name, can only exist around the API and is `404`.

### `POST /sharing/invitations/{id}/decline` -> `200 InvitationDecision`
`{"id": "5c1f...", "decision": "declined"}`. Terminal: the owner sees `declined` (and still no
display name) and may invite the same email again. Same `404` / `409` rules as accept.

## Guardian links

Verification (decision 4; in-app substitute for "email plus", counsel to confirm): the minor
creates a one-time code, an adult account redeems it, the minor accepts, and the link becomes
active after a 48-hour cooling-off during which either side can cancel. **A link alone exposes
no data**: a guardian sees a category only through a `guardian` grant the minor makes. Link
statuses (`GuardianLinkStatus`, effective at request time): `pending_acceptance`, `cooling_off`,
`active` (derived from `active_from`), `cancelled` (`ended_reason` `cancelled_by_minor` or
`cancelled_by_guardian`), `ended` (`turned_18`, derived from the minor's date of birth and
timezone; `ended_at` is that local midnight). Cancelling a link also revokes the minor's
`guardian` grants to that guardian and clears that guardian's approval on every non-revoked
grant of the minor (they return to `pending_guardian`; a re-linked guardian must approve again).

### `POST /sharing/guardian-invites` -> `201 GuardianInviteCreated` (minor)
`{"code": "K7QM-3TXH-PWA9", "expires_at": "2026-10-18T12:00:00Z"}`. The code (12 symbols, about
59 bits) is shown **once**; only an HMAC-SHA256 hash keyed with the server secret is stored, and
it is never logged. Valid 7 days; a new invite closes the caller's earlier open ones. Adults:
`422 guardian_not_applicable`. Launch final: the caller's email must be verified (`403
email_not_verified`, checked first).

### `GET /sharing/guardian-links` -> `200 GuardianLinkListResponse` (minor)
`items[]`: `id`, `guardian_display_name`, `status`, `accepted_at`, `active_from`, `ended_at`,
`ended_reason`, `created_at`; newest first.

### `POST /sharing/guardian-links/{id}/accept` -> `200 GuardianLinkOut` (minor)
`pending_acceptance` -> `cooling_off` with `active_from = now + 48 h`. Other states:
`409 invalid_link_state`; someone else's link: `404`. Needs a confirmed email (`403
email_not_verified`; cancelling never does).

### `POST /sharing/guardian-links/{id}/cancel` -> `200 GuardianLinkOut` (minor)
Cancels a pending, cooling-off or active link (`409 invalid_link_state` once cancelled or ended).

### `POST /guardian/redeem` -> `201 GuardianMinorOut` (adult)
Body `{"code": "..."}` (case, spaces and dashes ignored). Launch final: the caller's email must
be verified (`403 email_not_verified`, checked right after authentication, before the rate limit
counts). The caller must be 18 or older
(`422 guardian_must_be_adult`, checked before the code). Unknown, used or expired code: `404`.
A live link between the same accounts: `409 guardian_link_exists`. A minor has **at most 2
guardians** pending acceptance, cooling off or active: a third redemption is `409
guardian_limit` ("This athlete already has 2 guardians linked or waiting, which is the most an
account can have. The athlete can remove one before another is added.") and the code stays
unused (cancelled and ended links do not count). Rate limited (Phase 5 T3): at most 10 attempts
per hour per user, plus per client IP when it is known (`app.api.deps.get_client_ip`, as for
login), counting every attempt whatever its outcome and checked before anything else (before
the age check): `429 rate_limited` with `Retry-After` and "Too many attempts. Please try again
later." Database-backed (`GUARDIAN_REDEEM_RATE_LIMIT_ATTEMPTS`,
`GUARDIAN_REDEEM_RATE_LIMIT_WINDOW_SECONDS`; see "Rate limits"). Creates a `pending_acceptance` link and returns it
with the minor's display name.

### `GET /guardian/minors` -> `200 GuardianMinorsResponse`
The caller's links that are not cancelled or ended: `link_id`, `minor_athlete_id`,
`minor_display_name`, `status`, `active_from`, `grants[]`. `grants` is filled only while the
link is `active`: the minor's live `coach` / `s_and_c` / `physio` grants (`id`, `role`,
`categories`, `grantee_display_name`, `status`, `digest`, `ends_at`, `is_you`; no purpose text).
`is_you` is true when the grantee is the caller (e.g. a parent who is also the minor's coach):
the caller can never approve that grant (another active guardian must; the UI says "You can't
approve sharing with yourself"). The minor's `guardian` grants to other guardians are not shown.

### `GET /guardian/minors/{minor_id}/proposals` -> `200 GuardianProposalListResponse`
Transparency for minors (safeguarding follow-up; SafeSport MAAPP: electronic communication with
a minor is open and copies a parent; NSPCC CPSU: no private 1:1 messages from staff to a young
person). A guardian holding an ACTIVE link to the minor reads **every** planning proposal sent
to that minor (`minor_id` is the minor's athlete id, `minor_athlete_id` in `GET /guardian/minors`;
any status, any proposer, including proposers who have since lost access), newest
planned date first: `items[]` of `GuardianProposalOut` = `id`, `proposed_by_display_name` (null
if that account was deleted), `title` (one of the fixed proposal titles, or "Planned session" for
a stored title outside the list), `planned_date`, `plan` (the stored structure as sent),
`status`, `created_at` (when it was sent). The minor's own plans, the session created on
acceptance and any adjustments are never included. **No grant from the minor is needed**: this
is the proposing account's message copied to the guardian, not the minor's data. For the same
reason it writes **no `access_log` row** (the access log records reads of the athlete's data,
and this returns only what another account sent). Unknown athlete, not the caller's minor, a
link pending acceptance, cooling off, cancelled or ended, or an athlete now 18: `404`. The
minor's proposal list tells them "Your guardian can see proposals sent to you." (frontend copy).

### `POST /guardian/grants/{id}/approve` -> `200 GuardianGrantView`
Needs a confirmed email (`403 email_not_verified`, checked first; revoking never does).
Body `GuardianApproveRequest` (required, content-bound approval): what the guardian saw in
`GET /guardian/minors`:

```json
{"categories": ["training", "load"], "digest": false, "ends_at": "2027-01-09T12:00:00Z"}
```

`categories` (1+ `DataCategory` values, order and duplicates ignored), `digest` (bool),
`ends_at` (timezone-aware datetime); missing fields or a naive datetime: `422` validation.
Requires an active link to the grant's owner and a coach / S&C / physio grant (else `404`). The
grant row is locked while it is checked. `409 invalid_grant_state`, with the grant left exactly
as it was (still pending, no approver), when:
- its effective status is not `pending_guardian` ("This sharing can't be changed in its current
  state.");
- its grantee is the caller (`is_you: true`): a guardian never approves sharing with themselves;
  the minor may still create the grant, and another active guardian approves it ("You can't
  approve sharing with yourself. Another guardian needs to approve it.");
- its stored categories (as a set), `digest` or `ends_at` differ from the body: the minor
  changed it after the guardian looked ("This sharing has changed since you opened it. Please
  review it again."). The client re-reads `GET /guardian/minors` and asks again.

### `POST /guardian/grants/{id}/revoke` -> `200 GuardianGrantView`
Revokes (or blocks, while pending) a linked minor's coach / S&C / physio grant. Same `404` rules.

### `POST /guardian/links/{id}/cancel` -> `200 GuardianMinorOut`
The guardian ends their own link. Same effects as the minor's cancel: the minor's `guardian`
grants to this guardian are revoked and every non-revoked grant this guardian approved loses the
approval (stored `pending_guardian`, `guardian_approved_by_user_id` / `guardian_approved_at`
cleared), so a later re-link revives nothing.

## Shared reads

Grantee side. Every data read goes through `app.core.permissions.authorize(db, viewer, owner,
category, *, now, endpoint)`, the single gate: allowed only for the owner or through a grant from
the owner to the caller that is stored `active`, has started, has not ended, names the category
and, for a minor owner, is backed by an ACTIVE guardian link as above. **Every denial is the same
`404 not_found` as an unknown athlete id** (no grant, pending acceptance, declined, pending
guardian, revoked, expired, another category, unbacked). Every allowed non-owner read writes one `access_log` row (viewer, grant,
category, endpoint, time) committed together with the read; a read that fails afterwards (e.g.
a `422` range) commits no row. Query validation (`start`, `limit`) is a `422` before the gate.

Responses reuse the owner's services, so numbers are identical to the owner's own endpoints, but
**free text never leaves through a grant** (it belongs to `journal`, not shareable in Phase 5;
this includes activity names written by the athlete and parser assumptions). Structured fields
that accept words are restricted in every non-owner payload (shared reads, digest, the coach's
comparison, guardian views; `app.core.redaction`, Phase 5 T5): an activity `canonical_id` that
is not an entry of the current knowledge base is null; `count_unit` is kept (normalised
lowercase) only when it is an allowed unit (`COUNT_UNITS`: serve(s), rep(s), sprint(s),
point(s), game(s), set(s), ball(s), lap(s), round(s), jump(s), throw(s), hit(s), shot(s),
stroke(s), return(s), volley(s), smash(es)), else `"count"`; every `unmapped[].reason` is the
fixed text of its `reason_code` (`no_match` "no confident knowledge-base match", `unknown_id`
"not a known activity", `missing_quantity` "missing quantity for the activity's base unit").
Owners see their own data unchanged on their own endpoints:

| Endpoint | Category | Response |
|---|---|---|
| `GET /shared/athletes` | - | `SharedAthletesResponse`: athletes with an effective grant to the caller (`athlete_id`, `display_name`, `grant_id`, `role`, `categories` (effective ones), `ends_at`, `is_minor`); `is_minor` is set only for the athlete's active guardian, null for everyone else. No date of birth. Not logged (no athlete data) |
| `GET /shared/athletes/{id}/sessions?limit=20&offset=0` | `training` | `SharedSessionListResponse`: `SharedSessionOut` items (session fields and `activities`) without `notes`, `original_text`, `parse_run_id`, corrections and matches; each activity's `name_raw` (the athlete's words) is replaced by the knowledge-base name when the activity is mapped to a known entry, else `"Unrecognised activity"`, and `assumptions` (parser text) is always `[]` (Phase 5 T3); unknown `canonical_id` null, `count_unit` allowlisted (Phase 5 T5) |
| `GET /shared/athletes/{id}/load/weekly?start=` | `load` | `WeeklySummary`, identical to the owner's `GET /load/weekly` except that every `unmapped[].name_raw` (the athlete's own words) is replaced by `"Unrecognised activity"` and every `unmapped[].reason` by the fixed text of its code (reason codes and session references unchanged; Phase 5 T3/T5). `structures` and `structure_reference` (engine 0.6.0) are included, as `regions` is |
| `GET /shared/athletes/{id}/wellness?start=&end=` | `wellness` | `WellnessRangeResponse` with every `note` null (ratings, `sleep_hours`, `comparison`, `sleep` as the owner sees them) |
| `GET /shared/athletes/{id}/soreness?start=&end=` | `soreness` | `SorenessRangeResponse` with every `note` null: area, side, ticks, training answer and the guidance reasons (codes and fixed text), never free text. Illness notes, health problems and measurements have no shared route. |
| `GET /shared/athletes/{id}/matches?limit=20&offset=0` | `matches` | `SharedMatchListResponse` (`MatchOut` items, newest session first) with `opponent_level` null (it can name a third party) |

2026-12-04 (migration 0030): nothing new is shared. `SharedSessionOut` gains `start_time` (it
travels with the session under `training`) and shared `MatchOut` items carry `format`,
`games_played` and `doubles` (they travel with the match under `matches`). `effort_legs`,
`effort_upper_body`, `effort_breathing`, `rpe_rated_at`, `rating_delay_hours`, `rating_recalled`,
`hours_since_previous_session`, `avg_hr_pct_of_max` and the profile's `max_heart_rate` and
`backhand` are in no shared payload (test-guarded in
`tests/test_session_profile_fields_sharing.py`).

`/shared/athletes` is the only route that lists athletes; it lists only those who currently
grant the caller something (test-guarded in `test_edge_auth.py` and `test_permissions.py`).

## Planning (Phase 5)

Decision 9 (docs/PROGRESS.md, 2026-10-11 Phase 5 defaults): group sessions are **proposals**,
not messages. A coach proposes a planned session to athletes who grant them `training`; each
athlete accepts it into their own log (as planned or with individual adjustments) or declines.
Athletes can also plan their own sessions. Planned vs actual compares the engine's estimate of
the plan with the logged session's estimate (docs/LOAD_MODEL.md section 10.2).

A **plan** is a `ParsedSession` (the parser's structure, e.g. from parsing the coach's own
description). It is structure only: `notes`, `clarification` and every activity's `assumptions`
are cleared before storage, every activity's `name_raw` is replaced by the knowledge-base
activity name when `canonical_id` is a known entry, else `"Activity"`, a `canonical_id` that is
not a knowledge-base entry is stored null, `count_unit` is kept only when it is an allowed unit
(see "Shared reads"), else `"count"` (Phase 5 T5; kind, quantities, intensity, RPE, side,
confidence and source are kept), and `session_date` is set to `planned_date`. This applies to
group proposals and own plans alike, so planning is not a free-text channel between accounts
(decision 5, AC5.6; safeguarding follow-up). A coach writes **no words** into a proposal: its
**title** is one of a fixed list (`ProposalTitle`, an `enum` in OpenAPI), exactly:
"Match preparation", "Technique session", "Serve practice", "Footwork and movement", "Fitness
session", "Strength session", "Recovery session", "Mixed session", "Practice match",
"Tournament week". Anything else is a `422` validation error on `title` (nothing stored or
logged; the response never echoes the submitted value). A stored proposal whose title is not on
the list (rows created before it) is shown to its athlete and the athlete's guardians as
"Planned session", so old rows cannot carry text either. Only the athlete's **own** plan has a
free title: 1-60 characters after trimming (`422` validation otherwise) that must pass
`app.safety.language.find_violations` (`422 invalid_plan`). A proposal to a minor, title
included, is also visible to the minor's active guardians
(`GET /guardian/minors/{minor_id}/proposals`). An athlete never sees the other recipients of a
group proposal.

All endpoints need the cookie (`401 not_authenticated` first). Permission rules, all through
`app.core.permissions` (every denial is `404 not_found`, never `403`; logs carry ids only):
- **Propose** (`authorize_proposal`): each named athlete must grant the caller `training` through
  an effective grant whose role is `coach` or `s_and_c` (for a minor: approved by a guardian with
  an ACTIVE link); a `physio`, `guardian` or `family` grant is the same 404 as no grant (no log
  row). Writes
  an `access_log` row per athlete (category `training`, endpoint `planning.propose`), so the
  athlete sees it under "who viewed what". One athlete failing (unknown, no grant, pending,
  revoked, expired, another category, unbacked, or the caller themselves) makes the whole request
  a 404 and nothing is stored (no proposal, no log row).
- **Coach views of recipients** (`GET /planning/groups`, the withdraw response): a recipient's
  `display_name`, `status` and `decided_at` are shown only while the athlete grants the caller
  `training` (each shown recipient is an `access_log` row, endpoint `planning.groups`); otherwise
  they are null (the coach keeps only the athlete id they supplied).
- **Comparison** for the proposing coach: only their own proposal, through `load` (logged,
  endpoint `planning.comparison`).
- **Lapsed proposer**: an open proposal whose proposer no longer holds an effective `training`
  grant with role `coach` or `s_and_c` (revoked, expired, blocked by a minor's guardian, or
  since re-granted only as `physio` / `family`) is hidden from the athlete's lists and is a 404
  to accept or decline. Answered proposals stay visible to the athlete.

Statuses (`PlanStatus`): `proposed` (open), `accepted`, `declined`, `withdrawn` (by the coach
while open). Only `proposed` can be answered (`409 invalid_plan_state`: "This planned session
has already been answered or withdrawn."); answering is atomic (a conditional update), so two
concurrent answers cannot both succeed.

`PlannedSessionOut` (athlete view): `id`, `title` (own plan: as written; proposal: a fixed
title or "Planned session"), `planned_date`, `plan` (`ParsedSession`),
`status`, `is_own` (own plan vs proposal), `proposed_by_display_name` (null for own plans),
`accepted_session_id` (null until accepted, or if that session was deleted), `decided_at`,
`created_at`, `updated_at`.

### `POST /planning/groups` -> `201 GroupPlanOut` (coach)
Needs a confirmed email (`403 email_not_verified`, checked first; withdrawing never does).
Body `GroupPlanCreate`: `title` (one of the fixed proposal titles above), `planned_date`, `plan`
(`ParsedSession`), `athlete_ids` (1-50,
unique; `422` otherwise). Creates one `group_plans` row and one `proposed` planned session per
athlete. `GroupPlanOut`: `id`, `title`, `planned_date`, `plan` (stored form), `withdrawn_at`,
`recipients[]` (`planned_session_id`, `athlete_id`, `display_name`, `status`, `decided_at`;
sorted by display name), `created_at`, `updated_at`. Errors: `422` validation (a title outside
the list, checked before any permission), `404` as above.

### `GET /planning/groups` -> `200 GroupPlanListResponse` (coach)
The caller's groups, newest planned date first, with recipients as described above.

### `POST /planning/groups/{id}/withdraw` -> `200 GroupPlanOut` (coach)
Every still-`proposed` recipient becomes `withdrawn` (`decided_at` = now); accepted and declined
answers stay (an accepted session is the athlete's own). Sets `withdrawn_at` once; idempotent.
Another account's group: `404`.

### `POST /planning/plans` -> `201 PlannedSessionOut` (athlete)
Body `PlanCreate`: `title`, `planned_date`, `plan`. The caller's own plan (`is_own: true`,
`status: proposed`), stored in the same structure-only form as a proposal. Errors: `422
invalid_plan` (title), `422` validation.

### `GET /planning/plans?start=YYYY-MM-DD&end=YYYY-MM-DD` -> `200 PlannedSessionListResponse`
The caller's planned sessions dated `start..end` (inclusive, at most 92 days, else `422
invalid_range`): own plans and proposals, any status, except open proposals from a lapsed
proposer. Ordered by planned date, then creation.

### `GET /planning/proposals` -> `200 PlannedSessionListResponse` (athlete)
Open (`proposed`) proposals to the caller from other accounts that still have access, by planned
date. (Not called an "inbox": it is not a message channel.)

### `POST /planning/proposals/{id}/accept` -> `201 PlanAcceptResponse` (athlete)
Body `PlanAcceptRequest` (all optional): `session_date` (default: the planned date),
`adjustments` (a full `ParsedSession`: the athlete's edited version; default: the stored plan),
`original_text` (1-4000 characters; default `"Planned session: <title>"` with the title as the
athlete sees it, or just `"Planned session"` when a proposal's title is redacted). Works for
proposals and
own plans. Creates a normal session owned by the caller through the same service as `POST
/sessions` (source `reported`, load estimate computed and stored as usual; the adjustments'
`notes` stay on the athlete's own session and, like all session notes, never leave through a
grant) and, in the same transaction, marks the plan `accepted` and links `accepted_session_id`.
Response: `{"plan": PlannedSessionOut, "session": SessionDetail}`. Errors: `404` (not the
caller's, or a lapsed proposer), `409 invalid_plan_state`, `422` validation.

### `POST /planning/proposals/{id}/decline` -> `200 PlannedSessionOut` (athlete)
`proposed` -> `declined`. Same `404` / `409` rules.

### `GET /planning/proposals/{id}/comparison` -> `200 PlannedVsActual`
`planned_vs_actual(stored plan, the accepted session's stored estimate, kb)` from
`app.load_engine.planning` (docs/LOAD_MODEL.md section 10.2): session-RPE loads, differences,
`change_pct`, per-region planned/actual with confidences, both sources, `planned_regional`,
`actual_stale`, versions, unit AU, label "Estimated". For the plan's athlete (own plans and
proposals), and for the coach who proposed it through an effective `load` grant (logged). `404`
when the plan is not `accepted`, its session was deleted, or the caller is anyone else. Contains
no athlete free text (the actual side carries numbers only); for the coach, every
`planned_regional.unmapped[]` item carries `name_raw` "Activity" and the fixed reason text. Copy describes the comparison
("estimated about 20% more than planned"), never "missed", "failed" or "exceeded".

## Coach digest

### `GET /coach/digest?start=YYYY-MM-DD` -> `200 CoachDigestResponse`
The coach exception digest (decision 8; docs/LOAD_MODEL.md section 10.3) for the week
`start..start+6` (`start` validated as for `GET /load/weekly`; `422` when missing). Included:
every athlete with an effective grant to the caller naming `load` whose role is `coach`,
`s_and_c` or `physio` **and** that has `digest: true` (a `guardian` or `family` grant never
includes the athlete). The `digest` option applies to every owner, adult or minor (2026-10-11
review decision; before it, adults were included without it); for a minor the grant is, like
every minor's grant, approved by a verified guardian. Each included athlete's week is read through `authorize` (`access_log` row,
category `load`, endpoint `coach.digest`) and computed exactly as `GET /shared/.../load/weekly`;
`digest_entries` keeps only athletes with at least one observation. Response: `start`, `end`,
`threshold_pct` (30, a presentation threshold for "worth reviewing", never a risk threshold),
`items[]` (`athlete_id`, `display_name`, `entry`: the engine's `DigestEntry` with fixed-template
observations, confidence, source, versions; a region observation reads "{Region}: estimated
exposure above (below) the previous week", with no percentage since 2026-12-04, while its `pct`
field is unchanged; the weekly-total sentence keeps "about N%"). Items are in the engine's order (by athlete id),
never ranked by size of change. Text is deterministic and descriptive, passes the safety
checker, and contains no athlete free text. An account with no such grants gets `items: []`.

## Access log

### `GET /sharing/access-log?limit=50&offset=0` -> `200 AccessLogResponse`
"Who viewed what", the owner's own rows, newest first: `items[]` (`id`, `viewer_display_name`
(null if that account no longer exists), `role` (of the grant used), `category`, `viewed_at`),
`total`, `limit` (1-100), `offset`. Minors see their own log too. The log is append-only: no
route updates or deletes it (route inventory test) and the ORM refuses updates and deletes,
including bulk statements; the one exception is account deletion, which sets the deleted
viewer to null (`viewer_display_name` null) and changes nothing else (see "Account").

## Organizations and teams (Phase 7b)

Binding decisions: docs/PROGRESS.md "Phase 7b ... plan (2026-10-28)" P7-D1..P7-D11. DTOs:
`backend/app/schemas/teams.py`. Tables: docs/DATA_MODEL.md "Phase 7b".

Rules for every endpoint in this section and in "Records (Phase 7b)":
- Cookie required (`401 not_authenticated`), then **adults only**: a caller under 18 (age from
  date of birth in their timezone, at request time) gets `403 adults_only` before the body is
  read. Writes also need a verified email (`403 email_not_verified`, after `adults_only`), except
  those that only narrow: declining an invitation, ending a membership and deleting a record
  lineage about oneself. Then body validation (`422`), then the rules of the endpoint.
- **Membership is not consent.** Nothing here returns athlete data. Admins, managers and staff
  see roster names, roles and statuses only; reading an athlete's data still goes through
  `authorize` and an explicit grant (docs/API.md "Shared reads").
- An organization, team, membership or invitation the caller may not see is `404 not_found`,
  never `403` (the same answer as an unknown id). Logs carry ids, roles and statuses only (never
  names or emails).
- Role names (`TeamRole`): `org_admin` (organization-wide; its membership has no team),
  `team_manager`, `coach`, `s_and_c`, `physio`, `clinician`, and from T2b `nutritionist`,
  `sport_psychologist`, `athletic_trainer` (staff, invited by an `org_admin` or `team_manager`
  only, inviting nobody themselves), `athlete`. One non-ended
  membership per person per team.
- "Membership" in the visibility rules below means a stored `active` or `suspended` row. A
  waiting invitation shows the invited person nothing of the team except the invitation itself
  (`GET /memberships/invitations`); `GET /teams/{id}` and the roster are `404` to them until they
  accept. "Acting" rights (inviting, managing, seasons) need an `active` membership, or an
  active `org_admin` membership of the organization.
- **Minor subjects (P7-D12).** Invitations never attach to an account under 18, so a minor never
  becomes a member through the API. A membership of a person under 18 that exists anyway (written
  around the API) is left out of every roster and is `404` to suspend, reinstate or end for
  everyone but that person (who gets `403 adults_only` like every minor caller).

### `POST /organizations` -> `201 OrganizationOut`
Body `OrganizationCreate`: `name` (1-120), optional `first_team_name` (1-80). Any verified adult;
the caller becomes the organization's `org_admin` (P7-D7) and its first team is created in the
same transaction. `422 name_not_allowed` for contact details in either name (nothing stored).
If that admin later deletes their account the organization stays, with its teams, seasons and
members, but without an admin (open question, P7-D16): nobody can add teams to it; its team
managers keep managing their teams.

### `GET /organizations` -> `200 OrganizationListResponse`
Organizations where the caller has a non-ended membership, each with the teams the caller can
see (`is_admin` true for an active `org_admin`: every team).

### `POST /organizations/{org_id}/teams` -> `201 TeamOut`
Body `TeamCreate` (`name`). `org_admin` of that organization only; anyone else `404`.

### `GET /teams` -> `200 TeamListResponse`
The team switcher: teams with a non-ended membership of the caller, plus every team of an
organization they administer; `my_role`, `my_membership_id`, `my_status` per team.

### `GET /teams/{team_id}` -> `200 TeamOut`
`404` unless the caller has a non-ended membership of the team or administers its organization.

### `POST /teams/{team_id}/seasons` -> `201 SeasonOut` / `GET /teams/{team_id}/seasons` -> `200 SeasonListResponse`
Body `SeasonCreate` (`name` 1-60, `starts_on`, `ends_on` on or after it, at most 366 days).
Create: `org_admin` or the team's active `team_manager`. List: any active member or an
`org_admin` (a suspended member gets `404`). Anyone else `404`.

### `GET /teams/{team_id}/members` -> `200 TeamRosterResponse`
Active and suspended members (any staff role or `org_admin`) see every row, including waiting
invitations (`display_name` null). `email_hint` only for an `org_admin`, a `team_manager` or the
invitation's sender. An `athlete` member sees the staff rows and their own row only: membership
never shows an athlete to another athlete, and never shows them an invitation. Ended rows are
listed with `valid_to`; invitations that ended unanswered (declined, withdrawn, expired) are not
roster rows. Order: role (`TeamRole` order), then display name.

### `POST /teams/{team_id}/invitations` -> `201 MembershipInvitationSent`
Body `MembershipInvitationCreate`: `email`, `role` (never `org_admin`). Who may invite
(`INVITABLE_BY`, P7-D7): `org_admin` and `team_manager` any invitable role, `coach` `athlete`
only; anyone else `404`. **Enumeration-neutral** like grant invitations (launch final L3): the
answer is the same `201` (`status: "invited"`, `email_hint`) whether the email is unknown,
unverified, under 18, deactivated or a verified adult; never faster than
`GRANT_CREATE_MIN_RESPONSE_SECONDS`. The invitation attaches only to an active, verified,
adult account (one email after the response, no names, no data); otherwise it waits under the
email's keyed hash (label `athleteos/team-invite-email/v1`) and attaches when such an account
exists (on email verification, password reset or email change, and whenever the person opens
their team invitations), and never to an account that already has a non-ended membership of
that team. It **never** attaches to a minor's account (indistinguishable from an unknown email,
P7-D9). The email (template `team_invitation`) names no person, organization or team and links
to `{PUBLIC_BASE_URL}/teams`; at most one per team and address in 7 days. Attaching never
changes the row's `updated_at`. Expires 14 days after creation (it then reads `ended`,
reason `expired`, and the same email can be invited again). `409 membership_exists` only when the hash matches a
non-ended membership or waiting invitation of the same team (same answer for known and unknown
emails; message "This address already has an invitation or membership on this team."). Rate
limited per inviter (`429 rate_limited`). The response-time floor applies to every answer after
the rate limit, the `404` and `409` refusals included.

### `GET /teams/{team_id}/invitations` -> `200 MembershipInvitationSentListResponse`
`{items: [MembershipInvitationSent]}`, newest first. Waiting invitations of the team: all of them
for `org_admin` / an active `team_manager`, the caller's own for an active `coach`; `404` for
anyone else.

### `POST /teams/{team_id}/invitations/{id}/withdraw` -> `200 MembershipInvitationSent`
The sender, an `org_admin` or an active `team_manager` (anyone else, an accepted membership's id
or an id of another team: `404`). Status `ended`, reason `withdrawn`. Not waiting:
`409 invalid_membership_state`.

### `GET /memberships/invitations` -> `200 MembershipInvitationListResponse`
Invitations addressed to the caller (attached first, as for grant invitations) that still wait:
organization and team name, role, sender's display name, `expires_at`. No email.

### `POST /memberships/invitations/{id}/accept` -> `200 MembershipOut`
**No body**: the role is the invitation's, never the client's (invitations are immutable; a
changed invitation is a new one). Status `active`, `valid_from` = now. Not the caller's: `404`.
No longer waiting: `409 invalid_membership_state`. Already a member: `409 membership_exists`.

### `POST /memberships/invitations/{id}/decline` -> `200 MembershipInvitationDecision`
Status `ended`, reason `declined`. Same `404` / `409` as accept. Needs **no verified email**
(declining only narrows; review fix G).

### `GET /memberships` -> `200 MembershipListResponse`
The caller's own memberships, any status (an invitation attached to them included, with status
`invited`, or `ended` once declined or expired). Active first, then suspended, invited, ended;
newest first within each.

### `POST /memberships/{id}/suspend` and `/reinstate` -> `200 MembershipOut`
`org_admin` or the team's active `team_manager` (anyone else `404`). Their own membership, a
membership that is not `active` (suspend) / `suspended` (reinstate), or an `org_admin`
membership: `409 invalid_membership_state`. While suspended, the member's team-scoped grants (as
owner or grantee) are not effective (P7-D4) but are not revoked: `authorize` and
`GET /shared/athletes` require both memberships to be stored `active`
(`app.core.permissions.team_scope_active`); the owner's grant list still shows the grant's own
status. Reinstating makes them effective again. A suspended member still sees the team and its
roster and may leave.

### `POST /memberships/{id}/end` -> `200 MembershipEndResponse`
By the member (`ended_reason: "left"`), or an `org_admin` / the team's active `team_manager`
(`removed`); anyone else `404`. Needs **no verified email** (ending only narrows what is
shared; review fix G). In **the same transaction** (P7-D8, AC7b.6): status `ended`,
`valid_to` = now, and every live grant (not revoked, declined or expired) with that `team_id`
where the member is owner or grantee becomes stored `revoked` (`revoked_at` = now, `revoked_by_user_id` = the caller,
`ended_by_membership_id` = this membership). Personal records stay with the athlete
(`records.athlete_id` never changes). Response: the membership, `grants_ended_count`, and
`transition_report` when the caller ended their own `athlete` membership. Ending the only active
`org_admin`: `409 last_org_admin`. Already ended: `409 invalid_membership_state`.

### `GET /memberships/transition-reports` -> `200 TransitionReportListResponse`
### `GET /memberships/transition-reports/{membership_id}` -> `200 TransitionReportOut`
The caller's reports **as an athlete**: one per ended membership (their own, or a staff
member's) that revoked at least one of the caller's grants, plus their own ended athlete
memberships. Each lists `grants_ended` (grantee display name, role, categories, `was_until`,
`ended_at`), `summaries_no_longer_visible` (restriction summaries about the caller that a
recipient could see before the end and no longer can: recipient name, the summary's `ends_at`)
and the fixed `records_note` ("Records written in this team's context stay part of your record.
This team's staff can no longer see them through this team, but anyone who wrote a record keeps
access to what they wrote. You can delete any record about you."). A member whose account was
deleted after the end is named null ("a deleted account"); the report and the `team` label of
the grants it revoked stay (review fix M). Computed from stored rows
(`grants.ended_by_membership_id`, `records`, `restriction_summary_recipients`); nothing is
copied. A grantee is named only if they had accepted the grant (as in `GET /sharing/grants`).
T3: a summary is listed when it was approved before the end, was not superseded or archived
before it, its `ends_at` (athlete's timezone) was on or after the end's day, it names the
recipient, and the end revoked that recipient's grant naming `restriction_summary` (one item per
summary and recipient, soonest `ends_at` first). Psych notes and every other record type never
appear. Another person's report: `404`. Each read writes an `audit_events` row
(`transition_report_read`, the caller's athlete as subject).

### Team-scoped grants (Phase 7b)
`GrantCreate` has `team_id?` (null: a personal grant, exactly as before). With a `team_id`: the
role must be `coach`, `s_and_c`, `physio`, `clinician`, `nutritionist`, `sport_psychologist` or
`athletic_trainer` (validation `422` otherwise), the caller
must be an active member of that team in any role (`404` otherwise) and the grantee, when they
accept, an active member in a staff role (`409 team_membership_required` otherwise, it stays
pending). **Role match (T3, P7-D32):** a team-scoped grant's `role` must equal the grantee's
membership role in that team (a team nutritionist there can only receive a `nutritionist`
grant). Create answers exactly as for any other address (review fix D, supersedes P7-D37: the
answer never depends on whether the typed email belongs to a team member, or in which role); on
accept, no active membership in the grant's role is `409 team_membership_required` (it stays
pending); on every read
(`app.core.permissions.team_scope_active`, used by `authorize`, the records service and
`GET /shared/athletes`) a stored grant whose role differs from the grantee's active membership
role allows nothing. Personal grants keep the owner-chosen role. One live grant per person **and scope**: a personal grant and a team-scoped grant to
the same person (or grants in two teams) can coexist; `grant_exists` compares within one scope.
A stored grant that such a rule refuses for a minor owner is `404` to the grantee who tries to
accept it (P7-D12) and never allows anything. The grant is
effective only while both memberships are active; ending either membership revokes it (above).
`GrantOut`, `InvitationOut` and `SharedAthleteOut` gain `team_id` (null for a personal grant).
A team-scoped grant, a grant in an adults-only role and any grant naming `clinical`,
`restriction_summary` or `nutrition` are refused for an owner under 18 (`403 adults_only`). Existing shared
reads (sessions, load, wellness, soreness, matches) do not look at `team_id`; it scopes records
and the grant's lifetime only (P7-D4).

## Records (Phase 7b)

The shared record: versioned notes about an athlete, owned by that athlete (P7-D1). DTOs:
`backend/app/schemas/records.py`; tables: docs/DATA_MODEL.md "Phase 7b". The general rules of
"Organizations and teams (Phase 7b)" apply (cookie, `403 adults_only` for a minor caller,
verified email for writes, `404` for anything the caller may not see). Additionally (P7-D12),
when the **subject** athlete is under 18, every caller other than that athlete gets `404`
exactly as for an unknown athlete, never `403`, so no adult learns an athlete's age.

Record types and their category (`category_of_record_type`):

| `record_type` | Category | Who creates (P7-D6) | Gated by `CLINICAL_NOTES_ENABLED` |
|---|---|---|---|
| `practice_note` | `training` | the athlete (own) or a grantee with role `coach` / `s_and_c` and a live `training` grant | no |
| `clinical_note` | `clinical` | a grantee with role `physio` / `clinician` and a live `clinical` grant; never the athlete | **yes** |
| `restriction_summary` | `restriction_summary` | a grantee with role `physio` / `clinician` and a live `clinical` grant | no |
| `nutrition_note` (T2b) | `nutrition` | a grantee with role `nutritionist` and a live `nutrition` grant; never the athlete | no |
| `psych_note` (T2b) | `mental_health` (never grantable) | a grantee with role `sport_psychologist` and a live grant (by least privilege it names `wellness`); never the athlete | **yes** |

T2b: wherever this section says `physio` (create, read, recipients), `athletic_trainer` has the
same rights. Readers by role besides the athlete and the author (`READER_ROLES_FOR_RECORD_TYPE`;
each also needs a live grant naming the type's category in the record's team scope):
`practice_note`: coach, s_and_c, physio, athletic_trainer, clinician; `clinical_note`: physio,
athletic_trainer, clinician; `restriction_summary`: named recipients among coach, s_and_c,
physio, athletic_trainer, clinician; `nutrition_note`: nutritionist, physio, athletic_trainer,
clinician; `psych_note`: **nobody** (author and athlete only; never in another person's list,
timeline, search, count, export or transition report). No role reads another discipline's
notes by default: a nutritionist or sport psychologist never reads practice notes, clinical
notes or restriction summaries, and only the author and the athlete read psych notes. Payloads:
`NutritionNotePayload` / `PsychNotePayload`, `text` 1-8000 characters (like clinical notes).

A team-scoped record (`team_id` set) needs the author's grant to have the same `team_id` and the
author to be an active staff member of that team; a personal record (`team_id` null) a grant with
no team. The athlete may write a team-scoped practice note for a team they are an active member
of.

Who reads (P7-D1, D2, D4, D5): the athlete reads every non-draft version about them; the
author reads every version they authored (also after their grant ended); a draft is visible to
its author only. Anyone else reads only the current `approved` version, through `authorize` with
the record's category and a live grant in the same team scope (an `access_log` row per read), and
for a `restriction_summary` only as a named recipient while `today <= ends_at` and the summary is
neither superseded nor archived. Roles `guardian` and `family` never read records; `org_admin`
and `team_manager` read nothing by role (AC7b.3). Every allowed and denied read of an existing
record writes an `audit_events` row (no content). Every response carries `source` (`reported`)
and `confidence` (1.0) for human-written records.

T3 detail (P7-D34..D42):
- "Non-draft" means a version that was **ever approved** (`approved_at` set: `approved`,
  `superseded` after approval, `archived`). A draft that a newer draft replaced is stored
  `superseded` but was never approved; like every draft it is shown to its author only (and is
  never in the athlete's export).
- A read by anyone but the subject athlete (an author's read included) writes one
  `audit_events` row: `record_read`, outcome `allowed` or `denied`, a reason code (`author`,
  `grant`, `no_grant`, `not_current`, `not_recipient`, `summary_ended`, `psych_note`,
  `athlete_note`, `draft`, `minor_subject`, `unknown_type`), never content. The athlete's own
  reads are not audited (as `authorize` logs no row for the owner); an unknown id writes nothing.
  A list audits each item it returns and writes one `access_log` row per record type and team
  scope it shows through a grant; items it leaves out are not reads and are not audited.
- Writes are audited as `record_create`, `record_revise`, `record_approve`, `record_archive`,
  `record_draft_delete` and `record_delete_all_versions` (reason: the record type).
- `is_latest` is relative to what the caller may see: for a grantee or recipient the approved
  version is always the latest (a pending draft is never hinted at); for the athlete, among the
  versions ever approved.
- A record type this server does not know (a stored value written around the API) is shown to
  nobody and cannot be revised, approved or archived (fail closed).

**`CLINICAL_NOTES_ENABLED`** (default `false`; production stays `false` until counsel and the
security review sign off): while false, `POST /records` with `record_type: "clinical_note"`
or (T2b) `"psych_note"`, a revision of either and approving a draft of either all answer
`404 not_found` (after body validation; nothing stored), and `GET /records/capabilities`
returns `clinical_notes_enabled: false` so the client hides both editors (AC7b.8). Existing
clinical and psych notes stay readable to their athlete and author; nothing else changes.

### `GET /records/capabilities` -> `200 RecordCapabilities`
`{"clinical_notes_enabled": false}`.

### `POST /records` -> `201 RecordOut`
Body `RecordCreate`, discriminated by `record_type`: `PracticeNoteCreate` (`athlete_id` optional:
null means the caller), `ClinicalNoteCreate`, `RestrictionSummaryCreate`; each with `team_id?`,
`event_at` (timezone-aware) and the type's `payload`. Stored as version 1, status `draft`,
author = caller. There is no field for the author, approver, status, version, lineage, category,
sensitivity, `source` or `confidence`: any of them is a `422` (unknown field). Errors: `404`
(unknown athlete, no write right, team scope mismatch, clinical note while the setting is off),
`404` also for a minor subject (see above), `409 team_archived` (the team is archived; asked
only after the write right is established), `422 invalid_event_time`, `422 invalid_recipients`,
`422 invalid_summary_period`, `422` validation.

### `GET /records?athlete_id=&team_id=&record_type=&status=&from=&to=&q=&limit=20&offset=0` -> `200 RecordListResponse`
The caller's readable records, newest `event_at` first; one item per lineage (the athlete's
current non-draft version, an author's latest version, a grantee's approved version). Without
`athlete_id`: records about the caller. This is also the athlete page **timeline** (`from` /
`to`, dates in the athlete's timezone, at most 366 days) and **search** (`q`, 1-100 characters,
case-insensitive match on note text and summary lines of readable versions only). `total` counts
only readable items, so a hidden type leaks no count. **Never `404` because of `athlete_id`**
(review fix C, supersedes P7-D38): an unknown athlete, an athlete under 18 (P7-D12) and an
athlete the caller may read nothing of all answer `200` with `items: []`, `total: 0`, so the
answer never tells them apart. `from` after `to`, or more than 366 days: `422 invalid_range`.

### `GET /records/{id}` -> `200 RecordOut`
One version by id, if the caller may read that version. A recipient's view of a restriction
summary has `payload.recipients: null` and `event_at` = `effective_from` at 00:00 UTC (the time
the author entered is never shown to a recipient; review fix H). Anything else: `404`.

### `GET /records/{id}/versions` -> `200 RecordVersionListResponse`
Versions of the lineage the caller may read, newest first: the author all of theirs, the athlete
the non-draft ones, a grantee or recipient only the current approved one. `{id}` itself must be
a version the caller may read (review fix B): another author's draft id, or for a grantee a
superseded or pending version's id, is `404` exactly like an unknown id (audited as a denied read
of that id).

### `POST /records/{id}/revisions` -> `201 RecordOut`
Body `RecordRevision` (`record_type`, `base_version`, `event_at`, `payload`). Lineage author
only, while they still hold the write right. Creates version n+1 as a draft; a previous draft
becomes `superseded`; the approved version stays visible until n+1 is approved (AC7b.5).
`409 record_version_conflict` (`base_version` not latest), `409 invalid_record_state`
(archived), `422 record_type_mismatch`. Order: `404` (not the author, no write right any more,
the setting off for either type), then `422 record_type_mismatch`, then `409`.

### `GET /records/{id}/share-preview` -> `200 RestrictionSharePreview`
Author only, for a `restriction_summary` draft: exactly who will see it (recipients' display
names and grant roles), which fields (`fields_shown` = `SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS`:
exactly every field of `RestrictionSummaryOut` a recipient receives, top-level fields then
`lines`, `effective_from`, `ends_at`; `payload.recipients` is always null for them and is not
listed; never a clinical note), the lines and `effective_from` / `ends_at`, and whether
every recipient is still eligible (a recipient's `role` is that of their live grant, null when
none). The client shows this before the author confirms
(P7-D11 copy: "Coaches see only these lines."). A read: no verified email needed, no row lock. Not a
restriction summary: `404`; not a draft: `409 invalid_record_state`.

### `POST /records/{id}/approve` -> `200 RecordOut`
Body `RecordApproveRequest`: `version` (as seen) and, for a restriction summary only, `share`
(`recipient_user_ids`, `effective_from`, `ends_at` as shown by the preview). The author approves
their own draft (`approved_by` = caller, `approved_at` = now); the previously approved version
becomes `superseded` in the same transaction. Errors: `409 record_version_conflict`,
`409 invalid_record_state`, `422 share_confirmation_required`, `409 summary_changed`, `404`
(clinical note while the setting is off). T3: the author must still hold the write right
(`404` otherwise); a summary whose `ends_at` has passed is `422 invalid_summary_period`.

### `POST /records/{id}/archive` -> `200 RecordOut`
The lineage's author (or the athlete for a practice note they authored): the approved version
becomes `archived` and the lineage takes no further versions. Recipients and grantees stop
seeing it at once. `409 invalid_record_state` without an approved version. T3: an open draft of
the lineage becomes `superseded` too; archiving needs no live grant (it only narrows what is
shown).

### `DELETE /records/{id}` -> `204`
A draft, by its author only (a draft was never shown to anyone). Any other status:
`409 invalid_record_state`. Anyone else: `404`.

### `DELETE /records/{id}/lineage` -> `204` (T3 contract addition, P7-D15)
The **subject athlete** deletes a record about them: every version of the lineage (drafts of the
author included) is deleted, for everyone; the author loses access too. `{id}` must be a version
the athlete can read (one that was ever approved, or one they wrote); anything else, and any
caller other than the subject athlete (the author included), is `404`. Like account deletion it
needs no verified email (removing data about oneself never waits). One `audit_events` row
(`record_delete_all_versions`, reason = the record type, object = the lineage id, no content)
keeps who deleted what kind of record and when; nobody is notified. Copies the author already
downloaded or keeps elsewhere are outside Zamor (the client says so before confirming).

### `GET /records/restriction-summaries/received` -> `200 ReceivedSummaryListResponse`
Restriction summaries addressed to the caller that they may read right now, across athletes
(each read logged in `access_log` and `audit_events`), soonest `ends_at` first. Items show only `SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS`; no recipient list,
no clinical link.

### `GET /records/restriction-summaries/recipient-options?athlete_id=&team_id=` -> `200 RecipientOptionsResponse`
For a caller who may write a restriction summary about that athlete in that scope (else `404`):
the people holding a live `restriction_summary` grant from the athlete in the same team scope
(display name and grant role). Restriction summaries can be addressed only to them (P7-D5: the
athlete granted, the clinician addresses).

## Account (Phase 6)

Both routes act on the signed-in user only (cookie auth, `401 not_authenticated` without it).
Neither takes a user or athlete id: there is no route that exports or deletes another person's
account (route inventory test). Binding decisions: docs/PROGRESS.md Phase 6 defaults 6 and 7;
row-level rules: docs/DATA_MODEL.md "Account export and deletion".

### `GET /account/export?format=json|csv|pdf` -> `200` file download
`format` defaults to `json`; any other value is a `422`. Generated on request from the current
data and returned directly (nothing is stored); headers `Content-Disposition: attachment;
filename="zamor-export-YYYY-MM-DD.<ext>"` (the date in the athlete's timezone) and
`Cache-Control: no-store`.

| format | Content-Type | file | contents |
|---|---|---|---|
| `json` | `application/json` | `.json` | `{export_version: "1", generated_at, engine_version, kb_version, profile, tables}` |
| `csv` | `application/zip` | `.zip` | `export_info.csv`, `profile.csv`, one `<table>.csv` per key of `tables` |
| `pdf` | `application/pdf` | `.pdf` | a readable summary (below) |

- `profile`: `user_id`, `email` (the account's own), `is_active`, `account_created_at`,
  `athlete_id`, `display_name`, `date_of_birth`, `is_minor`, `primary_sport`, `handedness`,
  `timezone`, `units`, `ai_coach_opt_in`, `ai_coach_opt_in_at` (Phase 6 T4). Never the password
  hash or token version.
- `tables`: one key per exported table (`sessions`, `activities`, `corrections`, `parse_runs`,
  `load_estimates`, `ai_activity_profiles` (2026-12-03: the activity descriptors sent to the
  AI load estimator, its raw answers and the check results; empty while the estimator is off),
  `vocabulary_entries`, `wellness_checkins`, `soreness_entries`,
  `illness_notes`, `health_problems`, `measurements` (2026-12-04, migration 0028),
  `rest_days` (2026-12-02), `weekly_reports`, `tournaments`, `matches`, `equipment`, `equipment_events`,
  `planned_sessions`, `grants`, `guardian_invites`, `guardian_links`, `access_log`,
  `group_plans`, and from Phase 6 T4 `import_batches`, `wearable_workouts`,
  `recovery_metrics`, `coach_qa_audit`), each a list of rows (oldest first) with every column of the table, raw data
  only (no computed weekly summaries; the stored per-session load estimates are included).
  Every column that references a person (`*_user_id`, `*athlete_id`) is replaced by
  `<name>_display_name` (for example `grantee_user_id` -> `grantee_display_name`,
  `owner_athlete_id` -> `owner_athlete_display_name`; null when that account no longer
  exists): other people appear by display name only, never by id or email.
  `guardian_invites.code_hash` is never exported. Extra columns: `grants.direction`
  (`made|received`), `guardian_links.your_role` (`minor|guardian`), `access_log.role` (the
  role of the grant used, null if that grant no longer exists).
- Grants made **to** the user (`direction: "received"`) carry only what the grantee sees in the
  app: `id`, `owner_athlete_display_name`, `grantee_display_name`, `role`, `categories`,
  `digest`, `starts_at`, `ends_at`, `accepted_at`, `declined_at`, `created_at`, and `status`
  as the grantee knows it (`accepted` for both active and waiting for a guardian,
  `pending_acceptance`, `declined`, else `ended`). Every other column is null: never the
  purpose, the guardian's approval, who revoked, the owner's review time, `updated_at` or the
  masked email (final review). A grant the user made that was never accepted has a null
  `grantee_display_name`; `grantee_email_hash` is never exported.
- Which rows: the athlete's own rows of every athlete-data table; grants they made and grants
  made to them; their own guardian invites; guardian links where they are the minor or the
  guardian; access-log rows about them (who viewed their data; reads they made of other
  athletes' data belong to those athletes and are not included); group plans they authored.
  A scrubbed parse run is exported with its null text.
- Phase 7b T3: `records` (every version about the athlete that was ever approved, never another
  person's draft, plus every version the user wrote about anyone, drafts included; the subject
  of a record the user wrote appears by display name only, with no other data of that athlete;
  extra column `team_name`), `restriction_summary_recipients` of those records (as display
  names) and `audit_events` about the athlete (review fix L: of the rows about a record, only
  those whose object is a version about the athlete that was ever approved, and the athlete's
  own `record_delete_all_versions` rows, so nothing reveals a staff draft; in `created_at`,
  `seq` order; `seq` itself is not exported). A psych note is only ever in its author's and its
  athlete's export. Each export writes one `audit_events` row (`account_export`, reason = the
  format) after it is built.
- CSV: UTF-8, header row always (also for an empty table), CRLF line ends. Objects and lists are
  written as JSON. A text cell starting with `=`, `+`, `-`, `@`, tab or carriage return is
  prefixed with `'` (spreadsheet formula injection guard); numbers are written as they are.
- PDF: profile, a row count per table, and the sessions of the last 12 weeks (date, activities
  by knowledge-base name or the athlete's own name for unmapped ones, duration, session RPE,
  estimated load labelled "Estimated ... (AU)" with a note that it is a relative estimate, not
  a medical measurement). Text outside latin-1 is transliterated or shown as `?`.
- Rate limit: 5 exports per hour per user (`EXPORT_RATE_LIMIT_ATTEMPTS`,
  `EXPORT_RATE_LIMIT_WINDOW_SECONDS`), any format; beyond it `429 rate_limited` with
  `Retry-After`. Database-backed (see "Rate limits").
- Logs record the user id, format and byte size only, never content.

### `POST /account/delete` -> `204` + cookie cleared
Body `AccountDeleteRequest`: `{password, confirm}`; `confirm` must be exactly `"DELETE"`
(case-sensitive, no spaces). Unknown fields, a missing or empty `password` or any other
`confirm` -> `422` (entries are `{loc, msg, type}` only; neither value is echoed).

- Re-authentication: a wrong password is `401 invalid_credentials` ("Password is incorrect.")
  and counts as a failed login in the login limiter's buckets for this account's email and the
  client IP (the attempt is reserved before the password is checked); while either bucket is
  full the response is `429 rate_limited` with `Retry-After`
  (and logging in to the account is limited by the same buckets).
- On success the account and every row about it are deleted at once, irreversibly, in one
  transaction (docs/DATA_MODEL.md "Account export and deletion"), the auth cookie is cleared
  and any token issued for the account is rejected afterwards (`401 not_authenticated`; the
  user no longer exists). A minor can delete their own account; nobody can delete someone
  else's. The UI offers the export first.
- Effects on other people: grants this user approved as a guardian return to
  `pending_guardian` (as on link cancel); open proposals this user sent are deleted, answered
  ones stay with the athlete without a proposer; other owners' access-log rows where this user
  was the viewer stay with `viewer_display_name` null ("a deleted account").
- Phase 7b T3 (P7-D33): every record about the athlete goes, whoever wrote it. Versions this
  user wrote about other athletes that were never approved (drafts) are deleted; approved ones
  stay on those athletes' records with the author and approver shown as null ("a deleted
  account"), because they are part of that athlete's record (the athlete can still delete them,
  P7-D15). Other athletes' `audit_events` rows where this user was the actor keep everything but
  the actor.
- Phase 7b review (M): the user's open memberships and waiting team invitations are deleted;
  their ended memberships stay, anonymised (no user, no invited-email hash or hint), and so do
  the grants to them that a membership end revoked (`revoked`, no grantee), so each athlete's
  transition report and the `team` revoke label remain, naming "a deleted account" (null).
- A pre-launch waitlist row whose email equals the account's email (case-insensitive) is
  deleted too (decision 2026-10-11, the protective option).
- The same transaction adds the account's random user id and the time (nothing else) to the
  deletion ledger (`account_deletions`, kept 35 days), so restoring a backup re-applies the
  deletion (docs/DATA_MODEL.md "Operational: deletion ledger", docs/DEPLOYMENT.md "Restore").
- Backups: the account stays in existing `pg_dump` backups until they expire (14 days).

## Imports (Phase 6)

Wearable data arrives two ways (docs/ARCHITECTURE.md "Wearable integrations"): an Apple Health
export file uploaded from the web app, and a normalized batch that a future native companion app
(HealthKit / Health Connect on the phone) posts. Both store the same rows
(docs/DATA_MODEL.md "Phase 6"), are idempotent, and keep only workouts, resting heart rate, HRV
(SDNN) and sleep duration from the last 180 days. **An imported workout never counts toward any
load until the athlete confirms it** ("Reconciliation" below). Every route is the caller's own
(cookie auth, `401` first); no route takes a user or athlete id, and nothing here has a shared
read path or a grant category.

Response of `POST /imports/batch` (and, since launch final L4, the `counts` of a finished
`POST /imports/apple-health` job), `201 ImportResult`:

```json
{
  "batch_id": "uuid",
  "source_app": "apple_health",
  "counts": {
    "workouts_new": 4,
    "workouts_existing": 0,
    "recovery_days": 6,
    "recovery_existing": 0,
    "skipped": 2
  }
}
```

`recovery_days` / `recovery_existing` count metric-days (one metric on one date). `skipped`
counts items of a kept type that were dropped: older than `IMPORT_MAX_AGE_DAYS` (180), more
than a day in the future, unparseable dates or values, implausible values (resting HR outside
20-200 bpm, HRV outside 1-500 ms, sleep outside 1-1440 min, heart rate outside 20-250, a
workout longer than 24 h or ending before it starts) and duplicates inside one batch. The
response never contains file content or the file name.

### `POST /imports/apple-health` -> `202 {job_id, status: "processing"}`
**Breaking change (launch final L4):** this used to answer `201 ImportResult` after parsing. It
now answers `202` as soon as the upload is on the server and its type is checked; the parse
runs in a background task (docs/ARCHITECTURE.md "Background work") and the client polls
`GET /imports/jobs/{job_id}` (below).

```json
{"job_id": "3f1c9a2e-7b4d-4e8f-9a01-2b3c4d5e6f70", "status": "processing"}
```

`multipart/form-data` with one file field `file`: the zip from the Health app (Profile > Export
All Health Data) or the `export.xml` inside it. The type is decided by the file's first bytes
and must match its `.zip` / `.xml` extension.

Answered **synchronously, before any job exists** (the file is deleted, nothing is stored):
`401`, `429 rate_limited`, `413 import_too_large` (the upload itself is over the cap),
`415 unsupported_import_file` (not multipart, wrong extension, or first bytes neither zip nor
XML, including an empty file or an empty zip) and `422 invalid_import` for a malformed multipart
body or no `file` field. **Reported on the job** (`status: failed`, `error_code`): everything
decided by reading the content: `invalid_import` (malformed or hostile XML, not an Apple Health
export, no single export member in the zip, a corrupted, truncated or encrypted zip member),
`import_too_large` (more zip members or uncompressed bytes than allowed), and `import_failed`
(the worker failed or was interrupted). In every failed case nothing is stored.

- Streaming and size: the body is streamed to a temporary file (deleted in `finally`, whatever
  happens; never kept, never logged). Above `IMPORT_MAX_UPLOAD_BYTES` (default 512 MB; also
  checked against a declared `Content-Length`) -> `413 import_too_large`. The backend enforces
  this itself (declared length and streamed bytes), whatever proxy sits in front. The request's
  database transaction is committed before the body is streamed, so a slow upload holds no
  pooled connection.
- Zip: exactly one member is read, streamed from the archive (nothing is extracted, so
  traversal names are never opened). Localised exports name the file and folder differently,
  so the member is the single `.xml` file at the archive root or directly inside one top
  folder, excluding `export_cda.xml` and anything deeper (`workout-routes/`,
  `electrocardiograms/`); with several, the one named `export.xml` (any case), and among
  several of those `apple_health_export/export.xml`; otherwise `422 invalid_import`. Its root
  element must be `<HealthData>` (else `422`). More
  than `IMPORT_MAX_ZIP_MEMBERS` (200 000) members or more than
  `IMPORT_MAX_UNCOMPRESSED_BYTES` (4 GB) read from the member -> `413 import_too_large`.
- XML: parsed streaming with defusedxml (entity declarations and external references forbidden,
  a DOCTYPE with a SYSTEM or PUBLIC id refused; Apple's internal DTD of ELEMENT / ATTLIST
  declarations is accepted), each top-level element dropped after it is read. Malformed or
  hostile XML, a root other than `<HealthData>` or no single export member in the zip ->
  `422 invalid_import` and **nothing is stored** (one transaction). So does a corrupted or
  truncated zip (a member that fails to decompress: deflate, LZMA or bzip2 errors, CRC
  mismatch).
- Kept: `<Workout>` (type, start, end, heart-rate average and maximum from
  `<WorkoutStatistics>`, total distance; energy / calories are never read: data minimisation);
  `HKQuantityTypeIdentifierRestingHeartRate`
  and `HKQuantityTypeIdentifierHeartRateVariabilitySDNN` (median of the day's records, by the
  local date of the record start); `HKCategoryTypeIdentifierSleepAnalysis` (asleep stages merged
  across devices, grouped into episodes, summed per wake-up date; `InBed` only for a night
  without any asleep stage, at lower confidence). Dates are read with their own offsets; local
  dates use the athlete's timezone. A workout's type is stored only when the engine knows it
  (`other` otherwise). Source and device names, metadata, routes and every other record type
  are ignored.
- Wrong type (not multipart, not `.zip` / `.xml`, content not a zip or XML) ->
  `415 unsupported_import_file`; no `file` field -> `422 invalid_import` (both synchronous).
- Rate limit: 5 file imports per hour per user (`IMPORT_RATE_LIMIT_ATTEMPTS`,
  `IMPORT_RATE_LIMIT_WINDOW_SECONDS`), any outcome -> `429 rate_limited` with `Retry-After`.
  Database-backed (see "Rate limits"). Unchanged by the background job.
- Asynchronous (launch final L4): the `202` arrives once the upload is stored in the temporary
  file; the file is deleted right after the background parse (success or failure). The job row
  (`import_jobs`, docs/DATA_MODEL.md) holds no file name and no content.

### `GET /imports/jobs/{job_id}` -> `200 ImportJobOut`
Launch final L4. The caller's own job only: another athlete's job, or an unknown id, is
`404 not_found` (indistinguishable); a malformed id is a `422`; no cookie is `401`. Poll it
after the `202` (for example every 2 seconds) until `status` is `done` or `failed`.

```json
{
  "job_id": "3f1c9a2e-7b4d-4e8f-9a01-2b3c4d5e6f70",
  "status": "done",
  "source_app": "apple_health",
  "counts": {"workouts_new": 4, "workouts_existing": 0, "recovery_days": 6, "recovery_existing": 0, "skipped": 2},
  "batch_id": "9e8d7c6b-5a49-4382-a1b0-c9d8e7f6a5b4",
  "error_code": null,
  "error_message": null,
  "created_at": "2026-10-11T12:00:00Z",
  "finished_at": "2026-10-11T12:00:41Z"
}
```

- `status`: `processing` | `done` | `failed`. Once `failed` (including a job still
  `processing` an hour after it was accepted), it never changes: a slow worker that finishes
  later stores nothing and does not overwrite the failure (final review); upload again.
- `counts` (`ImportCounts`, as in `ImportResult`) and `batch_id` (null once that import record
  is deleted): set only when `done`.
- `error_code` (`invalid_import` | `import_too_large` | `import_failed`) and `error_message`
  (the safety-reviewed text of the same code in "Errors"): set only when `failed`.
- A job still `processing` an hour after it was accepted (its worker died: a restart or a
  crash) is stored and answered as `failed` / `import_failed`; the daily job does the same and
  removes its upload file (docs/DATA_MODEL.md "Retention windows"). Finished jobs are deleted
  after 30 days.
- Not rate-limited (a cheap owner-only read).

### `POST /imports/batch` -> `201 ImportResult`
The contract for a native companion app. Body `ImportBatchIn` (`backend/app/schemas/imports.py`,
`extra="forbid"` everywhere; at most 2000 items in total). `source_app` is `apple_health` or
`health_connect` only (`BatchSourceApp`); `whoop` and `garmin` data arrive only through
provider connections (`422` here):

```json
{
  "source_app": "health_connect",
  "workouts": [
    {
      "source_key": "0b7c1e1e-....",
      "workout_type": "EXERCISE_TYPE_TENNIS",
      "start_at": "2026-10-06T16:00:00+00:00",
      "end_at": "2026-10-06T17:15:00+00:00",
      "avg_hr": 140,
      "max_hr": 181,
      "distance_m": null
    }
  ],
  "recovery": [
    {"metric": "resting_hr", "date": "2026-10-09", "value": 51},
    {"metric": "hrv_sdnn", "date": "2026-10-09", "value": 61.5},
    {"metric": "sleep_min", "date": "2026-10-10", "value": 452}
  ]
}
```

- `source_app`: `apple_health` | `health_connect`. `source_key`: the source's record id,
  `[A-Za-z0-9._:-]{1,64}`; unique per athlete and source app (a re-post adds nothing). For
  `apple_health`, a UUID-shaped key is stored lowercase, as the file import stores it, so the
  same workout from a companion app and from a file export is one workout (other keys keep
  their case).
  `workout_type`: a HealthKit (`HKWorkoutActivityType...`) or Health Connect
  (`EXERCISE_TYPE_...`) name, `[A-Za-z0-9_ ]{1,64}`, stored engine-normalized or `other`.
  `start_at` / `end_at`: timezone-aware, `end_at > start_at`, at most 24 h apart. `avg_hr` /
  `max_hr` 20-250, `distance_m` 0-1 000 000, all optional. There is no energy / calorie field
  (data minimisation): sending `energy_kcal` is an unknown field -> `422`.
- `recovery`: one value per metric and date (sleep dated by the wake-up date, minutes asleep);
  `resting_hr` 20-200 bpm, `hrv_sdnn` 1-500 ms, `hrv_rmssd` 1-500 ms (J4: `health_connect`
  only, whose HRV record is RMSSD; with `apple_health` the batch is a `422`), `sleep_min`
  1-1440. A date already stored for that source app is unchanged.
- Any validation error -> `422` (`{loc, msg, type}` only, nothing echoed, nothing stored).
  Rate limit: 60 batches per hour per user (`BATCH_IMPORT_RATE_LIMIT_*`) -> `429 rate_limited`.

## Reconciliation (Phase 6)

`WorkoutOut` (`backend/app/schemas/imports.py`):

```json
{
  "id": "uuid",
  "source_app": "apple_health",
  "workout_type": "tennis",
  "family": "tennis",
  "start_at": "2026-10-05T15:00:00Z",
  "end_at": "2026-10-05T16:30:00Z",
  "local_date": "2026-10-05",
  "duration_min": 90.0,
  "avg_hr": 142.0,
  "max_hr": 178.0,
  "distance_m": null,
  "source": "wearable",
  "confidence": 0.9,
  "status": "unreviewed",
  "linked_session_id": null,
  "created_session_id": null,
  "duration_replaced": false,
  "source_deleted_at": null,
  "created_at": "..."
}
```

`source_app`: `apple_health` | `health_connect` | `whoop` | `garmin` (the last two from provider
connections, "Connections" below). `source_deleted_at` (integrations): when the provider deleted
a workout the athlete had already linked or added (the workout and its session stay); null
otherwise.

`status`: `unreviewed` | `linked` | `added` | `ignored`. `duration_min` is `end_at - start_at`.
A workout or session of another athlete is `404 not_found` on every route. Every action returns
`200 WorkoutOut` with the new state. Every action re-reads the workout `FOR UPDATE` and re-checks its
status before writing, so concurrent requests on one workout serialise (the second gets the
`409` its new state calls for).

### `GET /imports/workouts?status=unreviewed|linked|added|ignored|all&limit=50&offset=0` -> `200 WorkoutListResponse`
`{items: [{workout: WorkoutOut, suggestion: LinkSuggestionOut | null}], total, limit, offset,
engine_version}`, newest first (`start_at` desc). `status` defaults to `unreviewed`; `limit`
1-200. `suggestion` (unreviewed workouts only) is the engine's `suggest_links` result
(docs/LOAD_MODEL.md section 11.1), computed over all the athlete's unreviewed workouts and their
logged sessions on the same local dates, so it is deterministic and one-to-one (a session is
suggested to at most one workout; already linked sessions are never suggested):

```json
{
  "session": {
    "id": "uuid",
    "session_date": "2026-10-05",
    "sport": "tennis",
    "activity_names": ["Side-to-side groundstroke drill"],
    "duration_min": 90.0
  },
  "score": 0.6,
  "reasons": ["same_local_date", "compatible_activity_family", "same_activity_family",
              "duration_similar"],
  "start_gap_min": null
}
```

`activity_names` are knowledge-base names ("Unrecognised activity" for an unmapped activity),
never the athlete's words. Sessions have no start time yet, so `start_gap_min` is null and the
score is at most 0.6.

### `POST /imports/workouts/{id}/link` -> `200 WorkoutOut`
Body `{session_id, use_wearable_duration: false}`. Only an `unreviewed` workout
(`409 invalid_workout_state` otherwise); the session must not be linked to or created from
another workout (`409 session_already_linked`; also enforced by unique constraints).

- `use_wearable_duration: false` (default): nothing about the session changes; its load is
  unchanged.
- `use_wearable_duration: true`: the session's `duration_min` becomes the workout's
  (`duration_source` `wearable`: the session's `source`, and so its estimate's `source`, becomes
  `wearable`), one session-level correction (`duration_min`, before -> after) is recorded and
  the load is recomputed by the normal session pipeline. A workout longer than 600 min ->
  `422 invalid_workout`.

### `POST /imports/workouts/{id}/unlink` -> `200 WorkoutOut`
Only a `linked` workout (`409` otherwise). Back to `unreviewed`. Like `link` and `add`, this
action goes through the session pipeline when it changes a session, so under
`AI_ESTIMATE_POLICY=unmatched` or `always` it may schedule an AI estimate that runs after the response
("Load endpoints", "AI estimates"). If the link had replaced the
duration and the session still has the workout's duration, the previous duration and source are
restored (with a correction row) and the load recomputed; a duration the athlete edited since is
kept.

### `POST /imports/workouts/{id}/add` -> `200 WorkoutOut`
Body `{session_rpe (0-10, required), canonical_id?}`. Only an `unreviewed` workout (`409`).
Creates a normal session from the engine's `wearable_session_inputs`: date = the workout's
local date, duration from the device (`wearable`), the athlete's session RPE (`reported`),
session `source` `wearable`, confidence 0.9, load = duration x RPE (recomputed by the session
pipeline). One activity: `canonical_id` when given (a minutes-based knowledge-base activity
whose family is compatible with the workout's, else `422 invalid_activity`), else the family's
generic entry (`tennis_point_play`, `easy_run`, `easy_bike`, `general_mobility`, `jump_rope` for
a jump-rope workout) or, for families without a minutes-based entry (strength, racket sports
other than tennis, walking, interval, swimming, other), an unmapped activity with a fixed label
("Imported strength workout"). The session's sport is the activity's sport, else the family's
(tennis, running, strength, swimming) or `other`. Workout longer than 600 min ->
`422 invalid_workout`. `created_session_id` is set.

### `POST /imports/workouts/{id}/ignore` -> `200 WorkoutOut`
`unreviewed` -> `ignored` (`409` otherwise). An ignored workout changes nothing.

### `POST /imports/workouts/{id}/restore` -> `200 WorkoutOut`
`ignored` -> `unreviewed`; also a `linked` / `added` workout whose session was deleted
(the link became null). `409` otherwise.

### `DELETE /imports/workouts/{id}` -> `204`
Deletes the workout row. Refused (`409 invalid_workout_state`) while it is linked to or was added
as an existing session (unlink first; an added session is the athlete's own and stays).

## Recovery (Phase 6)

### `GET /recovery` -> `200 RecoveryResponse`
Owner-only; not a grant category and no shared read path.

```json
{
  "today": "2026-10-11",
  "metrics": [
    {
      "metric": "resting_hr",
      "summary": {
        "metric": "resting_hr", "unit": "bpm",
        "precision": "standard", "count_unit": "nights",
        "as_of": "2026-10-11", "week_start": "2026-10-05",
        "week_n": 7, "min_week_n": 3, "week_mean": 60.0,
        "latest_date": "2026-10-11", "latest_value": 60.0,
        "baseline_start": "2026-09-07", "baseline_end": "2026-10-04",
        "n": 14, "min_n": 7, "baseline_median": 51.5,
        "usual_low": 50.0, "usual_high": 53.0,
        "range_label": "the range most of your last 28 days fell in",
        "difference": 8.5, "difference_pct": 16.5,
        "descriptor": "above_usual",
        "sentence": "Over the 7 days to 11 Oct 2026 your resting heart rate averaged 60 bpm (from 7 nights), above the range most of your last 28 days fell in (50 bpm to 53 bpm).",
        "source": "wearable", "confidence": 0.9,
        "label": "Measured", "engine_version": "0.8.0"
      },
      "series": [{"date": "2026-09-27", "value": 50.0, "source_app": "apple_health"}]
    }
  ],
  "engine_version": "0.8.0"
}
```

`metrics` is always the four metrics in the order `resting_hr`, `hrv_sdnn`, `hrv_rmssd`,
`sleep_min` (`hrv_rmssd`: WHOOP, Garmin, Health Connect; never mixed with Apple's `hrv_sdnn`).
`summary` is the engine's `RecoverySummary` (docs/LOAD_MODEL.md section 11.2) over every stored
value up to today. **Changed 2026-12-04 (medical and biomechanics review 4.6, impl spec E6;
computed at read time, nothing stored):**
- The headline is `week_mean`: the mean of the values in the 7 days ending today
  (`week_start` .. `as_of`, athlete's timezone), from `week_n` of them. Under `min_week_n` (3)
  values it is null and `descriptor` is `not_enough_nights` (new descriptor value).
- It is compared with `usual_low` .. `usual_high`, now the **10th to 90th percentile** (was 25th
  to 75th) of the 28 days **before those 7** (`baseline_start` = today - 34 .. `baseline_end` =
  today - 7; was the 28 days before the latest value). `n` counts the values in that window;
  under `min_n` (7) the range, the median and the differences are null and, when there is a
  `week_mean`, `descriptor` is `not_enough_data`. With too few nights this week the range is
  still sent when it exists.
- `descriptor` (`within_usual` / `above_usual` / `below_usual`) and `difference` /
  `difference_pct` describe `week_mean`, no longer `latest_value`. The comparison uses the
  shown values (whole bpm / ms; sleep to the nearest 15 minutes). `latest_date` /
  `latest_value` stay, as context only.
- `range_label`: the one name of the range, "the range most of your last 28 days fell in"
  (never "your usual range"; "the middle half" named the old band and is gone).
- `precision`: `lower` for `hrv_sdnn` (Apple Health samples it through the day; the client
  shows "Less precise; trend only"), `standard` for the others. `count_unit`: `days` for
  `hrv_sdnn`, `nights` for the others (the word in "from N nights").
- Sentences are fixed templates; no score, no verdict. Not enough nights: "Not enough nights
  this week for a 7-day average of your resting heart rate: 2 of the 7 days to 11 Oct 2026 have
  a value; it needs at least 3." Not enough data: "Over the 7 days to 11 Oct 2026 your resting
  heart rate averaged 52 bpm (from 6 nights). There are 4 values in the 28 days before that;
  the range needs at least 7."
- Without any value: `week_n` 0, `week_mean`, `latest_*`, `baseline_*` null, `as_of` and
  `week_start` still set, `descriptor` `not_enough_data`.

Existing clients: the field names `usual_low`, `usual_high`, `n`, `min_n`, `baseline_median`,
`difference`, `descriptor` are unchanged but now carry the meanings above.
`series` holds the values of the 28 days ending today (athlete's timezone), oldest first. One
value per date, all from **one source app per metric** (integrations J4, docs/INTEGRATIONS.md
section 13): the engine's `select_recovery_source` picks the source app with the most days in
the 28 days ending today (ties: `whoop`, `garmin`, `apple_health`, `health_connect`); the
summary, the series, the analyses and Ask Zamor all use it. Additive fields per metric (J4):
`source_app` (the chosen source app, null without values), `selection_reason` (`only_source` |
`most_days` | `tie_break_order`), `other_sources` (the other source apps holding values of
this metric, in selection order: "also from") and `selected_source` (the engine's full
`SourceSelection`: `metric`, `source_app`, `reason`, `days`, `window_start`, `window_end`,
`other_sources`, `engine_version`; null without values).

### `DELETE /recovery?source_app=apple_health|health_connect|whoop|garmin` -> `204`
Deletes the caller's imported recovery values of that source app, or all of them when
`source_app` is omitted. Another value of `source_app` -> `422`. (Values from a connected
provider come back at its next sync unless it is disconnected: `DELETE
/connections/{provider}?delete_data=true`.)

## Insights (Phase 6)

### `GET /insights/associations` -> `200 AssociationsResponse`
`{items: [Association x 4], first_date, last_date, engine_version}`. Owner-only. `items` are the
engine's fixed `CATALOGUE` in order (`weekly_load_vs_next_week_soreness`,
`daily_load_vs_next_day_sleep`, `daily_load_vs_next_day_resting_hr`,
`weekly_load_vs_weekly_fatigue`), each the engine's `Association` (docs/LOAD_MODEL.md section
11.3): `n` always, `status` `shown` only at or above `min_n` (12 weeks / 30 days; 8 / 20
until 2026-12-04) and when neither series is constant, Spearman's `rho`, the fixed sentence with
`n`, the fixed caveat ("A pattern in your own log, not proof of cause; it may change."),
`source` and `confidence`. Since 2026-12-04 a tendency ("Across {n} weeks in your log, heavier
weeks tended to ...", no strength adjective) is described only when `|rho|` reaches the
two-sided 5% critical value for `n` (LOAD_MODEL.md 11.3, "Chance threshold"); below it the item
is still `shown` with the "no clear pattern" sentence, `strength` `no_clear_pattern` and
`direction` null, so `strength` no longer follows `|rho|` alone. No field was added or
removed. Series: the 52 complete weeks before the
current week (`first_date` .. `last_date` = yesterday); weekly analyses use complete weeks on
both sides; x = session-RPE totals of logged weeks / days (engine `window_load` /
`daily_totals`), with `x_source` / `x_confidence` from the engine's window over the whole
history; y = the week's mean overall soreness / fatigue check-in (`reported`), or the imported
sleep / resting HR per date from the engine-selected source app only ("Recovery"; `wearable`,
confidence = the lowest of the values used).
Deterministic.

## Ask Zamor (Phase 6)

Contract: docs/COACH_QA.md. Off by default; the athlete turns it on (the UI discloses that
structured summaries of their logged data are sent to the model provider). Owner-only.

`CoachQAStatus`: `{enabled, enabled_at, daily_limit, used_today, remaining_today,
prompt_version}`. `used_today` counts the questions of the current UTC day that reached the
model (a provider error counts; fixed redirects and empty packs do not).

### `GET /coach-qa/status` -> `200 CoachQAStatus`

### `PUT /coach-qa/opt-in` -> `200 CoachQAStatus`
Body `{enabled: bool}`. Turning it on sets `enabled_at`; turning it off keeps it.

### `POST /coach-qa/ask` -> `200 CoachAskResponse`
Body `CoachQuestionIn` `{question}` (normalised; empty or over 300 characters -> `422`, the
question is never echoed).

```json
{
  "answer": {
    "status": "answered",
    "paragraphs": [{"text": "...", "citations": ["w2026-41.load", "s3"]}],
    "redirect_kind": null,
    "prompt_version": "1.0.0"
  },
  "citations": {
    "w2026-41.load": {"kind": "week_summary", "label": "Weekly estimated load (session RPE x minutes, AU)",
                      "date": null, "week_start": "2026-10-05", "ref": "2026-10-05"},
    "s3": {"kind": "session", "label": "Tennis session", "date": "2026-10-08",
           "week_start": null, "ref": "<session uuid>"}
  },
  "remaining_today": 19
}
```

- `409 coach_qa_not_enabled` when Ask Zamor is off.
- Questions about pain, injury, illness, medication, risk or forecasts, and distress signals get
  `status: redirected` with the fixed text and `redirect_kind` (see `RedirectKind` in
  `backend/app/schemas/coach_qa.py`: `crisis` | `wellbeing` | `health` | `injury_prediction`, plus any kind
  the classifier adds) without a model call and without building the fact pack; they are
  answered even past the daily limit and never counted.
- Otherwise `429 coach_qa_limit` (with `Retry-After` to the next UTC day) after
  `COACH_QA_DAILY_LIMIT` (20) questions that reached the model today; then the fact pack is
  built from engine outputs only (`backend/app/services/coach_facts.py`: the last 12 weeks'
  load (total, sessions, days logged and the two change descriptors; never monotony or strain,
  owner decision 2026-12-04), top regions, wellness and soreness summaries, sessions of the last 28 days, matches of
  the last 12 weeks, recovery summaries, shown analyses, primary sport and playing hand; no
  notes, original text, activity names in the athlete's words, opponent levels, tournament
  names or the athlete's name) and `run_coach_qa` is called. `status` is `answered`,
  `not_in_data` or `fallback` (any validation failure after one retry). Every returned paragraph
  is checked once more with the shared safety checker; a finding serves the fallback.
- `citations` resolves every cited fact id for the UI chips; `ref` is a session id for session
  and match facts and the week start for week facts (link targets), null otherwise.
- `503 coach_qa_unavailable` ("Ask Zamor is temporarily unavailable. Please try again
  shortly.") on a provider error, without a configured provider key (redirects still work), or
  on any other failure after the daily-limit reservation (building the fact pack, writing the
  outcome): the reserved row is then marked `unavailable` and counts like a provider error.
  `LLM_PROVIDER=stub` answers deterministically in dev and e2e.
- Stored: one `coach_qa_audit` row per question (status, redirect kind, prompt version, model,
  counts, latency, attempts). The redirect kind is stored only for `health` and
  `injury_prediction`; a `crisis` or `wellbeing` redirect (and any other kind) is stored as
  `redirected` with no kind, so the audit never records that an athlete triggered one. For a question that may reach the model, the daily count and a
  `pending` reservation row are written first under a lock on the athlete row (so concurrent
  asks cannot pass the limit); the outcome then fills in that row. Never the question, the answer, the facts or a model error;
  logs carry ids, status and counts only.

## Connections (integrations J2)

Server-side provider connections (WHOOP; Garmin from J3, docs/INTEGRATIONS.md section 12). The whole contract, including the
OAuth flow, the data mapping and webhooks, is docs/INTEGRATIONS.md; schemas in
`backend/app/schemas/connections.py`. Every route except the callback and the webhook is the
caller's own (cookie auth, `401` first) and is keyed by the provider name only (`whoop` |
`garmin`; anything else `422`). Owner-only: no grant category, no shared read path. Nothing
here ever returns a token, scope list or the provider's user id.

`ConnectionOut`:

```json
{
  "provider": "whoop",
  "enabled": true,
  "status": "active",
  "connected_at": "2026-10-11T12:00:00Z",
  "last_sync_at": "2026-10-11T12:00:00Z",
  "last_error_code": null
}
```

`enabled`: false when the server has no credentials for the provider (show it as unavailable).
`status`: `not_connected` | `active` | `error` (reconnect needed) | `revoked` (the provider ended
access). `last_error_code`: null, or `provider_unavailable` | `auth_failed` | `reauthorize` |
`token_unreadable` | `invalid_response` | `permissions_missing` (J6, additive: Garmin, status
`error`, the athlete withdrew a permission Zamor needs; ask them to grant it in Garmin Connect
or reconnect; `reauthorize` stays the code for repeated authorization failures)
(docs/INTEGRATIONS.md section 8).

### `GET /connections` -> `200 {providers: [ConnectionOut], backfill_days}`
Every known provider in a fixed order (`whoop`, `garmin`). `backfill_days` (integer, additive):
how many days of history a new connection imports (`INTEGRATION_BACKFILL_DAYS`, default 30), for
the UI copy.

### `POST /connections/{provider}/start` -> `200 {authorize_url}`
Optional body `{"return_to": "/you/connections"}` (an app path matching
`^/([A-Za-z0-9_-][A-Za-z0-9/_-]{0,78})?$`, default `/you/connections`; anything else `422`).
Stores a single-use OAuth state for 10 minutes and returns the provider's consent URL; the
client navigates the browser there (`window.location.assign(authorize_url)`; in the fake mode it
is a relative URL). `409 provider_disabled`; `429 rate_limited`. Launch final: the caller's
email must be verified (`403 email_not_verified`, checked first).

### `GET /connections/{provider}/callback?code&state[&error]` -> `303`
The provider redirects the browser here; never called by the client directly. Always a `303`
to `{return_to}?connected={provider}` or `{return_to}?error=<code>&provider={provider}` (or
`/you/connections?...` when the state is unusable), `Cache-Control: no-store`. Error codes:
`invalid_state`, `access_denied`, `not_signed_in`, `provider_disabled`, `exchange_failed`,
`provider_unavailable`, `account_in_use`. A successful connect has already run the
`backfill_days` backfill (WHOOP: within the request time budget; whatever it could not fetch in
time, the daily job fetches, and `last_sync_at` stays null until a fetch completes); if that
failed, the redirect still says `connected` and the connection carries `last_error_code`.
Launch final L4: **every** provider call of the callback (the code exchange, the user-id
lookup, the revocation of a previous account on a reconnect with a different account, and the
backfill: WHOOP pages, Garmin permissions and backfill requests) shares one time budget of
`INTEGRATION_REQUEST_BUDGET_SECONDS` (60): no call starts and no retry wait begins once it would
outlast it. Out of time during the exchange or the lookup -> `provider_unavailable` and nothing
is stored; during the old account's revocation -> it is skipped (best effort, as on any
failure); during the backfill -> `connected` with no error code (WHOOP: the daily job fetches
the rest; Garmin: a sync requests it again).

### `POST /connections/{provider}/sync` -> `200 {connection: ConnectionOut, counts: ImportCounts, complete}`
Pulls from two days before `last_sync_at` to now (`counts` as in "Imports"; replaced provider
recovery values count in `recovery_days`). `complete` (boolean, additive): false when the
request's time budget (`INTEGRATION_REQUEST_BUDGET_SECONDS`, 60 s) ran out first; what was
fetched is stored, `last_error_code` is null, `last_sync_at` is not advanced, and the next sync
or the daily job fetches the rest (docs/INTEGRATIONS.md section 6). Always true for Garmin. **Garmin** (push model): asks Garmin to re-send that
window (a backfill request); the data arrives as notifications shortly after, so `counts` are
all zero and `last_sync_at` changes only when data arrives. A Garmin connection missing a
required permission answers `409 reconnect_required`. `409 provider_disabled` / `not_connected`
(also when the connection is removed, e.g. disconnected in another tab, while the sync runs) /
`reconnect_required`; `429 rate_limited`; `503 provider_unavailable`.

### `DELETE /connections/{provider}?delete_data=false` -> `204`
Revokes access at the provider (best effort) and deletes the connection and its tokens. With
`delete_data=true` also deletes that source's `unreviewed`, `ignored` and orphaned workouts,
all its recovery values and its import records; workouts linked to or added as sessions stay.
Idempotent (`204` when nothing is connected).

### `POST /webhooks/whoop` -> `204`
For WHOOP only (no cookie). `X-WHOOP-Signature` = base64 HMAC-SHA256 of
`X-WHOOP-Signature-Timestamp + raw body` under the WHOOP client secret, timestamp within 5
minutes, body at most 64 KiB; else `401 invalid_signature` / `413 payload_too_large`. A signed
but malformed body is `422 invalid_webhook`. Unknown `user_id`: `204`, ignored. Handled events
and their effects: docs/INTEGRATIONS.md section 5; always `204` once accepted, also when the
follow-up provider call fails (the daily reconciliation covers it). Sleep and recovery events
answer first and re-fetch the last 7 days of recovery values afterwards (a background task).

### `POST /webhooks/garmin/{secret}` -> `200` (J3)
For Garmin only (no cookie, no signature). `{secret}` must equal `GARMIN_WEBHOOK_PATH_SECRET`
(constant-time) and Garmin must be enabled, else `404 not_found` before the body is read. Body:
a JSON object (else `422 invalid_webhook`), at most 2 MiB (`413 payload_too_large`), keyed by
`dailies` / `sleeps` / `hrv` / `activities` (push summaries or ping `callbackURL`s),
`deregistrations` and `userPermissionsChange`; other keys are ignored. Items whose `userId`
maps to no connection are ignored. Always an empty `200` once accepted; ping URLs (only on the
configured Garmin API host over https) are fetched after the response. Details:
docs/INTEGRATIONS.md section 12.5.

## Unauthenticated endpoints

- `GET /health` -> `{"status": "ok", "kb_version": "0.2.0"}`
- `POST /api/v1/load/preview` (`ParsedSession` -> `SessionLoadPreview`): stateless load preview
  used by tests and tooling; it stores nothing and needs no account. Not called by the UI. It
  never uses AI profiles and never schedules an AI estimate, whatever `AI_ESTIMATE_POLICY` is:
  an activity the knowledge base does not know is unmapped there, with `ai_state` null and
  `ai_estimates` empty.
- `POST /api/v1/waitlist` (`WaitlistRequest` -> `202 WaitlistResponse`, added pre-launch
  2026-10-09): the early-access waitlist (section above). Stores an email and an age
  self-declaration only; rate limited per email, plus per client IP when it is known.
- `POST /api/v1/webhooks/whoop` (integrations): authenticated by WHOOP's signature instead of
  a cookie ("Connections").
- `POST /api/v1/webhooks/garmin/{secret}` (integrations J3): authenticated by the secret path
  segment; every item's `userId` must map to a connection ("Connections").
- `GET /api/v1/fake-providers/garmin/authorize`: like the WHOOP one below (PKCE: the fake code
  is bound to the S256 challenge); `INTEGRATIONS_FAKE=1` only, not in the OpenAPI schema.
- `GET /api/v1/fake-providers/whoop/authorize`: exists only with `INTEGRATIONS_FAKE=1`
  (development and test; refused elsewhere): a fake consent page (docs/INTEGRATIONS.md
  section 11). Not in the OpenAPI schema.

## Minors

`athletes.is_minor` is computed once at signup from `date_of_birth` and stored; Phase 5 sharing
decisions do not use it but recompute minor status from `date_of_birth` in the athlete's
timezone at each request (so the 18th birthday applies on the day). Every row is visible only
to the athlete who owns it, except through the Phase 5 shared reads above: a minor's data
reaches another adult only through a grant the minor made that a verified, actively linked
guardian approved (coach / S&C / physio), or a `guardian` grant to an actively linked guardian.
A guardian link alone exposes nothing. For minors there is no messaging or other free-text
channel between accounts (AC5.6, route inventory test): planning proposals carry structure only
and a title from a fixed list (see "Planning (Phase 5)"), so the only adult-chosen words a minor
ever sees are display names, set at signup. Phase 7b organizations, teams and records (which do
carry adult-written text: practice and clinical notes, summary lines, organization and team
names) are adults only: every endpoint answers `403 adults_only` to a minor caller and `404` to
anyone else asking about a minor subject (P7-D12), and team invitations never attach to a
minor's account.

## Logging

Application logs contain ids (user id, athlete id, session id, parse_run id), status codes,
latencies, error codes and, for load estimates, counts and versions (`kb_version`,
`engine_version`) only, and for the Phase 3 tables entry ids, dates and counts, and for the
Phase 4 tables ids, counts and patched field names (never scores, opponent levels, ratings,
tournament names or locations, equipment names, details or event notes), and for Phase 5
grant, link, invite, user and athlete ids, roles, categories and statuses (never emails, invite
codes, purposes or display names), and for Phase 6 account exports and deletions the user and
athlete ids, the export format and size and the counts of reset approvals and anonymised
access-log rows (never any exported content), and for Phase 7b organization, team,
membership and grant ids, roles, statuses, ended reasons and counts (never organization or team
names, invited emails or display names), and for provider connections the connection,
athlete and batch ids, the provider, event types, outcome and error codes and counts (never
tokens, codes, states, webhook bodies or the provider's record contents). They never
contain athlete text, `original_text`, `raw_output`, vocabulary phrases, check-in ratings or
notes, soreness regions, severities or notes, weekly narrative text or facts, emails, passwords, password hashes or tokens. Exceptions raised while handling a request must not
include request bodies in their messages. SQLAlchemy engines are created with
`hide_parameters=True`, so a failing statement's exception (which the ASGI server logs with its
traceback) names the SQL but never its bound values (test-guarded).
