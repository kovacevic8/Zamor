# Provider integrations (WHOOP, Garmin)

Contract for server-side wearable integrations: binding defaults in docs/PROGRESS.md "WHOOP and
Garmin integrations — plan" (defaults 1-7, AC I-1..I-6). Code: `backend/app/integrations/`
(provider adapters, HTTP client, token cipher, fake provider), `backend/app/services/connections.py`
(business logic), `backend/app/api/routes/connections.py` (thin routes). Storage reuses the Phase 6
import path (`app.services.imports.store_import`): provider data lands in `wearable_workouts`
and `recovery_metrics` exactly like an Apple Health import, with `source_app` = the provider, and
goes through the same review (nothing counts toward load until the athlete confirms a workout).

Neither provider app can be registered from the repository: the code is built against the
documented formats (fixtures in `backend/tests/fixtures/whoop/` and `.../garmin/`), every
provider URL is a setting, and live verification is on the pre-launch checklist. Sections 3-6
and 11 describe WHOOP; Garmin (push model) is section 12, which also lists what differs.

## 1. Provider model

| Provider | Status | Auth | Data in | Enabled when |
|---|---|---|---|---|
| `whoop` | J2 (this contract) | OAuth 2.0 authorization code + refresh token (`offline` scope), `state` | backfill pull, signed webhooks, daily reconciliation pull | `WHOOP_CLIENT_ID` and `WHOOP_CLIENT_SECRET` set (or `INTEGRATIONS_FAKE=1` in development/test) |
| `garmin` | J3 (section 12) | OAuth 2.0 authorization code + PKCE (S256), `state`; refresh token | push / ping notifications on a secret path; backfill requested on connect and on sync (delivered the same way); no scheduled pull | `GARMIN_CLIENT_ID`, `GARMIN_CLIENT_SECRET` and `GARMIN_WEBHOOK_PATH_SECRET` set (or `INTEGRATIONS_FAKE=1`) |

The adapter protocol (`app.integrations.base.Provider`, WHOOP's pull adapter; Garmin implements
the OAuth half and its own push methods, section 12):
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
   `INTEGRATION_MAX_PAGES` pages per collection, HTTP timeouts and the request time budget,
   section 6), and redirect `303` to
   `{redirect_after}?connected=whoop`, or on failure to `{redirect_after}?error=<code>&provider=whoop`
   (codes in section 8). A backfill that fails after a successful connect still redirects with
   `connected=whoop`; the connection then shows `last_error_code` and the next sync or the daily
   job fills the gap. A user who denies consent comes back with `error=access_denied`.
4. Reconnecting (start + callback again) replaces the tokens of the existing row and sets it
   `active` again. Reconnecting with a **different** provider account (J6 decision a): once
   the new connection is stored, the old account's access is revoked at the provider, best
   effort with its last access token (no refresh), unless another athlete's connection is
   `active` for that old account; data imported from the old account stays under the same
   source (`source_app`), like any imported data, until the athlete deletes it.
