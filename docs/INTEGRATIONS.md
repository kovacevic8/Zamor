# Provider integrations (WHOOP; Garmin from J3)

Contract for server-side wearable integrations: binding defaults in docs/PROGRESS.md "WHOOP and
Garmin integrations — plan" (defaults 1-7, AC I-1..I-6). Code: `backend/app/integrations/`
(provider adapters, HTTP client, token cipher, fake provider), `backend/app/services/connections.py`
(business logic), `backend/app/api/routes/connections.py` (thin routes). Storage reuses the Phase 6
import path (`app.services.imports.store_import`): provider data lands in `wearable_workouts`
and `recovery_metrics` exactly like an Apple Health import, with `source_app` = the provider, and
goes through the same review (nothing counts toward load until the athlete confirms a workout).

Neither provider app can be registered from the repository: the code is built against the
documented formats (fixtures in `backend/tests/fixtures/whoop/`), every provider URL is a
setting, and live verification is on the pre-launch checklist.

## 1. Provider model

| Provider | Status | Auth | Data in | Enabled when |
|---|---|---|---|---|
| `whoop` | J2 (this contract) | OAuth 2.0 authorization code + refresh token (`offline` scope), `state` | backfill pull, signed webhooks, daily reconciliation pull | `WHOOP_CLIENT_ID` and `WHOOP_CLIENT_SECRET` set (or `INTEGRATIONS_FAKE=1` in development/test) |
| `garmin` | J3 | OAuth 2.0 + PKCE (`oauth_states.code_verifier_enc` is ready for it) | push/ping on a secret path, backfill | never in J2 (listed as unavailable) |

The adapter protocol (`app.integrations.base.Provider`) is what J3 implements for Garmin:
`enabled`, `uses_pkce`, `authorize_url(state, redirect_uri, code_challenge)`,
`exchange_code(code, redirect_uri, code_verifier) -> TokenSet`, `refresh(refresh_token) ->
TokenSet`, `revoke(auth)`, `fetch_user_id(auth)`, `fetch_window(auth, start, end, ...) ->
ProviderData` (normalized workouts, recovery values, the dates whose recovery values the fetch
fully covers, a completeness flag and a skipped count), `fetch_workout(auth, id)`, and the
provider's own webhook verification. `auth` is a `TokenSource` (the service's per-connection
access token with refresh on expiry and on a `401`); adapters never see the database.

A provider is **enabled** only when its client credentials are configured (default 6). A disabled
provider is listed by `GET /connections` with `enabled: false` and every other route answers
`409 provider_disabled`; its stored connections are left alone (not synced, not revocable at the
provider; `DELETE` still deletes them locally).

## 2. Storage (migration 0016, docs/DATA_MODEL.md "Integrations")

- `provider_connections`: one row per athlete and provider (unique). `external_user_id` is the
  provider's opaque user id (WHOOP `user_id`), needed to route webhooks; unique per provider
  among `active` rows (one WHOOP account cannot feed two Zamor accounts at once:
  `account_in_use`). Tokens are stored only encrypted (`access_token_enc`,
  `refresh_token_enc`, section 7). `status`: `active`, `error` (repeated authorization failures:
  the athlete must reconnect) or `revoked` (the provider told us access ended; Garmin
  deregistration in J3). `last_error_code` is a code from section 8, never a message.
- `oauth_states`: one row per started connect flow. `state_hash` is SHA-256 of the random
  `state` (the raw state is never stored), `expires_at` 10 minutes after creation, `used_at`
  set once (single use), `code_verifier_enc` (Garmin PKCE, encrypted; null for WHOOP),
  `redirect_after` (an app path, validated). Expired or used rows are pruned by the daily job.
- `wearable_workouts.source_deleted_at` (new, nullable): set when the provider deleted a workout
  that the athlete had already linked or added (section 5).
- Both new tables are owner-only (`OWNER_ONLY_TABLES`), exported without token, state or
  verifier columns, and deleted with the account (section 9).

## 3. OAuth flow (WHOOP)