5. `account_in_use` (J6): the refused connect's new tokens are simply dropped, **never
   revoked**: a provider revocation is account-wide (WHOOP `DELETE /v2/user/access`, Garmin
   deregistration) and would end the other athlete's working connection.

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
`select_recovery_source` (default 3), section 13.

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
| `sleep.updated`, `sleep.deleted`, `recovery.updated`, `recovery.deleted` (v2 recovery ids are the sleep's id) | answered `204` first; then, as a background task with its own database session (like Garmin pings, section 12.5), re-sync recovery values (sleeps and recoveries) for the last 7 days, extended back to the sleep's own date when an `updated` sleep is older; values no longer reported in that window are deleted. The task re-reads the connection and does nothing unless it is still `active` for the same WHOOP user |
| anything else | `204`, ignored |

Always `204` once the signature is valid and the user is known, including when the provider
call fails (for sleep and recovery events the call is made after the `204`) (logged with a code, stored as the connection's `last_error_code`; the daily
reconciliation pull covers the gap), so WHOOP does not hammer the endpoint. Replays are
harmless: every action is idempotent. Log lines carry the event type, the connection id and
codes, never ids from the payload beyond that, never tokens or bodies.

## 6. Sync schedule

| When | Window | Notes |
|---|---|---|
| Connect (callback) | last `INTEGRATION_BACKFILL_DAYS` (30) | synchronous, bounded by the request time budget (below) |
| `POST /connections/{provider}/sync` | from `last_sync_at - 2 days` (or the backfill window when never synced) to now | athlete-triggered, `CONNECTION_SYNC_RATE_LIMIT_*` (6 per hour); bounded by the request time budget |
| Webhook | one record, or the last 7 days of recovery (after the `204`) | section 5 |
| Daily job step `provider_connections_synced` | last 3 days, or from the sync start above when that is earlier (a fetch cut short by the time budget, or never completed); every `active` connection of an enabled provider | reconciliation for missed webhooks and unfinished fetches; refreshes tokens; no time budget (not behind the proxy) |

A collection fetch pages with `limit=25`, `start` (inclusive) and `end` (exclusive) in ISO-8601
UTC and `nextToken` until `next_token` is empty or `INTEGRATION_MAX_PAGES` (20) is reached (then
the fetch is incomplete: new items are stored, nothing is deleted). Sleeps and recoveries are
fetched from 3 days before the window start (`RECOVERY_FETCH_MARGIN`) so that every wake-up
date inside the window is complete; only dates from the window start on are written or deleted.

**Request time budget.** Everything the connect callback does with the provider (code exchange,
user-id lookup, revoking a previous account, backfill) shares one budget, and so does a fetch made
inside an HTTP request (the connect backfill in the
callback, `POST /connections/whoop/sync`) has a total budget of
`INTEGRATION_REQUEST_BUDGET_SECONDS` (60 s), retries and `Retry-After` waits included, so it ends
well inside the proxy's 3 minute timeout (docs/DEPLOYMENT.md). No call starts once the budget is
spent, and a retry whose wait would outlast it is not made. Then: the workouts read so far are
stored (each stands alone); recovery values are stored only when both the sleep and the recovery
collections were read in full (a partial sleep list would under-count a day's sleep and replace
a correct value); nothing is deleted. The connection's error state is cleared but `last_sync_at`
is **not** advanced, so the next sync starts from the same point and the daily job (which has no
budget) fetches the rest; the sync answers `200` with `complete: false`, the callback redirects
with `connected=` as usual. Running out of time is not a provider failure and is never a
`last_error_code`. Chosen over moving the connect backfill to a background task: one code path
for sync and connect, and the athlete sees the first data on arrival in most cases.

**Failures.** Each HTTP call has a timeout (`INTEGRATION_HTTP_TIMEOUT_SECONDS`, 10 s) and up
to 2 retries with exponential backoff on `429` (honouring `Retry-After` up to 30 s), `5xx` and
transport errors; then `provider_unavailable`. A response that arrives but cannot be read
(any other `httpx2` error, e.g. a body that does not match its `Content-Encoding`) is
`invalid_response` at once, without retries. `expires_in` is clamped to at most one year.
An authorization failure (the refresh token is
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
| `GET /api/v1/connections` | `200 {providers: [ConnectionOut], backfill_days}`, every known provider (`whoop`, `garmin`); `backfill_days` = `INTEGRATION_BACKFILL_DAYS` (how much history a new connection imports) |
| `POST /api/v1/connections/{provider}/start` body `{return_to?}` | `200 {authorize_url}`; `409 provider_disabled`; `429 rate_limited` |
| `GET /api/v1/connections/{provider}/callback?code&state[&error]` | `303` to `{return_to}?connected={provider}` or `?error=<code>&provider={provider}` |
| `POST /api/v1/connections/{provider}/sync` | `200 {connection, counts, complete}` (`complete: false` when the request time budget ran out, section 6; always true for Garmin); `409 provider_disabled` / `not_connected` (also when the connection is removed while the sync runs) / `reconnect_required`; `429`; `503 provider_unavailable` |
| `DELETE /api/v1/connections/{provider}?delete_data=false` | `204` (idempotent) |
| `POST /api/v1/webhooks/whoop` | `204`; `401 invalid_signature`; `413`; `422` |
| `POST /api/v1/webhooks/garmin/{GARMIN_WEBHOOK_PATH_SECRET}` | `200`; `404` (wrong secret or Garmin disabled); `413`; `422` (section 12.5) |

`ConnectionOut`: `{provider, enabled, status: not_connected|active|error|revoked, connected_at,
last_sync_at, last_error_code}`. Never a token, scope list or external user id.

Callback error codes (`?error=`): `invalid_state` (unknown, expired, used, other athlete or
provider), `access_denied` (the athlete declined), `not_signed_in`, `provider_disabled`,
`exchange_failed` (the provider refused the code), `provider_unavailable`, `account_in_use`
(this provider account is connected to another Zamor account).

`last_error_code` values: `provider_unavailable`, `auth_failed` (one authorization failure),
`reauthorize` (status `error`), `token_unreadable` (status `error`), `invalid_response` (the
provider sent something we could not read), `permissions_missing` (Garmin, status `error`: the
athlete withdrew a permission Zamor needs; J6 decision d, distinct from `reauthorize`, which
follows repeated authorization failures).

## 9. Disconnect and deletion

`DELETE /connections/{provider}?delete_data=false|true`: revoke at the provider first, best
effort (`DELETE /v2/user/access`; any failure, of any kind, is logged by code / class name and
does not stop the disconnect or an account deletion), **skipped** when another athlete's
connection to the same provider account is `active` (a revocation is account-wide); then lock
the connection row (`SELECT ... FOR UPDATE`) and delete it (tokens with it). With `delete_data=true` also delete
that source's `unreviewed`, `ignored` and orphaned workouts, all its `recovery_metrics` rows and
its `import_batches` (counts only). Workouts the athlete linked to or added as a session stay:
those sessions are the athlete's own record (they can unlink and delete the workout from the
review screen). Idempotent: `204` when nothing is connected (the data deletion still runs).

**Store vs disconnect (J6).** Every provider store (sync, backfill, daily job, WHOOP webhook,
Garmin push and ping) runs in one transaction that first locks the connection row and stores
only while it exists and is `active` (`ProviderStoreOptions.connection_id`); disconnect takes
the same lock before deleting. Data fetched while the athlete disconnects is therefore either
stored before the disconnect (and then deleted with `delete_data=true`) or not stored at all;
the webhook / ping is answered normally. Handlers keep connection ids, never attributes of a
row that may have been deleted.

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
| `WHOOP_API_BASE_URL` | `https://api.prod.whoop.com/developer` | Deployed with WHOOP enabled: the three WHOOP URLs must be https. |
| `INTEGRATION_HTTP_TIMEOUT_SECONDS` | 10 | Per call. |
| `INTEGRATION_BACKFILL_DAYS` | 30 | Initial backfill. |
| `INTEGRATION_MAX_PAGES` | 20 | Per collection per fetch. |
| `INTEGRATION_REQUEST_BUDGET_SECONDS` | 60 (at most 150) | Total time of a WHOOP fetch inside a request (connect backfill, sync), retries and waits included; section 6. Keep it below the proxy's 3 minute `/api` timeout. |
| `CONNECTION_START_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS` | 10 / 3600 | Per user. |
| `CONNECTION_SYNC_RATE_LIMIT_ATTEMPTS` / `_WINDOW_SECONDS` | 6 / 3600 | Per user. |
| `GARMIN_CLIENT_ID`, `GARMIN_CLIENT_SECRET` | unset | Garmin client credentials (section 12). |
| `GARMIN_WEBHOOK_PATH_SECRET` | unset | The last path segment of the Garmin notification URL; with the two above, enables Garmin. Deployed: at least 32 URL-safe characters, not a placeholder; credentials without it are refused at startup. |
| `GARMIN_AUTHORIZE_URL` | `https://connect.garmin.com/oauth2Confirm` | |
| `GARMIN_TOKEN_URL` | `https://diauth.garmin.com/di-oauth2-service/oauth/token` | Garmin's PDF also links `https://connectapi.garmin.com/di-oauth2-service/oauth/token` (unverified which is current). |
| `GARMIN_API_BASE_URL` | `https://apis.garmin.com` | Every API path is `/wellness-api/rest/...`. Its host is the only host a ping `callbackURL` may name. Deployed: the three Garmin URLs must be https. |
| `GARMIN_REQUIRED_PERMISSIONS` | `ACTIVITY_EXPORT,HEALTH_EXPORT` | Without all of them the connection is `error` / `permissions_missing` (unverified names). |
| `INTEGRATIONS_FAKE` | false | Sections 11 and 12.9. Refused unless `APP_ENV` is `development` or `test`. |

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

## 12. Garmin (Connect Developer Program, Health API)

Access needs Garmin's approval and a commercial licence (pre-launch checklist). Garmin's
field-level specification could not be read from here: the adapter
(`app/integrations/garmin.py`) is built against the commonly documented Health API shapes, every
URL is a setting, and each item marked **(unverified)** below must be checked against the live
API before launch. Fixtures: `backend/tests/fixtures/garmin/`.

### 12.1 OAuth 2.0 with PKCE

Same routes, state rules, redirects and error codes as WHOOP (section 3), plus PKCE:

1. `POST /connections/garmin/start` creates a 256-bit `state` and a **code verifier** (64
   random bytes, base64url: 86 characters). The verifier is stored only encrypted
   (`oauth_states.code_verifier_enc`, the token key, never exported) and only its S256
   challenge (`base64url(sha256(verifier))`, no padding) leaves the server:
   `GARMIN_AUTHORIZE_URL?client_id&response_type=code&code_challenge&code_challenge_method=S256&redirect_uri&state`.
2. Callback (`/api/v1/connections/garmin/callback`, register exactly
   `{PUBLIC_BASE_URL}/api/v1/connections/garmin/callback`): the state is consumed as for WHOOP,
   the verifier decrypted (unreadable -> `exchange_failed`), and the code exchanged at
   `GARMIN_TOKEN_URL` with form fields `grant_type=authorization_code`, `client_id`,
   `client_secret`, `code`, `code_verifier`, `redirect_uri` (client secret in the body:
   **unverified**, Garmin may also accept HTTP Basic). Then `GET
   /wellness-api/rest/user/id` -> `{userId}` (stored as `external_user_id`; one Garmin account,
   one active Zamor account: `account_in_use`), `GET /wellness-api/rest/user/permissions` (a
   JSON array of names; an object with a `permissions` array is accepted too, **unverified**
   shape), then the backfill request (12.4). `last_sync_at` stays null until data arrives.
3. Refresh: `grant_type=refresh_token`, `client_id`, `client_secret`, `refresh_token`, with
   the same lock-and-recheck as WHOOP; the new tokens are committed in their own transaction
   as soon as the provider answers, before any other work, so a later failure in the same
   request never loses a rotated refresh token (J6 decision c, test-guarded); a new refresh token in the response replaces the stored
   one (Garmin's rotation behaviour is **unverified**; both cases work). Access tokens are
   treated as expiring at `expires_in` (about 24 h, **unverified**).
4. Missing permissions (any of `GARMIN_REQUIRED_PERMISSIONS` not granted, at connect, in the
   daily check or by a permission-change notification): status `error`, `last_error_code
   permissions_missing` (J6; the UI asks the athlete to grant the permission in Garmin
   Connect or reconnect), no backfill requested and no data stored. A later notification
   granting them all again, or the daily job's permissions check (12.4: a re-grant may come
   without a notification), sets the connection `active` (only when its `last_error_code` is
   `permissions_missing` and its tokens are kept, and no other athlete's connection is active
   for that Garmin user).

### 12.2 Data mapping

Only these fields are read (default 1). Recovery values are dated by `calendarDate` and kept
when that date is inside the import window (`IMPORT_MAX_AGE_DAYS` back to tomorrow, athlete's
timezone). Within one notification a later summary for the same metric and date replaces an
earlier one (Garmin re-sends updated summaries), and so does a later activity with the same
`summaryId` (J6 decision b: last wins for both); across notifications the newest value
replaces the stored one (provider update rule, section 4 "Updates").

| Garmin summary | Kept | Stored as | Dropped (never stored) |
|---|---|---|---|
| `activities` | `summaryId` -> `source_key` (`[A-Za-z0-9._:-]{1,64}`); `activityType` -> `workout_type` via the engine's `normalize_workout_type` (`TENNIS` -> `tennis`, unknown -> `other`); `startTimeInSeconds` -> `start_at` (UTC); `+ durationInSeconds` -> `end_at`; `averageHeartRateInBeatsPerMinute`, `maxHeartRateInBeatsPerMinute` (20-250), `distanceInMeters` (0-1,000 km) | `wearable_workouts`, `source_app=garmin`, confidence 0.9, `unreviewed`; `local_date` from the athlete's profile timezone (as WHOOP; `startTimeOffsetInSeconds` is not read) | `activityId`, `activityName`, `activityDescription`, `deviceName`, calories, steps, speed/pace, elevation, `manual`, everything else |
| `dailies` | `restingHeartRateInBeatsPerMinute` -> `resting_hr` (20-200) | `recovery_metrics`, confidence 0.9 | steps, distance, calories (active, BMR), intensity minutes, floors, min/avg/max HR, stress, Body Battery, heart-rate samples, everything else |
| `sleeps` | `deepSleepDurationInSeconds + lightSleepDurationInSeconds + remSleepInSeconds` (a missing REM field counts as 0: older devices) / 60 -> `sleep_min` (1-1440, rounded to 0.1) | `recovery_metrics`, confidence 0.8; dated by `calendarDate`, which Garmin documents as the **wake-up date** (**unverified**); one sleep per date (the last one wins: naps are not summed, unlike WHOOP; **unverified** whether Garmin sends naps as separate sleeps) | awake/unmeasurable time, sleep scores, `validation`, respiration, SpO2, sleep level maps |
| `hrv` | `lastNightAvg` -> `hrv_rmssd` (ms, 1-500, rounded to 0.1) | `recovery_metrics`, confidence 0.85 (RMSSD, never mixed with Apple's SDNN) | `lastNight5MinHigh`, `hrvValues`, baseline/status fields |
| any other key (`epochs`, `stressDetails`, `bodyComps`, `pulseox`, `respiration`, `userMetrics`, `manuallyUpdatedActivities`, ...) | nothing | - | everything |

A sentinel test posts the fixtures with unique values in every dropped field and checks that
none reaches any table.

### 12.3 Delivery: push and ping

Garmin is configured (in its developer portal) to send notifications for `dailies`, `sleeps`,
`hrv` and `activities`, plus `deregistrations` and `userPermissionsChange`, to
`https://zamor.example/api/v1/webhooks/garmin/{GARMIN_WEBHOOK_PATH_SECRET}`. Either mode works,
per summary type:

- **Push**: the body carries the summaries: `{"dailies": [{"userId": ..., "summaryId": ...,
  "calendarDate": ..., ...}]}`.
- **Ping**: the body carries a URL per user: `{"dailies": [{"userId": ..., "callbackURL":
  "https://apis.garmin.com/wellness-api/rest/dailies?uploadStartTimeInSeconds=...&uploadEndTimeInSeconds=...&token=..."}]}`;
  we fetch it with that user's bearer token. The response is a JSON array of summaries (an
  object keyed by the summary type is accepted too).

### 12.4 Backfill and the daily job

On connect (after the permission check) and on `POST /connections/garmin/sync`, the server asks
Garmin to re-send a window: `GET /wellness-api/rest/backfill/{dailies|sleeps|hrv|activities}
?summaryStartTimeInSeconds=&summaryEndTimeInSeconds=` (bearer token) for the last
`INTEGRATION_BACKFILL_DAYS` (30) on connect, and from `last_sync_at - 2 days` (or the backfill
window; never before the import window) on sync, split into windows of at most 90 days
(Garmin's limit). `202` / `200` / `204` are success; `409` (a duplicate request for a window
already backfilled, **unverified** status code) also counts as done. The data arrives
asynchronously as notifications; the sync response therefore has zero counts and the UI should
say the data will appear shortly. Same rate limit as WHOOP.

There is **no scheduled pull** for Garmin (push model). The daily job step
`provider_connections_synced` reads `user/permissions` for every active Garmin connection,
and for every one in `error` / `permissions_missing` with its tokens kept (so a re-grant in
Garmin Connect restores it without a reconnect), which refreshes the access token when it has
expired (keeping the refresh token in use) and applies 12.1 item 4; authorization failures
count as for WHOOP (`error` / `reauthorize` after 3) for active connections. For a connection
already waiting for permissions a failed check is only logged: it stays `permissions_missing`
and is checked again the next day.

### 12.5 The notification route

`POST /api/v1/webhooks/garmin/{secret}`, no cookie, no signature (Garmin does not sign
notifications): the path secret is compared in constant time with
`GARMIN_WEBHOOK_PATH_SECRET`; a different secret, or Garmin disabled, is `404` before the body
is read. Then:

- Body at most 2 MiB (`413`; the production proxy's default `/api` limit is the same 2 MiB),
  JSON object (else `422`). Unknown keys and unreadable items are ignored (counted in the log).
- Every item's `userId` must map to a Garmin connection; otherwise the item is ignored.
  Summaries (push and ping) are stored only for an `active` connection.
- `deregistrations`: every `active` or `error` connection of that Garmin user becomes
  `revoked`, its tokens deleted (nothing is called at Garmin: access already ended). The
  athlete sees "revoked" and can reconnect or disconnect; imported data stays until they
  choose to delete it.
- `userPermissionsChange`: 12.1 item 4.
- Push summaries are mapped (12.2) and stored through the shared import path (one
  `import_batches` row per notification and connection), `last_sync_at` set.
- Ping URLs that pass the guard (12.7) are fetched **after** the `200` is sent (a background
  task with its own database session), at most 50 per notification; a failure is recorded on
  that connection (`last_error_code`) and the next sync or backfill re-requests the window.

The response is `200` with an empty body once the secret is right and the body is readable,
whether or not anything matched, so Garmin does not retry. Replays are harmless: activities are
idempotent by `summaryId`, recovery values by metric and date.

### 12.6 Disconnect and deletion

As section 9; the revocation call is `DELETE /wellness-api/rest/user/registration` (`200` /
`202` / `204`; best effort). A connection already `revoked` by Garmin has no tokens: nothing is
called. Account deletion deregisters every Garmin connection the same way.

### 12.7 Security

- PKCE verifier and tokens encrypted at rest (section 7), never logged, returned or exported.
- The path secret is the notification route's only authentication: at least 32 URL-safe
  characters in deployed environments; it must never be logged. Production runs uvicorn with
  `--no-access-log` and the proxy keeps no access log (docs/DEPLOYMENT.md); keep it that way, or
  redact `/api/v1/webhooks/garmin/*` if access logs are ever enabled. Rotate it by changing the
  setting and the URL in Garmin's portal together.
- **SSRF guard** (`safe_callback_url`): a ping `callbackURL` is fetched only when it is `https`,
  its host is exactly the host of `GARMIN_API_BASE_URL` (case-insensitive; no user info, no
  port other than 443, no backslash, whitespace or control characters), its path is exactly
  `/wellness-api/rest/{the summary type of that ping}`, its query has only URL-safe characters,
  it has no fragment and is at most 2048 characters. The request goes to the URL rebuilt from
  those validated parts, never the raw string; redirects are not followed. Anything else is
  dropped without any outbound request (tests: other host, `http`, user info and `@` tricks,
  look-alike host, port, other path, IP literal, scheme-relative, fragment).
- The `httpx2` logger is raised to WARNING: its INFO request lines would contain a ping URL's
  pull token.
- Owner-only, like WHOOP (default 7).

### 12.8 Unverified items (pre-launch checklist: verify with an approved Garmin app)

1. Token endpoint host (`diauth.garmin.com` vs `connectapi.garmin.com`), client secret in the
   form body, refresh-token rotation, access-token lifetime.
2. `user/id` and `user/permissions` response shapes; permission names `ACTIVITY_EXPORT`,
   `HEALTH_EXPORT`.
3. Field names: `restingHeartRateInBeatsPerMinute`, `deepSleepDurationInSeconds`,
   `lightSleepDurationInSeconds`, `remSleepInSeconds`, `lastNightAvg`, activity fields;
   `summaryId` format.
4. Sleep `calendarDate` is the wake-up date; how naps are delivered.
5. Backfill: `202` on success, `409` for duplicates, the 90-day limit, which summary types
   backfill supports for an OAuth 2.0 app.
6. Ping response body shape (array vs object) and whether the bearer token is required on
   callback URLs; whether Garmin requires a response within a fixed time.
7. Notification payload size (our limit 2 MiB) and the exact deregistration /
   permission-change bodies.
8. `activityType` values beyond the engine's mapping table (unknown -> `other`).

### 12.9 Fake Garmin (tests and e2e)

`app.integrations.fake_garmin.FakeGarmin` is an in-memory Garmin behind an
`httpx2.MockTransport`: token endpoint (authorization code **with PKCE verification**: the
code is bound to the challenge and the exchange must present the matching verifier; rotating
refresh tokens), `user/id`, `user/permissions`, `DELETE user/registration`, the backfill
endpoints (a duplicate window answers `409`) and ping callback URLs, failure injection and a
call log. A backfill request queues the matching summaries as notification bodies (push, or
ping for the types in `ping_kinds`) in `outbox`. Tests post them to the real webhook route.

`INTEGRATIONS_FAKE=1` also enables Garmin (path secret
`fake-garmin-webhook-path-secret-0123456789`) and mounts
`GET /api/v1/fake-providers/garmin/authorize` (Allow / Deny consent page; each consent creates
a fake Garmin user with a week of dailies, sleeps, HRV and three activities). After the
callback and after a sync, the routes deliver the queued notifications in-process through the
same notification handler (`garmin_notifications.deliver_fake_garmin`): dailies arrive by
ping, the rest by push, so the frontend e2e sees data right after connecting.

## 13. Which source the summaries use (J4)

When several source apps hold the same recovery metric (`resting_hr`, `hrv_sdnn`, `hrv_rmssd`,
`sleep_min`), `GET /recovery`, the response analyses (`GET /insights/associations`) and the Ask
Zamor facts (`r.*`) all use **one** source per metric: the engine's `select_recovery_source`
over every stored value up to today, i.e. the source app with the most distinct days in the 28
days ending today; ties in the fixed order `whoop`, `garmin`, `apple_health`,
`health_connect`. The other sources stay stored and are listed in `GET /recovery` as
`other_sources` ("also from"); their values never mix into the chosen series. `hrv_sdnn` and
`hrv_rmssd` are separate metrics and never compete. Deterministic (docs/LOAD_MODEL.md section
11.2, docs/API.md "Recovery").