1. `POST /api/v1/connections/whoop/start` (signed-in athlete, rate-limited) creates an
   `oauth_states` row and returns `{authorize_url}`: `WHOOP_AUTHORIZE_URL` with
   `response_type=code`, `client_id`, `redirect_uri`, `scope` (`WHOOP_SCOPES`, default
   `offline read:recovery read:sleep read:workout read:profile`; `offline` is what makes WHOOP
   return a refresh token) and `state` (43 URL-safe characters, 256 bits).
2. The browser navigates there; the athlete consents at WHOOP.
3. WHOOP redirects the browser to `redirect_uri` =
   `{PUBLIC_BASE_URL}/api/v1/connections/whoop/callback?code=...&state=...` (register exactly
   this URL in the WHOOP dashboard). The callback needs the session cookie (`SameSite=Lax` is
   sent on this top-level navigation) and accepts the state only if it exists, is unexpired,
   unused, was created for this provider **and for the signed-in athlete**; it is marked used
   atomically (a second use fails even concurrently). Then: exchange the code at
   `WHOOP_TOKEN_URL` (`grant_type=authorization_code`, client id and secret in the form body),
   read the WHOOP user id (`GET /v2/user/profile/basic`), store the connection (encrypted
   tokens, `status=active`), run the initial 30-day backfill (bounded: at most
   `INTEGRATION_MAX_PAGES` pages per collection, HTTP timeouts), and redirect `303` to
   `{redirect_after}?connected=whoop`, or on failure to `{redirect_after}?error=<code>&provider=whoop`
   (codes in section 8). A backfill that fails after a successful connect still redirects with
   `connected=whoop`; the connection then shows `last_error_code` and the next sync or the daily
   job fills the gap. A user who denies consent comes back with `error=access_denied`.
4. Reconnecting (start + callback again) replaces the tokens of the existing row and sets it
   `active` again.

`redirect_after` is `/you/connections` unless the start request names another app path
(`^/([A-Za-z0-9_-][A-Za-z0-9/_-]{0,78})?$`: relative, never another host). Redirects are relative, so the
frontend and API must share the origin (they do behind the production proxy and the Next.js dev
rewrite).

**Token refresh.** An access token is refreshed server-side when it expires within 60 seconds,
and once when a provider call answers `401` (then the call is retried once). WHOOP rotates the
refresh token on every refresh and invalidates the previous one, so a refresh takes a row lock
on the connection (`SELECT ... FOR UPDATE` on Postgres), re-reads it, and refreshes only if
nobody else just did; the new tokens are committed immediately. Refresh requests send
`grant_type=refresh_token`, the refresh token, client id and secret and `scope=offline`.

## 4. Data mapping (WHOOP API v2)

Only these fields are read into storage (default 1). Every record whose `score_state` is not
`SCORED` (`PENDING_SCORE`, `UNSCORABLE`) is skipped (a later webhook or sync brings it once
scored).

| WHOOP record | Kept | Stored as | Dropped (never stored) |
|---|---|---|---|
| Workout (`/v2/activity/workout`) | `id` -> `source_key`; `start`, `end` -> `start_at`, `end_at` (UTC); `sport_name` -> `workout_type` through the engine's `normalize_workout_type` (unknown -> `other`); `score.average_heart_rate` -> `avg_hr`; `score.max_heart_rate` -> `max_hr`; `score.distance_meter` -> `distance_m` | `wearable_workouts` row, `source_app=whoop`, `source=wearable`, confidence 0.9, `status=unreviewed`; `local_date` = date of `start` in the **athlete's profile timezone** (the shared reconciliation path, same as Apple imports; WHOOP's `timezone_offset` is not used for workouts so matching to logged sessions behaves identically for every source) | `score.strain`, `score.kilojoule`, `percent_recorded`, `altitude_*`, `zone_durations`, `sport_id`, `timezone_offset`, `user_id`, `created_at`/`updated_at`, `v1_id` |
| Recovery (`/v2/recovery`) | `score.resting_heart_rate` -> `resting_hr` (bpm); `score.hrv_rmssd_milli` -> `hrv_rmssd` (ms, rounded to 0.1) | `recovery_metrics`, one value per metric per date; date = the **wake-up date of the recovery's sleep** (`sleep_id`): the sleep's `end` shifted by its `timezone_offset` (where the athlete woke up), the same date the night's `sleep_min` gets. The sleep comes from the same fetch window, else `GET /v2/activity/sleep/{id}` (at most 10 per sync); a recovery whose sleep cannot be read is skipped | `score.recovery_score`, `score.spo2_percentage`, `score.skin_temp_celsius`, `score.user_calibrating`, `cycle_id`, `user_id`, timestamps |
| Sleep (`/v2/activity/sleep`) | `score.stage_summary.total_light_sleep_time_milli + total_slow_wave_sleep_time_milli + total_rem_sleep_time_milli` -> `sleep_min` (minutes, rounded to 0.1); `end` + `timezone_offset` -> wake-up date | `recovery_metrics`, `sleep_min`: the sum over every scored sleep (naps included, as Apple Health) with that wake-up date | `total_in_bed_time_milli`, `total_awake_time_milli`, `total_no_data_time_milli`, `sleep_cycle_count`, `disturbance_count`, `sleep_needed`, `respiratory_rate`, `sleep_performance_percentage`, `sleep_consistency_percentage`, `sleep_efficiency_percentage`, `nap` flag itself, `start` |
| Cycle (`/v2/cycle`) | not read | - | everything (day strain, kilojoules) |
| Profile (`/v2/user/profile/basic`) | `user_id` -> `provider_connections.external_user_id` | - | `email`, `first_name`, `last_name` |

Confidence (expert defaults, like Phase 6): resting HR 0.9, HRV (RMSSD) 0.85 (an overnight
measurement, steadier than Apple's spot SDNN), sleep 0.8. Plausibility bounds as the batch
import: resting HR 20-200 bpm, HRV 1-500 ms, sleep 1-1440 min, heart rate 20-250, distance
0-1,000 km, a workout longer than 24 h or ending before it starts is skipped. Items older than
`IMPORT_MAX_AGE_DAYS` or more than a day in the future are skipped. `hrv_rmssd` is never mixed
with Apple's `hrv_sdnn` (default 2); which source's series the summaries use is the engine's
`select_recovery_source` (default 3, J1/J4).

**Updates.** A provider sync is idempotent like any import (`source_key` = the WHOOP record id),
with two differences, both because the provider is the source of truth for data the athlete has
not acted on: (a) a workout that is still `unreviewed` is refreshed in place when WHOOP sends it
again with different values (a linked, added or ignored workout never changes); (b) recovery
values from the provider replace the stored value of the same metric and date, and within a
**complete** fetch window the provider's stored values that WHOOP no longer reports are deleted
(a deleted or re-scored sleep). Counts: replaced values count in `recovery_days`.

## 5. Webhooks (`POST /api/v1/webhooks/whoop`)

No cookie. The raw body (at most 64 KiB, else `413`) is verified before anything else:
`X-WHOOP-Signature` must equal `base64(HMAC-SHA256(key=WHOOP_CLIENT_SECRET,
msg=X-WHOOP-Signature-Timestamp + raw_body))` (constant-time comparison) and the timestamp
(milliseconds since the epoch) must be within 5 minutes of the server clock; otherwise `401
invalid_signature` (missing header, bad signature and stale timestamp are not distinguished to
the caller). Then the JSON `{user_id, id, type, trace_id}` (v2 model: UUID ids) is validated
(`422` when malformed). `user_id` that maps to no active connection: `204`, ignored. Otherwise:

| `type` | Action |
|---|---|
| `workout.updated` | `GET /v2/activity/workout/{id}` with that athlete's token; store if `SCORED` (new, or refresh an `unreviewed` row) |
| `workout.deleted` | the stored workout (`source_app=whoop`, `source_key=id`): `unreviewed`, `ignored` or orphaned (its session was deleted) -> deleted; `linked` / `added` -> kept (the session is the athlete's own) with `source_deleted_at` set |
| `sleep.updated`, `sleep.deleted`, `recovery.updated`, `recovery.deleted` (v2 recovery ids are the sleep's id) | re-sync recovery values (sleeps and recoveries) for the last 7 days, extended back to the sleep's own date when an `updated` sleep is older; values no longer reported in that window are deleted |
| anything else | `204`, ignored |

Always `204` once the signature is valid and the user is known, including when the provider
call fails (logged with a code, stored as the connection's `last_error_code`; the daily
reconciliation pull covers the gap), so WHOOP does not hammer the endpoint. Replays are
harmless: every action is idempotent. Log lines carry the event type, the connection id and
codes, never ids from the payload beyond that, never tokens or bodies.

## 6. Sync schedule

| When | Window | Notes |
|---|---|---|
| Connect (callback) | last `INTEGRATION_BACKFILL_DAYS` (30) | synchronous, bounded |
| `POST /connections/{provider}/sync` | from `last_sync_at - 2 days` (or the backfill window when never synced) to now | athlete-triggered, `CONNECTION_SYNC_RATE_LIMIT_*` (6 per hour) |
| Webhook | one record, or the last 7 days of recovery | section 5 |
| Daily job step `provider_connections_synced` | last 3 days, every `active` connection of an enabled provider | reconciliation for missed webhooks; refreshes tokens |

A collection fetch pages with `limit=25`, `start` (inclusive) and `end` (exclusive) in ISO-8601
UTC and `nextToken` until `next_token` is empty or `INTEGRATION_MAX_PAGES` (20) is reached (then
the fetch is incomplete: new items are stored, nothing is deleted). Sleeps and recoveries are
fetched from 2 days before the window start so that every wake-up date inside the window is
complete; only dates from the window start on are written or deleted.

**Failures.** Each HTTP call has a timeout (`INTEGRATION_HTTP_TIMEOUT_SECONDS`, 10 s) and up
to 2 retries with exponential backoff on `429` (honouring `Retry-After` up to 30 s), `5xx` and
transport errors; then `provider_unavailable`. An authorization failure (the refresh token is
refused, or a `401` survives a refresh) counts against the connection: after
`AUTH_FAILURES_BEFORE_ERROR` (3) consecutive ones the status becomes `error` with
`reauthorize`, and only a new connect clears it. A token that cannot be decrypted (a lost or
rotated-out key) is `error` with `token_unreadable` at once. Any success resets the counter
and `last_error_code`.

## 7. Security

- Tokens are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256) under
  `PROVIDER_TOKEN_KEY` (`python -c "from cryptography.fernet import Fernet;
  print(Fernet.generate_key().decode())"`). Several comma-separated keys are accepted for
  rotation: the first encrypts, all decrypt. Required in `staging`/`production` whenever a
  provider is enabled; `REPLACE_ME` placeholders and malformed keys are refused at startup.
  Development and test without a key use an ephemeral per-process key (tokens become unreadable
  after a restart: those connections go to `error` / `token_unreadable`).
- Tokens are never logged, never returned by any endpoint, never exported, and never part of a
  `repr` (`TokenSet`, `TokenCipher`, the settings' `SecretStr`). Raw database rows hold only
  ciphertext (test-guarded).
- OAuth `state` is 256 bits, stored hashed, single use, 10 minutes, bound to the athlete and
  provider. Redirects go only to validated relative app paths.
- Webhooks: signature first, stale timestamps refused, payload user ids must map to an active
  connection, the record is then fetched from the provider with that user's own token (the
  webhook body is never trusted as data).
- Owner-only: no grant category, no shared read path (default 7). Minors may connect (counsel
  item on the pre-launch checklist).
- Outbound URLs come from settings only; nothing in a request or webhook chooses a host.

## 8. API (details in docs/API.md "Connections")

| Route | Result |
|---|---|
| `GET /api/v1/connections` | `200 {providers: [ConnectionOut]}`, every known provider (`whoop`, `garmin`) |
| `POST /api/v1/connections/{provider}/start` body `{return_to?}` | `200 {authorize_url}`; `409 provider_disabled`; `429 rate_limited` |
| `GET /api/v1/connections/{provider}/callback?code&state[&error]` | `303` to `{return_to}?connected={provider}` or `?error=<code>&provider={provider}` |
| `POST /api/v1/connections/{provider}/sync` | `200 {connection, counts}`; `409 provider_disabled` / `not_connected` / `reconnect_required`; `429`; `503 provider_unavailable` |
| `DELETE /api/v1/connections/{provider}?delete_data=false` | `204` (idempotent) |
| `POST /api/v1/webhooks/whoop` | `204`; `401 invalid_signature`; `413`; `422` |

`ConnectionOut`: `{provider, enabled, status: not_connected|active|error|revoked, connected_at,
last_sync_at, last_error_code}`. Never a token, scope list or external user id.

Callback error codes (`?error=`): `invalid_state` (unknown, expired, used, other athlete or
provider), `access_denied` (the athlete declined), `not_signed_in`, `provider_disabled`,
`exchange_failed` (the provider refused the code), `provider_unavailable`, `account_in_use`
(this provider account is connected to another Zamor account).

`last_error_code` values: `provider_unavailable`, `auth_failed` (one authorization failure),
`reauthorize` (status `error`), `token_unreadable` (status `error`), `invalid_response` (the
provider sent something we could not read).

## 9. Disconnect and deletion

`DELETE /connections/{provider}?delete_data=false|true`: revoke at the provider first, best
effort (`DELETE /v2/user/access`; a failure is logged with a code and does not stop the
disconnect), then delete the connection row (tokens with it). With `delete_data=true` also delete
that source's `unreviewed`, `ignored` and orphaned workouts, all its `recovery_metrics` rows and
its `import_batches` (counts only). Workouts the athlete linked to or added as a session stay:
those sessions are the athlete's own record (they can unlink and delete the workout from the
review screen). Idempotent: `204` when nothing is connected (the data deletion still runs).

**Account deletion** revokes every connection of an enabled provider at the provider (best effort,
before the erase transaction, after the password check), then the `ON DELETE CASCADE` from
`athletes` removes connections and OAuth states with everything else. `reapply_deletions` (after a
backup restore) does not call providers: those tokens were already revoked.

## 10. Configuration

| Setting | Default | Meaning |
|---|---|---|
| `PUBLIC_BASE_URL` | `http://localhost:3000` | The app's public origin; the OAuth `redirect_uri` is built from it. Must be `https` in staging/production when a provider is enabled. |
| `PROVIDER_TOKEN_KEY` | unset | Fernet key(s), section 7. |
| `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET` | unset | Enable WHOOP. The secret also verifies webhooks. |
| `WHOOP_SCOPES` | `offline read:recovery read:sleep read:workout read:profile` | Requested scopes. |
| `WHOOP_AUTHORIZE_URL` | `https://api.prod.whoop.com/oauth/oauth2/auth` | |
| `WHOOP_TOKEN_URL` | `https://api.prod.whoop.com/oauth/oauth2/token` | |
| `WHOOP_API_BASE_URL` | `https://api.prod.whoop.com/developer` | |
| `INTEGRATION_HTTP_TIMEOUT_SECONDS` | 10 | Per call. |
| `INTEGRATION_BACKFILL_DAYS` | 30 | Initial backfill. |
| `INTEGRATION_MAX_PAGES` | 20 | Per collection per fetch. |
| `CONNECTION_START_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS` | 10 / 3600 | Per user. |
| `CONNECTION_SYNC_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS` | 6 / 3600 | Per user. |
| `INTEGRATIONS_FAKE` | false | Section 11. Refused unless `APP_ENV` is `development` or `test`. |

## 11. Fake provider (tests and e2e)

`app.integrations.fake_whoop.FakeWhoop` is an in-memory WHOOP server behind an
`httpx2.MockTransport`: OAuth token exchange and refresh (rotating tokens), profile, the three
collections with `limit` / `start` / `end` / `nextToken` paging, records by id, `DELETE
/v2/user/access`, failure injection (`401`, `429`, `5xx`) and a call log. Records have exactly the
documented shape (`backend/tests/fixtures/whoop/*.json`). Tests build the provider registry
with it (no network).

`INTEGRATIONS_FAKE=1` (development and test only; the app refuses to start with it elsewhere)
enables WHOOP with fake credentials and the fake transport, and mounts
`GET /api/v1/fake-providers/whoop/authorize`: a plain consent page ("Allow" / "Deny") that
redirects to this app's own callback path with a fake code. Each consent creates a new fake WHOOP
user with a few days of generated workouts, sleeps and recoveries, so the frontend e2e runs the
whole connect, sync and disconnect flow. Webhooks in fake mode are signed with the fake client
secret `fake-whoop-client-secret`.
