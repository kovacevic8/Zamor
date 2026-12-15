# Data model

All tables: `id` (UUID), `created_at`, `updated_at` (UTC; exceptions: the append-only
`rate_limit_events` counter has no `updated_at`, see "Operational: rate limiting", and the
`job_runs` marker has `started_at`/`finished_at` instead, see "Operational: job runs", and the
`account_deletions` ledger has `deleted_at` only, see "Operational: deletion ledger"). Athlete-owned rows have `athlete_id`
and are filtered by it in every query. Values that can be estimated carry `source`
(`reported|wearable|video|ai_estimated`) and `confidence` (0–1).

## Phase 1
| Table | Key fields |
|---|---|
| `users` | email (unique, lowercased), password_hash (argon2id), is_active, token_version (int, default 0; incremented on password change, password reset and `logout-all`; embedded in every JWT as `tv` and checked on every request); launch final (migration 0017): email_verified_at? (timestamptz; null = unverified, including every account created before 0017), terms_accepted_at?, terms_version? (String 16), privacy_version? (String 16) (set at signup; null for older accounts); Phase 7b (migration 0024): primary_use (String 16, NOT NULL, server default `'athlete'`: `athlete|staff|guardian`, chosen at signup and changeable through `PATCH /auth/profile`; `staff` / `guardian` only for people aged 18 or over; picks the home screen only and grants no access to anyone's data; every account still has its own `athletes` row and log; rows from before 0024 read `athlete`; exported in the account profile, JSON/CSV/PDF; downgrade drops the column) |
| `athletes` | user_id (1:1), display_name, date_of_birth, is_minor, primary_sport (`Sport`; required at signup since Phase 7, rows from before migration 0020 keep `tennis`), secondary_sports (Phase 7, migration 0020: JSON array of distinct `Sport` values, never containing `primary_sport`, at most 5, athlete's order; NOT NULL, server default `[]`), handedness? (`Handedness`: `left|right`), timezone (IANA name), units (`Units`: `metric|imperial`) |
| `sessions` | athlete_id, session_date, sport, duration_min?, session_rpe?, surface?, notes?, original_text, parse_run_id?, overall_confidence, source; Phase 4: temperature_band?, humidity_band?, indoor? (below) |
| `activities` | session_id, position (order), name_raw, canonical_id?, kind, duration_min?, sets?, reps?, load_kg?, count?, count_unit?, intensity?, rpe?, side?, confidence, source, assumptions (JSON array), reported_distance_m? (Float, metres; migration 0029; entered by hand, not a `ParsedActivity` field) |
| `parse_runs` | athlete_id, input_text?, model, prompt_version, kb_version, raw_output? (JSON), status (`success|failure`), errors? (JSON), latency_ms, attempts, scrubbed_at? |
| `corrections` | athlete_id, session_id, activity_id?, field, before (JSON), after (JSON) |

`activities.reported_distance_m` (Float, nullable, metres; migration 0029, 2026-12-04) is the one
`activities` column that is not a `ParsedActivity` field: entered by hand (`activity_distances`
on `POST /sessions`, `reported_distance_m` on the activity PATCH), never filled by the parser, summed
into the running-distance site counts (docs/LOAD_MODEL.md section 15) and not part of any load
estimate. Covered by account export (the `activities` table is exported column for column) and
by deletion (the row goes with its session).

`activities` columns otherwise mirror `ParsedActivity` exactly. If `ParsedActivity` changes, this table and
this doc change in the same PR. `activities` is owned through `sessions.athlete_id`; every
activity query joins through its session and filters by the owner.

`corrections` is append-only, one row per corrected field. `session_id` is always set.
`activity_id` is set for an activity-level correction (`PATCH /sessions/{id}/activities/{position}`;
`field` is a `ParsedActivity` column) and null for a session-level one (`PATCH /sessions/{id}`;
`field` is `session_rpe`, `duration_min`, `surface`, `notes` or, from Phase 4,
`temperature_band`, `humidity_band`, `indoor`). `before`/`after` are the JSON
values (enums as their string; JSON `null` when unset). Phase 1 rows were activity-level only;
migration 0002 added `session_id` and backfilled it from the activity.

`parse_runs.input_text`, `raw_output` and `errors` are nullable only because they are scrubbed on
session deletion and by the retention job (below); a freshly written row always has `input_text`,
and `raw_output`/`errors` are set according to `status`.

Phase 1 API DTOs live in `backend/app/schemas/auth.py` and `backend/app/schemas/session.py` and
are documented in `docs/API.md`.

### Column notes (Phase 1 implementation)
- Ids are SQLAlchemy `Uuid` (native `uuid` on Postgres, `CHAR(32)` on SQLite); timestamps are
  `DateTime(timezone=True)` and always read back as UTC-aware values on both backends.
- Enum columns (`sport`, `kind`, `intensity`, `side`, `source`, `surface`, `handedness`, `units`,
  `parse_runs.status`) are `String` holding the lowercase `StrEnum` values; the DTO layer validates.
- JSON columns are `JSON` on SQLite and `JSONB` on Postgres. `corrections.before` / `after` are
  NOT NULL and store JSON `null` when the field was unset; `parse_runs.raw_output` / `errors`
  are nullable and use SQL NULL when scrubbed.
- Indexes / constraints: `users.email` unique; `athletes.user_id` unique; `sessions.athlete_id`,
  `parse_runs.athlete_id`, `activities.session_id`, `corrections.athlete_id`,
  `corrections.session_id`, `corrections.activity_id` indexed; `activities (session_id, position)`
  unique; `sessions.parse_run_id` unique where not null (`uq_sessions_parse_run_id`, a partial
  unique index, migration 0015, hardening H1: one parse run backs at most one session, so a
  repeated save cannot double count and deleting a session scrubs only its own run).
- Foreign keys: `athletes -> users`, `sessions/parse_runs/corrections -> athletes`,
  `activities -> sessions`, `corrections -> sessions`, `corrections -> activities` are
  `ON DELETE CASCADE`; `sessions.parse_run_id -> parse_runs` is `ON DELETE SET NULL`.
- `corrections` written by one PATCH share one `created_at` and are written in `ParsedActivity`
  field order for activity-level rows (`ACTIVITY_FIELD_ORDER` in `backend/app/db/models.py`) and
  in `session_rpe, duration_min, surface, notes` order for session-level rows
  (`SESSION_FIELD_ORDER`). Read back, rows sharing a `created_at` follow activity field order,
  then session field order (`correction_field_rank`: the level is part of the rank because
  `duration_min` exists at both levels); the relationship `order_by` and the API's
  `corrections` list agree.
- Migrations: `backend/alembic/versions/0001_phase1_tables.py`,
  `0002_session_level_corrections.py` (both reversible; 0002 backfills `corrections.session_id`
  from the activity and, on downgrade, deletes the session-level rows 0001 cannot hold),
  `0003_load_estimates.py` and `0004_load_estimate_source.py` (Phase 2, below),
  `0005_waitlist_signups.py` (pre-launch waitlist, below), `0006_phase3_tables.py` (Phase 3,
  below), `0007_phase4_tables.py` (Phase 4, below) and
  `0008_match_score_optional_retired_by.py` (Phase 5 T0, below), `0009_phase5_sharing.py`
  (Phase 5 T1, below), `0010_phase5_planning.py` (Phase 5 T3) and
  `0011_phase6_integrations.py` (Phase 6, below), `0012_rate_limit_events.py`,
  `0013_job_runs.py` and `0014_account_deletions.py` (launch readiness, below) and
  `0015_sessions_parse_run_unique.py` (hardening H1: before creating the unique index it keeps,
  per parse run, the earliest session's reference (`created_at`, then `id`) and sets the later
  duplicates' `parse_run_id` to NULL, deleting nothing; downgrade drops the index and does not
  restore the cleared references), `0016`-`0019` (launch final, below) and
  `0020_athlete_secondary_sports.py` (Phase 7: adds `athletes.secondary_sports` NOT NULL with
  server default `'[]'`, so every existing athlete reads back `[]` and keeps their
  `primary_sport`; downgrade drops the column); the ORM
  models in `backend/app/db/models.py` are the reference and `make test-db` asserts that
  Alembic's autogenerate finds no drift between the migrated schema and the models.

### Deletion and retention
`DELETE /api/v1/sessions/{id}` hard-deletes the session row, its `activities` and every
`corrections` row of the session, activity-level and session-level (cascade). The session's own
`parse_runs` row (no other session can reference it: `uq_sessions_parse_run_id`) is **scrubbed**, not deleted: `input_text`, `raw_output` and `errors` are set to
null and `scrubbed_at` is set; `model`, `prompt_version`, `kb_version`, `status`, `latency_ms` and
`attempts` are kept for parser-quality metrics. A test proves the athlete's text is gone after
deletion.

**Retention of unlinked parse runs** (Phase 2; product-owner decision 2026-09-28): a parse run
that no session references is scrubbed the same way once it is `PARSE_RUN_RETENTION_DAYS`
(default 30, minimum 1) days old. That covers every run that never led to a saved session (an
abandoned draft, a failed parse, the earlier run of a clarification re-parse that a later run
superseded); the only other unreferenced runs are those whose session was deleted, which are
already scrubbed. Scrubbing, not deleting, keeps the parser-quality metadata, exactly as on
session deletion. A run created exactly `retention_days` ago counts as stale; runs already
scrubbed keep their `scrubbed_at`; runs a session references are never touched by the job
(they are scrubbed when the session is deleted). It is step 1 of the daily job
(`python -m app.jobs.daily`, see "Retention windows" below); `make scrub-parse-runs`
(`python -m app.jobs.scrub_parse_runs [--days N] [--dry-run]`) still runs this step alone.
Full account export and deletion: "Account export and deletion (Phase 6)" below (an account's
parse runs are exported with their text unless scrubbed, and deleted, not scrubbed, with the
account).

### Retention windows (all in one place)
Every time-based window, and what enforces it. The daily job is `python -m app.jobs.daily`
(`make jobs-daily`; docs/ARCHITECTURE.md "Scheduled jobs"); it is global across athletes,
idempotent (a second run changes nothing) and logs counts only.

| Data | Window | What happens | Enforced by |
|---|---|---|---|
| `parse_runs` not referenced by any session (never saved, failed, superseded) | 30 days (`PARSE_RUN_RETENTION_DAYS`) after `created_at`, inclusive | `input_text`, `raw_output`, `errors` set to NULL, `scrubbed_at` set; metadata kept | daily job step 1 (`app.services.retention.scrub_stale_parse_runs`) |
| `parse_runs` referenced by a session (at most one, `uq_sessions_parse_run_id`) | none while the session exists | scrubbed when the session goes | `DELETE /sessions/{id}` |
| `rate_limit_events` | eligible for deletion once older than the longest configured limiter window (at least 24 h); the job runs once a day, so a row lives up to about 48 h | rows deleted | daily job step 2 (`app.core.rate_limit.prune_rate_limit_events`) |
| `import_jobs` still `processing` (a background Apple Health import whose worker died: a restart or a crash) | more than 1 hour after `created_at` | `status` -> `failed`, `error_code` `import_failed`, `finished_at` set; its upload file is older than an hour too and goes in the next step. `GET /imports/jobs/{id}` applies the same rule when it reads such a job | daily job step 3 (`app.services.retention.fail_stuck_import_jobs`) |
| Upload temp files `zamor-import-*.upload` in `IMPORT_TMP_DIR` (else the system temp dir) | more than 1 hour since last write | file deleted (normally already deleted in `finally` right after parsing; this catches a killed worker). Only regular files directly in the directory whose whole name matches; never a symlink, a directory or another name. Never the upload of an import job still `processing` (renamed `zamor-import-job_<job id hex>.upload` once its job row exists; the stuck-job sweep, step 3, fails jobs older than an hour first) | daily job step 4 (`app.core.uploads.remove_stale_temp_files`) |
| `coach_qa_audit` rows still `pending` | more than 1 hour after `created_at` | `status` -> `unavailable` (the attempt keeps counting toward the daily limit); nothing else changes | daily job step 5 (`app.services.retention.release_stale_coach_qa_reservations`) |
| `job_runs` | 90 days after `started_at` | rows deleted | daily job step 6 (`app.services.retention.prune_job_runs`) |
| `account_deletions` (the deletion ledger: a deleted user's random id and the time, nothing else) | 35 days after `deleted_at` (longer than the 14-day backup window) | rows deleted | daily job step 7 (`app.services.retention.prune_account_deletions`) |
| `auth_tokens` (emailed link token hashes) | 24 h (verify, email change) / 30 min (reset) validity, single use; rows deleted 1 day after `expires_at` | rows deleted | daily job step 9 (`app.services.retention.prune_auth_tokens`); account deletion |
| `oauth_states` (provider connect flows) | 10 minutes (`expires_at`), single use | expired rows (used or not) deleted | daily job step 8 (`app.services.connections.prune_oauth_states`) |
| `waitlist_signups` | `WAITLIST_RETENTION_DAYS` (180) after `created_at` | rows deleted | daily job step 10 (`app.services.retention.prune_waitlist_signups`); also deleted with an account of the same email |
| `grants` never accepted (`accepted_at` NULL), whether or not they were attached to an account (final review: deciding on the attach would let the owner learn from which old invitations disappear whether the address had an account) | 30 days after the invitation ended: revoked (`revoked_at`), declined (`declined_at`) or past `ends_at`, whichever came first | rows deleted (they never allowed a read, so no access-log row points at them). Accepted grants are never deleted (the access log keeps its reference) | daily job step 11 (`app.services.retention.prune_unattached_invitations`) |
| `import_jobs` finished (`done` or `failed`) | 30 days after `created_at` | rows deleted (the import's record stays in `import_batches`) | daily job step 12 (`app.services.retention.prune_import_jobs`); `DELETE /recovery?source_app=apple_health` and account deletion |
| `memberships` team invitations never accepted (`accepted_at` NULL; Phase 7b), whether or not they reached an account | 30 days (`MEMBERSHIP_INVITATION_RETENTION_DAYS`) after they ended: declined or withdrawn (`valid_to`) or past `invite_expires_at` (14 days after creation), whichever came first | rows deleted; accepted memberships (ended ones included) are roster history and stay | daily job step 13 (`app.services.retention.prune_membership_invitations`); account deletion |
| `provider_connections` (encrypted provider tokens) | none while connected | the row and its tokens deleted on disconnect (after revoking at the provider) or with the account | `DELETE /connections/{provider}`; account deletion |
| `pg_dump` backups (docs/DEPLOYMENT.md "Backups") | no copy older than 14 days (host files deleted at 13 whole days, off-host lifecycle 13 days) | the whole dump file deleted. A dump holds **everything in the database at dump time**, including accounts deleted since; a restore re-applies those deletions from the ledger (docs/DEPLOYMENT.md "Restore") | host cron (`find -mtime +12 -delete`, which also removes saved `zamor-ledger-*` files) and the off-host copy's own expiry |
| `ai_activity_profiles` (the descriptor sent to the AI estimator, raw answers, checks; "AI activity profiles") | none | kept until the account is deleted, also after the session that scheduled the profile is edited or deleted | account deletion |
| Every athlete-owned table (sessions, wellness, soreness, matches, equipment, wearable data, `coach_qa_audit`, ...) | none | kept until the athlete deletes the entry or the account | the delete endpoints; account deletion |
| `access_log` | none (append-only) | rows go with the owner; a deleted viewer is anonymised | account deletion |
| `audit_events` (Phase 7b) | none (append-only) | rows go with the subject athlete; a deleted actor is anonymised | account deletion |

## Phase 2
| Table | Key fields |
|---|---|
| `load_estimates` | session_id (unique, 1:1 with `sessions`), athlete_id, kb_version, engine_version, session_rpe_load?, regional (JSON: `RegionalLoadResult`), confidence?, source, computed_at, estimator_version? (String 64), estimator_model? (String 64) (both from migration 0027) |

`load_estimates` holds one row per session: the deterministic engine's estimate of that session
(docs/LOAD_MODEL.md; API shape `LoadEstimate` in `backend/app/schemas/load.py`, documented in
docs/API.md "Load endpoints"). Every value is a relative estimate in AU; `confidence` is the
value-weighted mean of the exposure confidences (null when nothing was mapped), `source` is
the least certain source among the session and its activities (`reported < wearable < video <
ai_estimated`; docs/LOAD_MODEL.md section 6.3, so every estimate carries a confidence and a
source) and `session_rpe_load` is null when the session has no duration or no RPE. The row is a
pure function of the session, the knowledge base and the engine, so:
- it is written after every session write (`POST /sessions`, both PATCHes) through
  `app.services.sessions.on_session_changed` -> `app.services.load.store_estimate`;
- a session without a row (saved before Phase 2) gets one **lazily** on its first read
  (`GET /load/weekly`, `GET /load/sessions/{id}`) or on `POST /load/recompute`;
- if the write-time computation fails, the session write still succeeds, any previous row for
  that session is dropped, and the next read computes it (ids only are logged);
- a row whose `kb_version` / `engine_version` differ from the current ones is **stale**: reads
  report it as such and keep using it; only `POST /load/recompute` (stale rows; all with
  `force=true`) rewrites it;
- **KB 0.5.0 / engine 0.5.1 (region coverage, no migration):** region ids are not a database
  enum; they live inside the `regional` JSON and in `soreness_entries.region_id` (String 80) and
  are validated against `backend/knowledge_base/body_regions.yaml`. KB 0.5.0 adds `neck`,
  `upper_arm`, `hand`, `shin` and `foot` and keeps every existing id (`ankle_foot` is now
  displayed as "Ankle"), so no stored row is orphaned and no column changes. Every
  `load_estimates` row written before is stale by the rule above: it lacks the new regions and
  holds the pre-split `ankle_foot` values until recomputed. `soreness_entries` rows are not
  touched: an `ankle_foot` entry logged earlier now reads "Ankle" (docs/LOAD_MODEL.md 12.1);
- **KB 0.6.0 / engine 0.6.0 (per-structure estimates, no migration, nothing stored):** the
  estimates per muscle, tendon, fascia and ligament (docs/LOAD_MODEL.md section 13) are derived
  at read time from the `regional` JSON a row already holds (each exposure's `contributions`
  name the activity and its amount) and the current knowledge base. No table, column or stored
  JSON holds a structure value, and the account export is unchanged. Structure ids live only in
  `backend/knowledge_base/structures.yaml`. Every `load_estimates` row written before is stale
  by the rule above and recomputes to the same exposure values;
- the ORM model is `LoadEstimateRow` (the class name avoids the API schema's); `athlete_id` is
  the owner filter on every query, `session_id` is unique and both FKs are `ON DELETE CASCADE`
  (deleting the session deletes its estimate; the ORM relationship
  `TrainingSession.load_estimate` cascades the same way). Indexes: `session_id` (unique),
  `athlete_id`. `regional` is JSON on SQLite / JSONB on Postgres.
- **Policy `always` (2026-12-04, no migration):** the `regional` JSON's
  `activity_factors[].ai_adjustment` (null by default) records the stored profile applied to
  a table activity and the levels it moved. `estimator_version` and `estimator_model` are
  then set too, moved or not; `source` is `ai_estimated` only when a level moved.
- **Engine 0.8.0 / KB 0.7.0 (2026-12-04, no change to this table):** every row written
  before is stale by the rule above. Recomputing changes the region values of sessions with
  strength entries (now measured in sets, docs/LOAD_MODEL.md section 4) unless every set had
  ten reps; all other rows recompute to identical exposures. A row with AI parts is also stale
  through the estimator version (`rules-0.3.0+prompt-1.2.0+schema-1.1.0`). Nothing is
  reinterpreted at read: a stale row is used as stored until `POST /load/recompute`. The
  muscle view, session types, strength dose and site counts are computed at read and stored
  nowhere. Migration `0029_activity_distance.py` (revises 0028) adds only
  `activities.reported_distance_m` (nullable Float; downgrade drops it); on an existing SQLite database:
  `ALTER TABLE activities ADD COLUMN reported_distance_m FLOAT;`.
- **AI load estimator (ADR 0003, migration 0027, engine 0.7.0, KB still 0.6.0):** engine
  0.7.0 is an output-shape change only, so every row written with 0.6.0 is stale by the rule
  above and recomputes to identical numbers while the policy is off. `source` is
  `ai_estimated` for a row with any AI-estimated activity. Two nullable columns.
  `estimator_version` is the string `rules-<rulebook>+prompt-<prompt>+schema-<schema>` of the
  estimator the row's AI parts were computed with, and `estimator_model` the model id behind
  them (several ids joined by commas, cut to 64 characters, if a session's profiles came from
  different models). Both are NULL for a row without AI parts, which is every row while
  `AI_ESTIMATE_POLICY` is `off` and every row written before the migration. A row with AI parts
  is also stale when its `estimator_version` differs from the current one, or when the policy
  has been switched off (docs/LOAD_MODEL.md section 14.9). The `regional` JSON gains fields
  that default when absent, so older rows load unchanged: `ai_estimates[]`,
  `exposures[].contributions[].provenance` (`table` by default, `ai` for a contribution from
  an AI profile, whose `canonical_id` is `ai:<profile id>`) and `unmapped[].ai_state` /
  `ai_reason_code`. See "AI activity profiles" below;
- migrations `0003_load_estimates.py` (reversible: the downgrade drops the table, which is
  derived data and is recomputed on the next read) and `0004_load_estimate_source.py` (adds
  NOT NULL `source`, backfilling existing rows with `reported` through a server default that is
  dropped once applied; the downgrade drops the column); `0027_ai_activity_profiles.py` adds
  the two estimator columns ("AI activity profiles" below).

The weekly aggregates (`GET /load/weekly`) are computed on read from these rows and the week's
history; there is no daily/weekly cache table yet (Phase 2 decision in docs/PROGRESS.md).

### Pre-launch: waitlist
| Table | Key fields |
|---|---|
| `waitlist_signups` | email (unique, trimmed and lowercased; effective maximum 254 characters, email-validator's limit, although the column is String(320)), age_confirmed (strict JSON boolean; always true for a stored row), source? (which entry point showed the form, from the fixed list `WAITLIST_SOURCES` in `backend/app/schemas/waitlist.py`: `landing`, `instagram`; never free text; column String(64), null when not given) |

`waitlist_signups` holds the public landing page's early-access requests (`POST /api/v1/waitlist`,
docs/API.md "Waitlist"): one row per normalised email, written before any account exists. It is
PII held only until the beta invites are sent or the person asks for deletion, after which the
rows are deleted. It has no `athlete_id` and no foreign keys, is never joined to `users`,
`athletes` or any athlete data (an invited person signs up through `POST /auth/signup` like
anyone else), and is excluded from any athlete export. The one exception (Phase 6, decision
2026-10-11, the protective option): account deletion also deletes a row whose email equals the
account's email, compared case-insensitively ("Account export and deletion" below). `age_confirmed` records the "I'm 13 or
older" self-declaration, not a verified age. The ORM model is `WaitlistSignup`; the unique index
`ix_waitlist_signups_email` is what makes a repeated signup a no-op (the service treats a lost
race on it as a duplicate), and the email is never logged. Migration `0005_waitlist_signups.py`
creates the table; its downgrade drops it, and every signup with it.

### Operational: rate limiting (launch readiness)
| Table | Key fields |
|---|---|
| `rate_limit_events` | id (uuid), bucket (String(64), hex HMAC-SHA256), scope (String(32), the limiter: `login`, `signup_email`, `signup_ip`, `waitlist`, `guardian_redeem`, `export`, `file_import`, `batch_import`, `parse`, `narrative_total`, `narrative_regenerate`, `narrative_auto`), created_at (timestamptz); indexes (bucket, created_at) and (created_at) |

One row per counted request of a rate limiter (`app.core.rate_limit`, docs/API.md "Rate
limits"); every API process reads and writes the same rows, so limits hold across instances and
restarts. **No raw identifiers:** `bucket` is `HMAC-SHA256(pepper, scope + key)` where the key is
an email, IP address, user id or athlete id (for daily quotas also the UTC day) and the pepper is
`RATE_LIMIT_PEPPER` or, unset, a key derived from `JWT_SECRET`; the pepper is never stored, so a
bucket cannot be linked to a person from the database alone. It is an operational counter, not
athlete data: no `athlete_id`, no foreign keys, no `updated_at` (append-only), no `source` or
`confidence` (nothing is estimated), never exported (`NOT_EXPORTED`) and not deleted with an
account (it holds nothing that names the account). **Retention:** rows older than the longest
configured window (at least 24 hours, the parse day window and the UTC-day quotas) can no longer
count and are deleted by `prune_rate_limit_events` (daily job step 2); the job runs once a day,
so a row lives up to about 48 hours. Changing the pepper starts every
limit from zero. Migration `0012_rate_limit_events.py` creates the table; its downgrade drops it.

### Operational: job runs (launch readiness)
| Table | Key fields |
|---|---|
| `job_runs` | id (uuid), name (String(64), `daily`), started_at (timestamptz), finished_at? (timestamptz), status (String(16): `running` \| `success` \| `failed`), counts? (JSON/JSONB: step name -> rows or files affected, `-1` for a failed step); index (name, started_at) |

One row per real (not `--dry-run`) run of the daily job (`app.jobs.daily`), written `running`
at the start and finished at the end; the scheduler (`app.jobs.scheduler`) reads the latest
`success` row as its "last run" marker. Operational, not athlete data: no owner, no text, no
`created_at`/`updated_at` beyond `started_at`/`finished_at`, no `source` or `confidence`, never
exported (`NOT_EXPORTED`), not deleted with an account (it names no one). **Retention:** 90
days, pruned by the daily job itself. Migration `0013_job_runs.py` creates the table; its
downgrade drops it (the scheduler then runs the job once at start).

### Operational: deletion ledger (launch readiness)
| Table | Key fields |
|---|---|
| `account_deletions` | id (uuid), user_id (uuid, the deleted user's random id; **no foreign key**, the user row is gone), deleted_at (timestamptz); indexes (user_id) and (deleted_at) |

One row per erased account, written in the same transaction as the erasure
(`app.services.account_deletion.erase_account`; decision 2026-10-11, the protective option). It
exists so that restoring a backup cannot bring back an account deleted after the dump was
taken: after a restore, `python -m app.jobs.reapply_deletions` (`make reapply-deletions`) erases
again, with the same `erase_account` and without the password check, every listed user the
restored database still holds (docs/DEPLOYMENT.md "Restore"). It holds the user's random id and
the time only: no email, name, athlete id or any other data, no `created_at`/`updated_at`
beyond `deleted_at`, no `source` or `confidence`, never exported (`NOT_EXPORTED`). A
re-application writes no new row. **Retention:** 35 days, longer than the 14-day backup window,
pruned by the daily job (step 7). Migration `0014_account_deletions.py` creates the table; its
downgrade drops it.

### Account security: emailed link tokens (launch final, migration 0017)
| Table | Key fields |
|---|---|
| `auth_tokens` | id (uuid), user_id (FK users CASCADE; the owner), purpose (String 16: `verify_email` \| `reset_password` \| `change_email`), token_hash (String 64, **unique**: SHA-256 hex of the random token; the token itself is only in the emailed link and is never stored or logged), new_email? (String 320; `change_email` only: the requested address), expires_at (timestamptz; issue + 24 h for verify and change, + 30 min for reset), used_at? (timestamptz; single use), created_at, updated_at; indexes (user_id, purpose) and (expires_at) |

Single-use emailed link tokens (`app.services.account_email`; docs/API.md "Email links"). Owned
by the user rather than the athlete (they are about the account, not athlete data), so no
`athlete_id`, `source` or `confidence`, and no `DataCategory`: no grant can ever include them.
Verifying consumes every outstanding verification token; a password reset consumes every
outstanding reset and email-change token; a password change consumes outstanding email-change
tokens; a new email-change request replaces the previous one. Exported without `token_hash`
(`DROPPED_COLUMNS`), deleted with the account (`ON DELETE CASCADE`). **Retention:** deleted by
the daily job one day after `expires_at` (`auth_tokens_pruned`), used or not, so a row lives at
most about two days. Migration `0017_email_verification_legal.py` creates the table and the
`users` columns; its downgrade drops them.

## Phase 3
| Table | Key fields |
|---|---|
| `vocabulary_entries` | athlete_id, phrase_normalized (String 120, the phrase after `normalize_alias`), canonical_id (String 80, a KB activity id, validated on write), confirmed_at; **unique (athlete_id, phrase_normalized)**; index athlete_id |
| `wellness_checkins` | athlete_id, date, sleep_quality, fatigue, stress, soreness (SmallInteger, 1–7, validated by the DTO), sleep_hours? (Float, 0–16 in steps of 0.5; migration 0028), note? (String 500, private); **unique (athlete_id, date)**; index athlete_id |
| `soreness_entries` | athlete_id, date, region_id? (String 80, a KB body region, validated on write; nullable since migration 0028), severity (SmallInteger 0–10), kind (String 16: `soreness|pain`), note? (String 500, private); migration 0028, all nullable: area? (String 40, a body area), side? (String 8: `left|right|both|centre`), participation? (String 24: `none|full_with_symptoms|reduced|could_not_train`), flags? (JSON list); index (athlete_id, region_id, date); several rows per area and day allowed. See "Health log" below. |
| `weekly_reports` | athlete_id, week_start (Date), inputs_hash (String 64), content (JSON: the narrative), model (String 100), prompt_version (String 32), status (String 16: `ok|fallback`); **unique (athlete_id, week_start)**; index athlete_id |

All four carry `id`, `created_at`, `updated_at` and an `athlete_id` foreign key `ON DELETE
CASCADE` (deleting the athlete deletes every row; test-guarded on Postgres). ORM models
`VocabularyEntry`, `WellnessCheckin`, `SorenessEntry`, `WeeklyReport` in
`backend/app/db/models.py`; migration `0006_phase3_tables.py` creates them and its downgrade drops
them (and every row in them: check-ins, soreness/pain entries and confirmed phrases are the
athlete's own record, so take a copy before downgrading; `weekly_reports` is derived data,
regenerated on the next view). API shapes and rules: docs/API.md "Vocabulary", "Wellness",
"Soreness and pain", "Weekly report (Phase 3)".

Notes:
- `vocabulary_entries.phrase_normalized` is the only form of the phrase kept; the athlete's
  original wording is not stored and never logged. The unique constraint makes
  `POST /vocabulary` an upsert (`confirmed_at` is refreshed on every confirmation).
- `wellness_checkins.soreness` is the overall 1–7 rating; per-region soreness and pain live in
  `soreness_entries`. The guidance rules (`app.services.soreness.evaluate_guidance`; "Health
  log" below) read the athlete's own entries per body area and side; `kind = pain` rows feed the
  count and rating rules, ticks and the training answer count for both kinds. The guidance is
  computed on read, never stored.
- No `source` / `confidence` columns: every value in these tables is the athlete's own report,
  nothing is estimated (the Phase 1 `sessions`/`activities` columns and the Phase 2 estimate carry
  them). Wellness `vs_usual` descriptors and pain guidance are derived on read from the athlete's
  own rows and are not estimates of anything physiological.

### Deletion and retention (Phase 3 tables)
`DELETE /wellness/{date}`, `DELETE /soreness/{id}` and `DELETE /vocabulary/{id}` hard-delete
the one row. Wellness and soreness rows are the athlete's private record: there is **no
retention window and no scrub job** for them (product-owner decision 2026-10-10); they are
deleted per entry on request and with the account, and exported (Phase 6, "Account export and
deletion" below).
`weekly_reports` rows are overwritten when the week's inputs change and go with the account.
`DELETE /wellness/{date}` also deletes the athlete's `weekly_reports` rows whose week
(`week_start..week_start+6`) contains that date or whose 28-day `vs_usual` baseline
(`week_start-28..week_start-1`) includes it (`date - 6 <= week_start <= date + 28`), so a
narrative written from a deleted check-in does not outlive it (rewritten from the remaining data on the next view; docs/API.md
"Wellness").

### Data categories
Every table that stores athlete data maps to one data category in
`backend/app/core/sharing.py` (`DataCategory`: `training`, `load`, `wellness`, `soreness`,
`journal`, `matches`, `cycle`, and from Phase 7b `clinical`, `restriction_summary`,
`nutrition`, `mental_health`;
`CATEGORY_OF_TABLE`), and a test asserts that every table with an
`athlete_id` or `session_id` column has an entry, so a new table cannot fall outside the sharing
model unnoticed. `DEFAULT_SHARED_CATEGORIES` is empty: **nothing is shared by default**.
`SENSITIVE_CATEGORIES` (`wellness`, `soreness`, `journal`, `cycle`, and from Phase 7b
`clinical`, `nutrition`, `mental_health`) are never in any
default-visible set and never implied by another category's grant; Phase 5's `grants` must name
each of them explicitly (`is_shared(category, grants)` is the one question every future read
path asks; from Phase 5 the gate `app.core.permissions.authorize` enforces it). Current mapping: `sessions`, `activities`, `corrections`, `parse_runs`,
`vocabulary_entries`, `equipment`, `equipment_events`, `planned_sessions`, `rest_days` (2026-12-02) -> `training`; `load_estimates` -> `load`;
`wellness_checkins`, `weekly_reports` -> `wellness`; `soreness_entries` -> `soreness`;
`matches`, `tournaments` -> `matches` (Phase 4 decision 6; session weather context lives on
`sessions`, so it is `training`). A derived artefact takes the
most restrictive category among its inputs: the weekly narrative is built from load and wellness
facts, so `weekly_reports` is `wellness` (Phase 5 may later split out a load-only narrative).

Phase 5 sharing metadata (`grants`, `guardian_invites`, `guardian_links`, `access_log`)
references an athlete through `owner_athlete_id` / `minor_athlete_id` but is not athlete data a
grant can expose: it is listed in `ACCOUNT_METADATA_TABLES` (never in `CATEGORY_OF_TABLE`), so no
`DataCategory`, and therefore no grant, includes it. The registry tests treat any table with a
column ending in `athlete_id` (or a foreign key to athletes, sessions or activities) as
athlete-referencing and require it in exactly one of the two registries. Phase 5 T3:
`group_plans` (a coach's own group proposal: title, date, plan; no athlete reference) is in a
third registry, `GRANTEE_AUTHORED_TABLES`: rows a grantee authors about their own work, shown
only to their author, never in `CATEGORY_OF_TABLE`, so no grant includes them. Each recipient's
copy is a `planned_sessions` row, which is that athlete's `training` data. Phase 6: imported
wearable data and the Ask Zamor audit (`wearable_workouts`, `recovery_metrics`,
`import_batches`, `coach_qa_audit`) have an `athlete_id` but no category at all: they are in a
fourth registry, `OWNER_ONLY_TABLES`, shown only to the owner through their own endpoints, with
no shared read path, so no grant can include them. The health log's `illness_notes`,
`health_problems` and `measurements` (migration 0028) are in the same registry. Grants may name only
`GRANTABLE_CATEGORIES` (`training`, `load`, `wellness`, `soreness`, `matches`, and from Phase 7b
`clinical`, `restriction_summary` and `nutrition`), each limited to the roles in
`ROLES_FOR_CATEGORY`; `journal`, `cycle` and (Phase 7b) `mental_health` are not grantable. Phase 7b adds two more registries (`ROW_CATEGORY_TABLES`
for `records`, whose category is chosen per row, and `ORGANIZATION_TABLES`); see "Phase 7b:
organizations, teams and the shared record" below.

## Phase 4
| Table | Key fields |
|---|---|
| `sessions` (new columns) | temperature_band? (String 16: `cool|mild|warm|hot`), humidity_band? (String 16: `low|moderate|high`), indoor? (Boolean) |
| `tournaments` | athlete_id, name (String 120), start_date, end_date (Date; `end_date >= start_date`, at most 31 days, validated by the DTO), surface? (String 32, `Surface`), location? (String 120); index athlete_id |
| `matches` | athlete_id, session_id (FK sessions CASCADE), tournament_id? (FK tournaments SET NULL), position (Integer; order within the session; **unique (session_id, position)**), opponent_level? (String 40), score? (String 60, stored normalised; null when no score was reported, since 0008), result (String 16: `won|lost|retired|walkover|unfinished`), retired_by? (String 16: `self|opponent`; since 0008; only with result `retired` or a score ending in `ret`, validated by the DTO), surface? (String 32; null = the session's), self_rating? (SmallInteger 1-10); indexes athlete_id, session_id, tournament_id |
| `equipment` | athlete_id, kind (String 16: `racket|strings|shoes`), name (String 80), details? (JSON/JSONB: `EquipmentDetails`: model, string_type, tension + tension_unit `kg|lb`, size), active (Boolean); index athlete_id |
| `equipment_events` | athlete_id, equipment_id (FK equipment CASCADE), kind (String 16: `restrung|replaced|started_using|retired`), date, note? (String 300, private); indexes athlete_id, (equipment_id, date) |

Every new table carries `id`, `created_at`, `updated_at` and an `athlete_id` foreign key `ON
DELETE CASCADE`. ORM models `Tournament`, `Match`, `Equipment`, `EquipmentEvent` (and the three
`TrainingSession` columns) in `backend/app/db/models.py`; DTOs in `backend/app/schemas/tennis.py`;
API in docs/API.md "Session extras and weather context", "Matches", "Tournaments and brief",
"Equipment". Migration `0007_phase4_tables.py` adds the three nullable session columns (no
backfill) and creates the four tables; its downgrade drops them, and with them every match,
tournament, equipment item and event and each session's weather context (the athlete's own
record: take a copy first).

Migration `0008_match_score_optional_retired_by.py` (Phase 5 T0, docs/PROGRESS.md "Decisions"
2026-10-11 items 1 and 2) makes `matches.score` nullable and adds `matches.retired_by` (String
16, nullable); no backfill. Its downgrade **deletes every match whose score is null** (0007
cannot hold one and a score is never invented), drops `retired_by` (who retired is lost) and
restores `score NOT NULL`; matches with a score are kept unchanged. Take a copy first.

Notes:
- No `source` / `confidence` columns: matches, tournaments, equipment and weather are the
  athlete's own report (a parser proposal in `ParseResponse.extras` is confirmed by the athlete
  before it is saved). The only derived numbers, the tournament brief's totals and the equipment
  usage minutes, are computed on read and never stored; the brief's load totals come from the
  stored `load_estimates` and carry their confidence and source.
- Weather context is never a load modifier (Phase 4 decision 3); `load_estimates` do not depend on
  it.
- A match's `score` is null when the athlete reported a result without one (never invented);
  `w/o` still pairs with `walkover`, and a walkover may have a null score. `retired_by` comes
  only from the athlete's explicit words.
- A match's `score` is normalised on write (`app.schemas.tennis.normalize_score`); its
  `opponent_level`, a tournament's `name`/`location`, an item's `name`/`details` and an event's
  `note` are the athlete's words: never logged.
- Equipment is not linked to sessions: `usage_minutes_since_last_event` counts every tennis
  session dated after the item's latest reset event (docs/API.md "Equipment").

### Deletion (Phase 4 tables)
- `DELETE /sessions/{id}` also deletes the session's matches (`ON DELETE CASCADE`, and the ORM
  relationship `TrainingSession.matches` cascades the same way).
- `DELETE /matches/{id}`, `DELETE /tournaments/{id}`, `DELETE /equipment/{id}` and
  `DELETE /equipment/events/{id}` hard-delete one row. Deleting a tournament unlinks its matches
  (`tournament_id` -> null, `ON DELETE SET NULL`); deleting an item deletes its events.
- Every Phase 4 row is deleted with the athlete (`ON DELETE CASCADE`; test-guarded on Postgres)
  and is covered by account export and deletion (Phase 6, below). No retention window.

## Phase 5
Binding defaults: docs/PROGRESS.md "Decisions" 2026-10-11 (Phase 5 defaults). API: docs/API.md
"Sharing (Phase 5)", "Guardian links", "Shared reads", "Access log".

| Table | Key fields |
|---|---|
| `grants` | owner_athlete_id (FK athletes CASCADE), grantee_user_id? (FK users CASCADE; nullable from 0018: NULL while an invitation waits for an account with that verified email), grantee_email_hash? (String 64, indexed, 0018: keyed HMAC-SHA256 of the email the owner typed, never the email; NULL on grants made before 0018), grantee_email_hint? (String 320, 0018: the typed email masked, `b***@example.com`, for the owner's own list), accepted_at? / declined_at? (0018; backfilled `accepted_at = created_at` for every earlier grant), role (String 16, String 32 from 0022: `coach|s_and_c|physio|guardian|family`, and from Phase 7b `clinician|nutritionist|sport_psychologist|athletic_trainer` (adult owners only); `family` only when the owner is 18 or older, any adult grantee, no guardian link; `clinician` needed no migration, 0022 widened the column for `sport_psychologist`), categories (JSON/JSONB list of `DataCategory` values; only `GRANTABLE_CATEGORIES`), purpose (String 120, 1-120 chars), starts_at, ends_at (`<= starts_at + 365 days`, validated by the service), status (String 24, stored `pending_acceptance|declined|active|pending_guardian|revoked`, the first two from launch final L3; a row with any other stored status or an unknown role is inactive everywhere and listed to the owner as `revoked`, Phase 5 T5; `expired` is derived when `now > ends_at`, and for a `guardian`-role grant made while the owner was a minor from the owner's 18th birthday, with `ended_reason` `turned_18` in the API), digest (Boolean, default false; puts the owner in the grantee's coach digest, for adult and minor owners alike), created_by_user_id (FK users CASCADE; always the owner's user), guardian_approved_by_user_id? (FK users SET NULL; never the grantee: a guardian cannot approve a grant to themselves, and approval must match the grant's categories, digest and ends_at as the guardian saw them), guardian_approved_at?, revoked_by_user_id? (FK users SET NULL), revoked_at?, reviewed_at? (last owner review; drives `needs_review` after the 18th birthday); indexes owner_athlete_id, (grantee_user_id, status) |
| `guardian_invites` | minor_athlete_id (FK athletes CASCADE), code_hash (String 64, **unique**: HMAC-SHA256 of the normalised code keyed with the server secret; the code itself is never stored or logged), expires_at (created + 7 days; set to now when a newer invite closes it), redeemed_by_user_id? (FK users SET NULL), redeemed_at?; index minor_athlete_id |
| `guardian_links` | guardian_user_id (FK users CASCADE), minor_athlete_id (FK athletes CASCADE), status (String 24, stored `pending_acceptance|cooling_off|cancelled|ended`; `active` is derived when `now >= active_from`, and `ended` with reason `turned_18` is derived from the minor's date of birth and timezone), accepted_at?, active_from? (accepted_at + 48 h), ended_at?, ended_reason? (String 32: `cancelled_by_minor|cancelled_by_guardian|turned_18`); indexes guardian_user_id, minor_athlete_id |
| `access_log` | owner_athlete_id (FK athletes CASCADE), viewer_user_id? (FK users SET NULL), grant_id? (FK grants SET NULL), category (String 16; String 32 from migration 0023), endpoint (String 120, the route template), created_at (= the read time); index (owner_athlete_id, created_at) |

All four carry `id`, `created_at`, `updated_at`. ORM models `Grant`, `GuardianInvite`,
`GuardianLink`, `AccessLogEntry` in `backend/app/db/models.py`; DTOs in
`backend/app/schemas/sharing.py`; the gate and the pure status helpers in
`backend/app/core/permissions.py`. Migration `0009_phase5_sharing.py` creates them; its downgrade
drops them, and with them every grant, link, open invite and the whole access history (take a
copy first). The digital-age-of-consent values (GDPR Art. 8; default 16; counsel-pending,
UNVERIFIED) are a static module, `backend/app/core/consent.py`, not a table.

Notes:
- Effective statuses are computed at request time from the stored row, the clock and the
  owner's date of birth and timezone (`effective_grant_status`, `effective_link_status`,
  `needs_review`); nothing is rewritten on read. A minor's coach / S&C / physio grant is
  effective only while its approver holds an ACTIVE link; a minor's `guardian` grant only while
  its grantee does.
- `access_log` is append-only: written only by `authorize`, in the same transaction as the read;
  no API route updates or deletes it and the ORM raises on update or delete, for unit-of-work
  changes (mapper events) and for ORM bulk `update()` / `delete()` statements (a
  `do_orm_execute` guard, Phase 6). Its rows go with the owner athlete (CASCADE); if the
  viewer's account or the grant row is removed, the reference becomes null and the owner keeps
  the record. The only permitted update is account deletion's
  `app.db.models.anonymise_access_log_viewer` (sets `viewer_user_id` to null, nothing else).
- No `source` / `confidence` columns: these rows are account metadata, not estimates.
- Grants are never deleted through the API (revoked instead). All Phase 5 rows must be covered by
  account export and deletion (Phase 6, below).

### Grant acceptance (launch final L3, migration 0018)
- Every new grant is stored `pending_acceptance`. The grantee's accept makes it `active`, or
  `pending_guardian` when the owner is under 18 at that moment and the role is coach / S&C /
  physio (the guardian approval that follows is unchanged); decline makes it `declined`
  (terminal, like `revoked`; the owner may invite the same email again). Neither
  `pending_acceptance` nor `declined` ever allows a read: `authorize` only uses stored `active`.
- Creation is enumeration-neutral: the row is identical for an unknown email and an existing
  account except `grantee_user_id`, which is set only for an active, verified, adult account
  (and for a `guardian`-role grant, whose grantee is the minor's linked guardian). Any other
  invitation waits with `grantee_user_id` NULL and is attached (still `pending_acceptance`)
  when an account with that verified email exists: on email verification, password-reset
  confirmation (which verifies), email-change confirmation, and whenever that person lists or
  answers invitations (covers an account that turns 18 later). An owner's own grant is never
  attached to the owner. Attaching changes `grantee_user_id` only (a Core UPDATE that keeps
  `updated_at`), so the owner's list and export cannot show when it happened (L6).
- Acceptance is "as seen": the grantee's accept repeats the role, categories, digest and end
  date they were shown, and a grant changed since stays pending (409), like guardian approval.
  The owner's athlete row is locked while another accepted live grant from that owner is
  looked for.
- `grantee_email_hash` key: HMAC-SHA256 keyed with a key derived from `RATE_LIMIT_PEPPER` (else
  `JWT_SECRET`) under its own label (`athleteos/grant-invite-email/v1`), over the trimmed,
  lowercased email. Rotating that secret orphans invitations still waiting for an account
  (they then expire unanswered); attached grants are unaffected. The raw email is never stored
  or logged; the masked hint keeps the first character of the local part and the domain.
- One live grant per typed email: checked by `grantee_email_hash` (so the answer is the same
  for known and unknown emails); a `guardian`-role grant also checks the guardian's user id.
  Because of that, an owner can invite one person through two different addresses; the second
  acceptance is refused (`409 grant_exists`) while the first is live.
- 18th birthday: a `pending_acceptance` coach / S&C / physio / family grant made while the owner
  was a minor stays live and is flagged `needs_review` like any other live grant (accepting
  it after the birthday makes it `active` without guardian approval); a `guardian`-role one
  ends (`expired`, `turned_18`) like an accepted one. A pending grant past `ends_at` reads
  `expired` and can no longer be accepted. Cancelling a guardian link revokes that guardian's
  `guardian`-role grants in any non-terminal state, including `pending_acceptance`.
- Migration 0018 downgrade: deletes unattached invitations (never readable, no access-log
  rows), turns attached `pending_acceptance` / `declined` grants into `revoked`, drops the four
  columns and makes `grantee_user_id` NOT NULL again.

### Phase 5 planning (T3)
API: docs/API.md "Planning (Phase 5)", "Coach digest". Migration `0010_phase5_planning.py`
(reversible; its downgrade drops both tables with every plan and proposal and the link from
accepted proposals to their sessions; the sessions themselves stay).

| Table | Key fields |
|---|---|
| `group_plans` | coach_user_id (FK users CASCADE), title (String 120; the API accepts only the fixed proposal titles, `ProposalTitle`; older rows may hold other text, which is never shown to athletes or guardians), planned_date (Date), plan (JSON/JSONB `ParsedSession`, free-text fields cleared, activity names replaced as in `planned_sessions`), withdrawn_at?; index coach_user_id |
| `planned_sessions` | athlete_id (FK athletes CASCADE; the owner), created_by_user_id? (FK users SET NULL: the athlete for own plans, the coach for proposals), group_id? (FK group_plans SET NULL), planned_date (Date), title (String 120; own plans: API max 60, language-checked; proposals: one of the fixed `ProposalTitle` values, and any other stored proposal title is shown to the athlete and guardians as "Planned session"), plan (JSON/JSONB `ParsedSession`: `session_date` = planned_date; `notes`, `clarification` and activity `assumptions` cleared; each activity's `name_raw` is the knowledge-base name when `canonical_id` is known, else `"Activity"`), status (String 16: `proposed|accepted|declined|withdrawn`), accepted_session_id? (FK sessions SET NULL), decided_at?; indexes (athlete_id, planned_date), created_by_user_id, group_id |

Both carry `id`, `created_at`, `updated_at`. ORM models `GroupPlan`, `PlannedSession`; DTOs in
`backend/app/schemas/planning.py`; service `backend/app/services/planning.py`.

Notes:
- `planned_sessions` uses the data-table convention `athlete_id` for the owner (not
  `owner_athlete_id`, which marks sharing metadata), so the registry tests treat it as athlete
  data (`training`).
- No separate `source` / `confidence` columns: the plan JSON carries the `ParsedSession`'s
  `overall_confidence` and each activity's `confidence` and `source`; the planned-vs-actual
  output carries the engine's confidences and sources.
- An accepted proposal is a normal `sessions` row owned by the athlete (source `reported`) with
  its own `load_estimates` row; deleting that session nulls `accepted_session_id` (status stays
  `accepted`, the comparison becomes a 404). If the coach's account goes, their group goes and
  the athletes' planned sessions stay with `created_by_user_id` and `group_id` null (open ones
  are then hidden from the athlete, as for any proposer without an effective grant).
- Covered by account export and deletion (Phase 6, below: the athlete's `planned_sessions`;
  the coach's `group_plans`).
- Transparency for minors: an active guardian of a minor reads every proposal row sent to that
  minor (`GET /guardian/minors/{minor_id}/proposals`) without a grant. Those reads are not written to
  `access_log`, which records reads of an athlete's data; a proposal row read this way exposes
  only what the proposer sent (title, date, plan structure) and its status, never the minor's
  session or adjustments. Rows stored before the safeguarding follow-up keep the activity names
  they were stored with (no data migration).

## Phase 6: wearable imports, recovery metrics, Ask Zamor
Binding defaults: docs/PROGRESS.md Phase 6 defaults 1-5. API: docs/API.md "Imports",
"Reconciliation", "Recovery", "Insights", "Ask Zamor". Engine rules: docs/LOAD_MODEL.md section
11. Migration `0011_phase6_integrations.py` (reversible; the downgrade drops the four tables and
the two athlete columns). Every table has `id`, `created_at`, `updated_at` and an owner
`athlete_id` (`ON DELETE CASCADE`), and is in `OWNER_ONLY_TABLES` (no data category, no grant).

| Table | Key fields |
|---|---|
| `import_batches` | athlete_id, source_app (`apple_health` \| `health_connect`), kind (`file` \| `batch`), counts (JSON `ImportCounts`: workouts_new, workouts_existing, recovery_days, recovery_existing, skipped). **No file name and no file content.** |
| `import_jobs` (launch final L4, migration `0019_import_jobs.py`) | athlete_id, source_app (`apple_health`), status (`processing` \| `done` \| `failed`), counts? (JSON `ImportCounts`, `done` only), error_code? (`invalid_import` \| `import_too_large` \| `import_failed`, `failed` only), batch_id? (FK import_batches, SET NULL), finished_at?. One row per accepted `POST /imports/apple-health` upload, written after the upload is on disk and its type checked; `done` is written in the same transaction as the stored rows. Every final write applies only while the job is still `processing` (final review): a worker that outlives the one-hour sweep finds its job `failed`, discards its rows (the job row is locked and checked before they commit) and never overwrites the failure. **No file name and no file content.** Index (status, created_at) for the daily job's stuck-job scan. |
| `wearable_workouts` | athlete_id, source_app, source_key (String(64): the source's UUID when the export has one, else the SHA-256 hex of `type|start|end|duration`; companion apps send their record id; for `apple_health` a UUID-shaped key is lowercased so it dedupes with a file import), workout_type (the engine-normalized type, `normalize_workout_type`, when it is in the engine's `WORKOUT_TYPE_FAMILY`, else `other`: never free text), family (engine family), start_at / end_at (UTC, aware), local_date (date of `start_at` in the athlete's timezone), duration_min (`end_at - start_at`, the engine's workout duration; Apple's own `duration` attribute, which excludes pauses, is used only in the content hash), avg_hr?, max_hr?, distance_m? (no energy / calories: never read or stored, data minimisation), source (`wearable`), confidence (0.9, the engine's `WEARABLE_SESSION_CONFIDENCE`), status (`unreviewed` \| `linked` \| `added` \| `ignored`), linked_session_id? (FK sessions, SET NULL, **unique**), created_session_id? (FK sessions, SET NULL, **unique**), duration_replaced, previous_duration_min?, previous_session_source?, import_batch_id? (FK import_batches, SET NULL). Unique (athlete_id, source_app, source_key); index (athlete_id, local_date). |
| `recovery_metrics` | athlete_id, metric (`resting_hr` bpm \| `hrv_sdnn` ms \| `hrv_rmssd` ms (integrations: WHOOP, Garmin, Health Connect batch) \| `sleep_min` minutes), date (sleep: the wake-up date), value, source_app, source (`wearable`), confidence, import_batch_id? (SET NULL). Unique (athlete_id, metric, date, source_app). |
| `coach_qa_audit` | athlete_id, status (`answered` \| `not_in_data` \| `redirected` \| `fallback` \| `unavailable` \| `pending`: a reservation written under a lock on the athlete row before the model call and then filled in; a failure after the reservation marks it `unavailable`), redirect_kind? (only `health` or `injury_prediction`; a `crisis` or `wellbeing` redirect, or any other kind, is stored as `redirected` with redirect_kind NULL so the audit never records that an athlete triggered a crisis or wellbeing redirect; protective decision, Phase 6 review), prompt_version, model?, n_facts, n_citations, latency_ms, attempts. **Never the question, the answer, the facts or a model error.** Index (athlete_id, created_at). |
| `athletes` (new columns) | ai_coach_opt_in (bool, NOT NULL, server default false: existing athletes start opted out), ai_coach_opt_in_at? (when it was last turned on). |

- **Imported workouts never count toward load on their own.** Only an athlete's confirmation
  changes a session: a link with the wearable duration sets the session's `duration_min` to
  the workout's, its `source` to `wearable` (so its estimate's source becomes `wearable`) and
  writes one session-level `corrections` row; the previous duration and source are kept on the
  workout row and restored on unlink when the session still has the workout's duration (a
  duration the athlete edited since is kept). "Add as session" creates a normal session
  (`source` and activity `source` `wearable`, confidence 0.9, `original_text` empty, one
  activity named by its knowledge-base entry or a fixed label such as "Imported strength
  workout", assumption "Duration from an imported workout").
- One-to-one: a workout links to one session; a session is linked to (or created from) at most
  one workout (the two unique columns; the service also refuses a session already used by the
  other column).
- Idempotent imports: an existing (source_app, source_key) or (metric, date, source_app) is
  never changed by a re-import (counted as existing); a repeated key inside one import keeps
  the first item and counts the rest as skipped. One import is one transaction (all or
  nothing). Reconciliation actions lock the workout row (`FOR UPDATE`) and re-check its status
  before writing.
- Recovery values: Apple Health resting HR and HRV are reduced to the median of the day's
  records (local date of the record start), sleep is summed per wake-up date from merged
  asleep intervals grouped into episodes (records less than 2 h apart), with `InBed` time used
  only for a night without any asleep stage. Confidence (expert defaults): resting HR 0.9, HRV
  0.8, sleep 0.8, sleep from `InBed` only 0.6. When two source apps have a value for one date,
  reads use `apple_health` first, then `health_connect`.
- Data minimisation: only workouts, resting HR, HRV (SDNN) and sleep are read; items older than
  `IMPORT_MAX_AGE_DAYS` (180) or more than a day in the future are skipped; source and device
  names, metadata, routes and every other record type are never stored. The uploaded file is
  written to a temporary file (mode 0600) only while it is parsed and deleted in `finally`
  (launch final L4: the parse runs in a background task after the `202`; the task owns and
  deletes the file, and the daily job removes any file a dead worker left).
- Retention: wearable data is kept until the athlete deletes it (`DELETE
  /imports/workouts/{id}` for a workout not linked to or added as an existing session; `DELETE
  /recovery?source_app=` for imported recovery values) or deletes the account. No retention
  window. `coach_qa_audit` rows go with the account; the daily job only turns a reservation
  stuck `pending` for over an hour into `unavailable` ("Retention windows" above).

## Integrations: provider connections (migration 0016)
Binding defaults: docs/PROGRESS.md "WHOOP and Garmin integrations — plan" defaults 1-7. Contract:
docs/INTEGRATIONS.md; API: docs/API.md "Connections". Migration `0016_provider_connections.py`
(reversible: the downgrade drops both tables and `wearable_workouts.source_deleted_at`). Both
tables have `id`, `created_at`, `updated_at` and an owner `athlete_id` (`ON DELETE CASCADE`) and
are in `OWNER_ONLY_TABLES` (no data category, no grant).

| Table | Key fields |
|---|---|
| `provider_connections` | athlete_id, provider (`whoop` \| `garmin`), external_user_id (String(64): the provider's opaque user id, e.g. WHOOP `user_id`; used to route webhooks), access_token_enc?, refresh_token_enc? (Text: **Fernet ciphertext only**, `PROVIDER_TOKEN_KEY`; never logged, returned or exported), token_expires_at?, scopes (as granted), status (`active` \| `error` \| `revoked`), connected_at, last_sync_at? (the last fetch that completed its whole window; not advanced when a request's time budget cut a WHOOP fetch short), last_error_code? (a fixed code, never a message), auth_failures (consecutive authorization failures; `error` at 3). Unique (athlete_id, provider); unique (provider, external_user_id) **where status = 'active'** (partial index `uq_provider_connections_provider_external_user_id_active`). |
| `oauth_states` | state_hash (unique; SHA-256 hex of the random state, never the state itself), athlete_id, provider, code_verifier_enc? (encrypted PKCE verifier, Garmin; null for WHOOP), redirect_after (validated app path), expires_at (created + 10 min; indexed), used_at? (single use, set atomically). Pruned by the daily job once expired. |
| `wearable_workouts` (new column) | source_deleted_at? (when the provider deleted a workout the athlete had linked or added; such rows stay, with their session). |

- Provider data is stored in the Phase 6 tables with `source_app` = the provider (`whoop`,
  `garmin`) through the same import path (`app.services.imports.store_import`): `source_key` is
  the provider's record id; `import_batches.kind` is `backfill`, `sync`, `webhook` or `daily`.
  Mapping, kept and dropped fields: docs/INTEGRATIONS.md sections 4 (WHOOP) and 12.2
  (Garmin; `source_key` = Garmin `summaryId`, recovery dated by `calendarDate`). Only resting HR, HRV
  (`hrv_rmssd`, ms, never mixed with Apple's `hrv_sdnn`) and sleep minutes reach
  `recovery_metrics`; nothing else of a provider record is stored.
- Provider syncs differ from file and batch imports in two rules (`ProviderStoreOptions`): an
  `unreviewed` workout is refreshed when the provider sends new values, and provider recovery
  values replace the stored value of that metric and date; within a complete fetch window the
  provider's values it no longer reports are deleted. Reviewed workouts never change.
- `SourceApp` gains `whoop` and `garmin`; `POST /imports/batch` accepts `apple_health` and
  `health_connect` only (`BatchSourceApp`). J4: `RecoveryMetricName` gains `hrv_rmssd`
  (`health_connect` batches only; confidence 0.8 like `hrv_sdnn`).
- Summaries read one source app per metric (the engine's `select_recovery_source`); the other
  sources' rows stay stored (docs/INTEGRATIONS.md section 13).
- Migration test: `tests/test_migrations.py::test_migration_0016_...` (seeded workouts survive
  the upgrade with `source_deleted_at` null and the downgrade; the partial unique index refuses
  two `active` rows for one provider account and allows `active` + `error`).
- Garmin (J3) needs no schema change: PKCE uses `oauth_states.code_verifier_enc`; a Garmin
  deregistration sets `status = revoked` and nulls both token columns.
- Export: both tables are exported (`provider_connections` without `access_token_enc` and
  `refresh_token_enc`; `oauth_states` without `state_hash` and `code_verifier_enc`:
  `DROPPED_COLUMNS`). Deletion: account deletion first revokes every connection at its provider
  (best effort), then the cascade removes both tables' rows.

## Account export and deletion (Phase 6)
Binding defaults: docs/PROGRESS.md Phase 6 defaults 6 and 7. API: docs/API.md "Account". The
deletion relies on the foreign keys' `ON DELETE` rules (0001-0011; 0012's `rate_limit_events`
and 0013's `job_runs` have no reference to anyone and stay until pruned; 0014's
`account_deletions` gains the deleted user's id, below), and
`access_log.viewer_user_id` is nullable `SET NULL`.

### Export (`app.services.account_export`)
- Registry: `TABLE_EXPORTS` lists every exported table with the rule that selects the rows
  about the user; `NOT_EXPORTED` lists the rest with a reason (`users` and `athletes`: exported
  as the `profile`; `waitlist_signups`, `rate_limit_events` and `job_runs`: no user or athlete
  reference; `account_deletions`: ids of accounts already erased).
  A test fails when a table
  of the metadata is in neither, and the coverage test seeds a row in every table
  (`tests/account_seed.py`; it fails for a new table until a row is seeded) and checks that
  every row about the user is in the JSON and CSV exports.
- Rows: the athlete's own rows of every table with `athlete_id` (sessions, parse_runs,
  corrections, load_estimates, ai_activity_profiles (2026-12-03), vocabulary_entries, wellness_checkins, soreness_entries,
  illness_notes, health_problems, measurements (2026-12-04, migration 0028),
  rest_days (2026-12-02), weekly_reports, tournaments, matches, equipment, equipment_events, planned_sessions, and from
  Phase 6 import_batches, wearable_workouts, recovery_metrics, coach_qa_audit, and from 0016
  provider_connections, oauth_states); the user's `auth_tokens` (launch final);
  `activities` through their sessions; `grants` where the athlete is the owner or the user the
  grantee, plus (launch final L3) invitations addressed to the user's email by hash and not yet
  attached, when that email is verified and the athlete is 18 or older (never in a minor's
  export, L6 decision c); `guardian_invites` of the athlete (as the minor); `guardian_links` where the athlete
  is the minor or the user the guardian; `access_log` rows about the athlete (rows where the
  user was the viewer are other athletes' records and are not exported); `group_plans` the user
  authored.
- Columns: all of them, except `users.password_hash`, `users.token_version`,
  `guardian_invites.code_hash`, `provider_connections.access_token_enc` /
  `refresh_token_enc`, `oauth_states.state_hash` / `code_verifier_enc` and
  `auth_tokens.token_hash` and `grants.grantee_email_hash` (`DROPPED_COLUMNS`). For a grant the
  athlete made that was never accepted, `grantee_display_name` is null (the owner learns the
  person's name only on acceptance, launch final L3); `grantee_email_hint` is exported. A grant
  made TO the user keeps only `id`, the owner's display name, the user's own display name,
  `role`, `categories`, `digest`, `starts_at`, `ends_at`, `accepted_at`, `declined_at`,
  `created_at` and a grantee-side `status` (`accepted` for `active` and `pending_guardian`,
  `pending_acceptance`, `declined`, else `ended`); the other columns are null
  (`account_export.RECEIVED_GRANT_KEYS`), so it never reveals a minor owner, a guardian or a
  purpose. The `profile` includes `email_verified_at`,
  `terms_accepted_at`, `terms_version` and `privacy_version` (launch final) and
  `secondary_sports` (Phase 7; the CSV's "Other sports" line). Every column referencing `users.id` or
  `athletes.id` becomes `<name>_display_name` (null when the account no longer exists), so the
  file holds no other person's id or email. Parse runs keep their text only until scrubbed.
- Raw data only: weekly aggregates computed on read are not exported; the stored per-session
  `load_estimates` rows (with confidence and source) are, along with `engine_version` and
  `kb_version` of the export.

### Deletion (`app.services.account_deletion`)
One transaction, in this order, after password re-entry and the typed confirmation:
1. Grants the user approved as a guardian and that are not revoked: approval cleared,
   stored `active` -> `pending_guardian` (exactly as `end_link` on link cancel).
2. Open proposals the user sent (`planned_sessions` with `created_by_user_id` = user and
   `status = proposed`) are deleted.
3. Other owners' `access_log` rows with `viewer_user_id` = user: `viewer_user_id` set to null
   (`anonymise_access_log_viewer`); time, category, endpoint and owner kept.
3a. `waitlist_signups` rows whose email equals the account's email (case-insensitive) are
   deleted (decision 2026-10-11, the protective option).
4. The `users` row is deleted. `ON DELETE CASCADE` removes the `athletes` row and, through it,
   every athlete-data row (sessions, activities, corrections, parse runs, load estimates,
   AI activity profiles,
   vocabulary, wellness, soreness, weekly reports, tournaments, matches, equipment and events,
   planned sessions, import batches, imported workouts, recovery metrics, the Ask Zamor audit,
   provider connections and OAuth states, the connections first revoked at their providers,
   best effort, before the transaction),
   grants they made, guardian invites, guardian links as the minor and
   access-log rows about them; and, through `users`, grants made to them (`grantee_user_id`,
   including invitations attached to them but not answered; invitations other owners addressed
   to the deleted email but never attached are those owners' records, hold only a keyed hash,
   and are left as they are),
   guardian links as the guardian, the group plans they authored and their emailed link
   tokens (`auth_tokens`, so no outstanding link works). `ON DELETE SET NULL`
   clears the remaining references: answered proposals keep the athlete's row with
   `created_by_user_id` and `group_id` null (an accepted proposal's session is the athlete's own
   and is untouched); a grant this user revoked as a guardian stays revoked with
   `revoked_by_user_id` null; an invite this user redeemed stays used with
   `redeemed_by_user_id` null; access-log `grant_id` becomes null when the grant goes.
5. One `account_deletions` row (the user's id and the time) is added, in the same transaction
   ("Operational: deletion ledger"). `reapply_deletions` repeats steps 1-4 after a restore and
   adds no row.

Parse runs are deleted with the account (not scrubbed: the account's parser-quality metrics go
too). The coverage test (`tests/test_account.py`, and on the migrated Postgres schema
`tests/test_account_postgres.py`) seeds every table, deletes the account and asserts that no
column referencing `users.id` or `athletes.id` (introspected) still holds the deleted ids, that
every seeded row about the user is gone, that every other person's row is still there and that
the athlete's text appears nowhere. The anonymised access-log rows are the only rows that record
the deleted account's activity, and they reference neither id. A `waitlist_signups` row with the
account's email (any case) is deleted with the account (step 3a; covered by the same test);
other waitlist rows are untouched.

## AI activity profiles (migration 0027, 2026-12-03)

ADR 0003, docs/LOAD_MODEL.md section 14, docs/PARSER_CONTRACT.md "Estimator contract". Nothing
is read from or written to this table while `AI_ESTIMATE_POLICY` is `off` (the default).
Under `unmatched` it holds activities the knowledge base does not know; under `always`
(2026-12-04) also activities it knows. Current versions on new rows: rulebook `0.3.0`, prompt
`1.2.0`, schema `1.1.0` (2026-12-04: the `sets` base unit).

| Table | Columns |
|---|---|
| `ai_activity_profiles` | athlete_id (FK `athletes.id`, ON DELETE CASCADE, index), profile_key (String 64), status (String 16), failure_code? (String 32), request (JSON), profile? (JSON), samples (JSON list), checks (JSON list), usage (JSON), agreement? (JSON), confidence? (Float), model (String 64), effort (String 16), rulebook_version, prompt_version, schema_version, kb_version (String 32 each), calls (Integer), requested_at, completed_at?, created_at, updated_at; **unique (athlete_id, profile_key)** |

ORM: `AiActivityProfileRow` in `backend/app/db/models.py`; service
`backend/app/services/ai_estimates.py`. One row per athlete and described activity that the
knowledge base does not know. It holds the combined, checked profile the engine computes from,
and the audit trail behind it. **No number in this table is a stored estimate**: estimates are
computed by the engine from `profile` and each session's own dose and live in
`load_estimates`. JSON columns are JSON on SQLite and JSONB on Postgres.

- **Key.** `profile_key` is the SHA-256 (hex) of the normalised activity descriptor (name in
  lowercase words and digits, sport, kind, base unit; never minutes, counts or effort)
  together with the
  knowledge-base, rulebook, prompt and schema versions, the model id, the effort and the two
  sample counts (`ESTIMATOR_SAMPLES`, `ESTIMATOR_EXTRA_SAMPLES`). The same activity described
  the same way reuses the row and costs no model call. For an activity the knowledge base
  knows (policy `always`, docs/LOAD_MODEL.md section 14.16) the key also holds the entry's id
  (`table_id`) and the stated sets, reps and kilograms, so a different sets x reps or weight
  is a new key and a new estimate; minutes, counts and effort still only rescale. A change of any of those items is a new
  key and a new row; older rows are kept and no longer read. The key is never exposed: an
  estimate refers to its profile by the row's random `id` (`ai:<id hex>`), because a hash of
  the athlete's words could be guessed.
- **`status`** (`failure_code` is set only for `failed`):

  | status | Meaning |
  |---|---|
  | `pending` | Scheduled by a session write or Recompute; no call made yet |
  | `running` | Claimed by a background run (a conditional update from `pending`, so two workers never run the same row) |
  | `ready` | `profile` holds the combined profile; `confidence` and `agreement` are set |
  | `cannot_estimate` | The model answered that the text is not a physical activity it can place. Kept; not asked again under the same key |
  | `failed` | `failure_code` is `check_failed` (an answer was rejected by the schema or the checks, or the merged profile did not validate), `provider_failed` (provider failures were the only cause) or `daily_cap`. May be scheduled again after `ESTIMATOR_RETRY_AFTER_SECONDS`, on the same row |

  A row still `pending` or `running` after `ESTIMATOR_PENDING_TIMEOUT_SECONDS` counts as lost
  and may be scheduled again (the same row goes back to `pending`).
- **`request`**: the `ActivityDescriptor` as sent (D11): the activity's name as written
  (cleaned, at most 120 characters), sport, kind, base unit and amount, stated minutes, sets,
  reps, count and count unit, kilograms, effort rating, intensity band and its source, and
  `table_id` for an activity the knowledge base knows. It holds the dose
  of the session that scheduled the estimate. Nothing else about the athlete.
- **`profile`** (`AiActivityProfile`): base unit, unit-scale class and value, reference
  activity and fit, the cells (region, load type, level 1 to 5, rule) and the structure
  emphasis map. Validated against the loaded knowledge base on every read; a row that no longer
  validates is treated as `check_failed`.
- **`samples`**: one entry per provider call, in order: index, status (`ok`, `invalid`,
  `error`), a code for invalid or failed ones, and for answered calls the raw answer
  (`payload`), token usage, stop reason, the provider's response id and the latency. The raw
  answer includes the model's own numbers and its short free texts (`understood_as`,
  `cannot_estimate_reason`, each `basis`); a text that fails the safety-language checker is
  blanked before it is stored. No API response shows these texts.
- **`checks`**: every recorded check event (`CheckEvent`: sample index, check, code, ids,
  expected and received numbers). Codes and ids only, never model or athlete text.
- **`usage`**: token counts summed over the calls of the row's last run (`samples` and
  `checks` are also those of the last run). **`agreement`**: `SampleAgreement`
  (samples, cells, identical share, largest spread). **`confidence`**: the profile's own factor
  (fit x sample agreement x clamp penalty); the per-cell confidence is computed per session.
- **`model`, `effort`, the four versions**: what the row was scheduled with. **`calls`**:
  provider calls made for the row since `requested_at` (the daily cap counts them);
  **`requested_at`** is when it was last scheduled, **`completed_at`** when its last run
  stored an outcome.
- Every query is filtered by `athlete_id`. Profiles are never shared between athletes.
- **Sharing: owner only.** The table is in `OWNER_ONLY_TABLES` (`app/core/sharing.py`): no
  `DataCategory` maps to it, so no grant can ever include it, and no shared read path exists.
  A grantee sees only the engine's checked values, through `load_estimates` under the `load`
  category. No endpoint returns the table itself; the owner gets it in the account export.
- **Export.** In `TABLE_EXPORTS` by `athlete_id` (seeded by `tests/account_seed.py` for the
  export and deletion coverage tests) (`tables.ai_activity_profiles`, label "AI
  activity estimates (profiles, raw answers and checks)"), under the export's usual column
  rules, so the athlete
  can see the descriptor that was sent and every raw answer.
- **Deletion and retention.** Removed with the account by CASCADE from `athletes`. There is no
  retention job and no per-row delete: a profile stays when the session that scheduled it is
  edited or deleted, so the activity name in `request` is kept until the account is deleted.
  Rows under an old key (after a version or model change) are kept as well.
- **Migration `0027_ai_activity_profiles.py`** (revises 0026): creates the table with its
  unique constraint and the `athlete_id` index, and adds the nullable
  `load_estimates.estimator_version` and `estimator_model` (NULL for every existing row, so
  nothing becomes stale by the migration). Downgrade drops the two columns and the table:
  stored profiles are lost and would be estimated again; stored estimates with AI parts keep
  their `regional` JSON until `POST /load/recompute?force=true` rebuilds them from the table
  alone.

## Health log (migration 0028, 2026-12-04)

Medical and biomechanics review (`docs/research/medical-biomechanics-review.md` sections 3.6,
3.7, 4.4, 4.5, 4.8), package H. API: docs/API.md "Wellness", "Soreness and pain", "Illness
notes", "Health problems", "Measurements", "Safety notes".

**New columns on existing tables** (all nullable; rows written before the migration are valid
and read as before):

| Table | Column | Type | Meaning |
|---|---|---|---|
| `soreness_entries` | `area` | String 40, null | A pain-log body area (`backend/knowledge_base/body_areas.yaml`), as the athlete chose it. NULL on a row that names only a region; the API then derives the area from `region_to_area`. |
| `soreness_entries` | `side` | String 8, null | `left`, `right`, `both`, `centre` |
| `soreness_entries` | `participation` | String 24, null | `none`, `full_with_symptoms`, `reduced`, `could_not_train` |
| `soreness_entries` | `flags` | JSON list (JSONB on Postgres), null | Zero or more of `night_pain`, `hurts_to_walk`, `swelling`, `locking_giving_way`, `numbness_weakness`, `sudden_onset`, in that order; NULL when none |
| `soreness_entries` | `region_id` | String 80, **now nullable** | NULL when the entry names only an `area` (the head, for one, has no load region). The service requires `area`, `region_id` or both. |
| `wellness_checkins` | `sleep_hours` | Float, null | Self-reported hours slept, 0–16 in steps of 0.5 (DTO-validated) |

**The body areas** are a fixed list of 18 (`head`, `neck`, `shoulder`, `upper_arm`, `elbow`,
`forearm`, `wrist`, `hand`, `chest`, `thoracic_spine`, `lumbosacral`, `abdomen`, `hip_groin`,
`thigh`, `knee`, `lower_leg`, `ankle`, `foot`) in the knowledge base (KB 0.7.0), with one area
for each of the 21 load regions (`whole_body` has none). They are not load regions: no estimate
is stored or computed for an area, and area ids never appear in `load_estimates`. Area ids are
permanent, like region ids.

**New tables.** All three carry `id`, `created_at`, `updated_at` and `athlete_id` (FK
`athletes.id`, ON DELETE CASCADE). ORM: `IllnessNote`, `HealthProblem`, `Measurement` in
`backend/app/db/models.py`.

| Table | Columns |
|---|---|
| `illness_notes` | date (Date), symptoms (JSON list of `fever|sore_throat|cough|blocked_nose|chest_symptoms|breathless_at_rest|stomach|aches|fatigue|other`), trained (String 8: `yes|reduced|no`), note? (String 500, private); index (athlete_id, date); several rows per day allowed |
| `health_problems` | onset_date (Date), area (String 40, a body area), side? (String 8), sudden_onset? (Boolean), days_missed (Integer, 0–3650), end_date? (Date), note? (String 500, private); index (athlete_id, onset_date). **No column for a cause or a condition name.** |
| `measurements` | date (Date), measured_by? (String 80, free text), kind (String 40: `shoulder_internal_rotation_deg|shoulder_external_rotation_deg|shoulder_er_strength|shoulder_ir_strength|hip_internal_rotation_deg|grip_strength_kg|other`), left_value? (Float), right_value? (Float), unit (String 16), note? (String 500, private); index (athlete_id, date). **No threshold, band or derived column.** |

- No `source` / `confidence` columns: every value is the athlete's own report (or a value they
  copied from a professional); nothing is estimated. The guidance, the days-missed band and the
  check-in comparison are derived on read and never stored.
- Why not `records` rows: the Phase 7b record model is versioned, staff-authored, team-scoped
  and adult-only; a private log every athlete (a minor too) keeps for themselves fits none of
  that. Decision recorded in docs/PROGRESS.md.
- **Category.** `soreness_entries` stays `soreness` and `wellness_checkins` stays `wellness`: the
  new columns travel with the existing per-category grant (a shared viewer gets the area, side,
  ticks, training answer, guidance reasons and `sleep_hours`, never a note). The three new
  tables are in `OWNER_ONLY_TABLES`: no `DataCategory`, so no grant, guardian link or team role
  can include them, for adults and minors alike, and no shared read path exists.
- **Export.** All three new tables are in `TABLE_EXPORTS` by `athlete_id` (`tables.illness_notes`,
  `tables.health_problems`, `tables.measurements`; CSV one file each); the new columns of
  `soreness_entries` and `wellness_checkins` are exported with their tables automatically.
- **Deletion.** Per row on request (`DELETE /illness-log/{id}`, `/health-problems/{id}`,
  `/measurements/{id}`); with the account by CASCADE from `athletes`. No retention job.
- **Migration** `0028_health_log.py` (down_revision 0027): the `soreness_entries` changes go
  through `batch_alter_table` (plain ALTERs on Postgres, copy-and-move on SQLite, which cannot
  drop NOT NULL in place). Downgrade drops the three tables and the new columns (their data is
  lost) and restores NOT NULL on `region_id`, first setting `region_id = area` on rows that
  named only an area, so no soreness row is lost. Tests: `tests/test_migrations.py` (Postgres),
  `tests/test_migration_0028_sqlite.py` (SQLite).

## Session and profile fields (migration 0030, 2026-12-04)

Medical and biomechanics review (`docs/research/medical-biomechanics-review.md` section 5),
package S. API: docs/API.md "`PATCH /auth/profile`", "`POST /sessions`", "Session timing and
context", "`PATCH /sessions/{id}`", "Matches", "Shared reads". Ten nullable columns on three
existing tables; NULL for every row written before the migration; nothing is backfilled.

| Table | New column | Type | Rule |
|---|---|---|---|
| `sessions` | start_time? | Time (no timezone) | Local time of day on `session_date`, to the minute; entered by hand |
| `sessions` | rpe_rated_at? | DateTime with timezone (UTC) | Set by the server only, when `session_rpe` is given or changed; cleared with the rating. NULL for ratings stored before 0030 |
| `sessions` | effort_legs?, effort_upper_body?, effort_breathing? | Float | 0-10, validated by the DTO; the athlete's own record |
| `matches` | format? | String 16 | `best_of_3|best_of_5|pro_set|tiebreak_sets|other` (`MatchFormat`) |
| `matches` | games_played? | Integer | 0-200, validated by the DTO; entered by hand, never derived from `score` |
| `matches` | doubles? | Boolean | true doubles, false singles, NULL not said |
| `athletes` | backhand? | String 16 | `one_handed|two_handed` (`Backhand`) |
| `athletes` | max_heart_rate? | SmallInteger | 100-230 beats per minute, validated by the DTO; entered by the athlete |

- **Not parser fields.** `ParsedSession`, `ParsedActivity` and `MatchIn` (the parser tool
  schema) are unchanged. The session columns are `SESSION_MANUAL_FIELDS` in
  `backend/app/db/models.py` (plus the server-set `rpe_rated_at`); the match columns are written
  through `MatchCreate`, `MatchPatch` and `match_details`.
- **No load input.** None of the ten columns is read by `app.load_engine` or is part of a
  stored estimate, so no `load_estimates` row becomes stale. `athletes.backhand` is read at
  request time only, to word the weekly site counts.
- **Derived at read, stored nowhere:** `hours_since_previous_session`, `rating_delay_hours`,
  `rating_recalled`, `avg_hr_pct_of_max` (`app/services/session_context.py`).
- **Corrections.** A `PATCH /sessions/{id}` that changes `start_time` or an `effort_*` rating
  writes a session-level `corrections` row (`start_time` as the string `"HH:MM:SS"`); these
  fields rank after the `SESSION_FIELD_ORDER` fields. `rpe_rated_at` never has a row of its own.
- **Data categories.** `sessions.start_time` is `training` and the three `matches` columns are
  `matches`: they travel with the row under the grant that already carries it. The `effort_*`
  ratings, `rpe_rated_at`, `athletes.max_heart_rate` and `athletes.backhand` are owner-only: no
  shared payload, digest, guardian view, report or Ask Zamor fact carries them.
- **Export and deletion.** `sessions` and `matches` are exported column for column, so the new
  columns are in the JSON and CSV exports with no registry change; `backhand` and
  `max_heart_rate` are in the export's `profile`. All ten go with their row (session delete,
  match delete, account deletion); there is no separate retention window.
- **Migration** `0030_session_profile_fields.py` (down_revision 0029): ten `ADD COLUMN`s.
  Downgrade drops them in batch mode (their data is lost). On an existing SQLite database:

  ```sql
  ALTER TABLE sessions ADD COLUMN start_time TIME;
  ALTER TABLE sessions ADD COLUMN rpe_rated_at DATETIME;
  ALTER TABLE sessions ADD COLUMN effort_legs FLOAT;
  ALTER TABLE sessions ADD COLUMN effort_upper_body FLOAT;
  ALTER TABLE sessions ADD COLUMN effort_breathing FLOAT;
  ALTER TABLE matches ADD COLUMN format VARCHAR(16);
  ALTER TABLE matches ADD COLUMN games_played INTEGER;
  ALTER TABLE matches ADD COLUMN doubles BOOLEAN;
  ALTER TABLE athletes ADD COLUMN backhand VARCHAR(16);
  ALTER TABLE athletes ADD COLUMN max_heart_rate SMALLINT;
  ```

  Tests: `tests/test_migrations.py` (Postgres), `tests/test_migration_0030_sqlite.py` (SQLite).

## Rest days (migration 0026, 2026-12-02)

| Table | Columns |
|---|---|
| `rest_days` | athlete_id (FK `athletes.id`, ON DELETE CASCADE, index), date (Date), created_at, updated_at; **unique (athlete_id, date)** |

ORM: `RestDay` in `backend/app/db/models.py`. One row per athlete and day the athlete marked as
a rest day (`PUT /rest-days/{date}`, idempotent; `DELETE` removes it). The row carries no
number and no text: it tells a known rest day from a day that was not logged
(docs/LOAD_MODEL.md section 6.16). A row on a day that also has a session is kept and ignored
(the session wins); it shows again if the session is deleted.
- Category: `training` (`CATEGORY_OF_TABLE`), the same as `sessions`, so it can never be shared
  more widely than the sessions themselves. Private by default; no shared read path returns it
  in this version.
- Export: in `TABLE_EXPORTS` by `athlete_id` (`tables.rest_days`, CSV `rest_days.csv`, PDF
  "Rest days").
- Deletion: per day on request; with the account by CASCADE from `athletes`. No retention job.
- Migration `0026_rest_days.py` creates the table; downgrade drops it (the marks are lost and
  those days read "not logged" again; no session, estimate or total depends on them).

## Phase 7: multi-sport (migration 0020)

- `Sport` (`app/schemas/common.py`) gains `softball`, `volleyball`, `track_field`, `cycling`
  (and keeps `other`); every existing value stays. `sessions.sport`, `athletes.primary_sport`
  and `athletes.secondary_sports` hold these values as strings.
- `athletes.primary_sport` is required at signup (no API default; the column was always NOT
  NULL). `athletes.secondary_sports` is a NOT NULL JSON array (`JSONB` on Postgres) with server
  default `'[]'`: at most 5 distinct `Sport` values, never the primary sport, in the athlete's
  order. `PATCH /auth/profile` replaces the whole list. Existing athletes read back
  `primary_sport = tennis`, `secondary_sports = []` (AC7.4).
- Nothing stored depends on the sport list: sessions keep their own `sport`, load estimates
  are per session, and the sport capability flags (`docs/API.md` "Sport capabilities") are
  computed on read, never stored.
- The parser reads `Athlete.primary_sport` and `Athlete.secondary_sports` (ORM attributes,
  `str` and `list[str]` of `Sport` values) for sport-aware hints.
- Migration `0020_athlete_secondary_sports.py`: adds the column; downgrade drops it.

## Phase 7b: organizations, teams and the shared record

Binding decisions: docs/PROGRESS.md "Phase 7b ... plan (2026-10-28)" P7-D1..P7-D11. API:
docs/API.md "Organizations and teams (Phase 7b)", "Records (Phase 7b)". DTOs:
`backend/app/schemas/teams.py`, `backend/app/schemas/records.py`; categories and registries:
`backend/app/core/sharing.py`. **Adults only** (P7-D9): every table below is written only for
accounts aged 18 or over, and only about subject athletes aged 18 or over.

### Categories and roles (contracts landed in T1)
- `DataCategory` gains `clinical` (in `SENSITIVE_CATEGORIES`) and `restriction_summary` (not
  sensitive: it is the derivative written so that coaches never need `clinical`). Both are in
  `GRANTABLE_CATEGORIES`; neither is in `DEFAULT_SHARED_CATEGORIES` (still empty) and neither is
  implied by any other category (`is_shared` is a plain membership test).
- T2b (owner 2026-10-28) adds `nutrition` (sensitive, grantable, role-limited) and
  `mental_health` (highly sensitive, in `SENSITIVE_CATEGORIES`, **not** in
  `GRANTABLE_CATEGORIES`: a grant naming it is a validation `422` for every role). Neither is
  default or implied.
- `ROLES_FOR_CATEGORY` (P7-D3, T2b; total over `GRANTABLE_CATEGORIES`, test-enforced; a category
  it does not list is held by no role). Least privilege for the T2b roles: P7-D25.

  | Grant role | training | load | wellness | soreness | matches | clinical | restriction_summary | nutrition |
  |---|---|---|---|---|---|---|---|---|
  | `coach` | yes | yes | yes | yes | yes | - | yes | - |
  | `s_and_c` | yes | yes | yes | yes | yes | - | yes | - |
  | `physio` | yes | yes | yes | yes | yes | yes | yes | yes |
  | `athletic_trainer` (T2b) | yes | yes | yes | yes | yes | yes | yes | yes |
  | `clinician` | yes | yes | yes | yes | yes | yes | yes | yes |
  | `nutritionist` (T2b) | yes | yes | yes | - | yes | - | - | yes |
  | `sport_psychologist` (T2b) | - | - | yes | - | - | - | - | - |
  | `guardian` | yes | yes | yes | yes | yes | - | - | - |
  | `family` | yes | yes | yes | yes | yes | - | - | - |

  `journal`, `cycle` and `mental_health`: no role. Enforced on `GrantCreate` (schema
  validator, `422`), on `PATCH /sharing/grants/{id}` (service, the role is stored: `422
  category_not_allowed_for_role`, T2), on accepting an invitation (a stored row breaking it is
  `404`, T2b) and by `app.core.permissions.grant_allows` (defence in depth: a stored row breaking
  the rule unlocks nothing in that category).
- `GrantRole` gains `clinician` and (T2b) `nutritionist`, `sport_psychologist`,
  `athletic_trainer`: together `ADULTS_ONLY_GRANT_ROLES` (also in `ADULT_GRANTEE_ROLES` for
  defence in depth; the service refuses them for a minor owner outright). The athletic trainer
  has the physio's rights everywhere (categories, team staff, record writes and reads, digest)
  except that a minor can never grant it.
- `RecordType` (`practice_note|clinical_note|restriction_summary|nutrition_note|psych_note`) and
  `category_of_record_type` (total, test-enforced): `practice_note` -> `training`,
  `clinical_note` -> `clinical`, `restriction_summary` -> `restriction_summary`,
  `nutrition_note` -> `nutrition`, `psych_note` -> `mental_health` (never grantable, so no grant
  ever reads one).
- `READER_ROLES_FOR_RECORD_TYPE` (T2b; total, test-enforced; enforced by the T3 service): the
  grant roles whose grantee may read someone else's record of that type, on top of a live grant
  naming its category in the record's team scope. No role reads another discipline's notes by
  default; guardian and family never read records (P7-D13).

  | `record_type` | Readers besides the athlete and the author | Writers (role + live grant naming) |
  |---|---|---|
  | `practice_note` | coach, s_and_c, physio, athletic_trainer, clinician | coach, s_and_c + `training` (and the athlete, own) |
  | `clinical_note` | physio, athletic_trainer, clinician | physio, athletic_trainer, clinician + `clinical` |
  | `restriction_summary` | named recipients among coach, s_and_c, physio, athletic_trainer, clinician | physio, athletic_trainer, clinician + `clinical` |
  | `nutrition_note` | nutritionist, physio, athletic_trainer, clinician | nutritionist + `nutrition` |
  | `psych_note` | nobody | sport_psychologist + a live grant (it can only name `wellness`) |

  Writers: `WRITER_ROLES_FOR_RECORD_TYPE`. `clinical_note` and `psych_note` creation, revision and
  approval are behind `CLINICAL_NOTES_ENABLED` (`RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING`).
- A grant that is team-scoped, has an adults-only role, or names `clinical` /
  `restriction_summary` / `nutrition` / `mental_health` (`RESTRICTED_FOR_MINOR_CATEGORIES`) is
  refused for a minor owner (P7-D9; T2 service, `403 adults_only`).

### Tables
All carry `id`, `created_at`, `updated_at`.

Migration `0021_phase7b_teams.py`:

| Table | Key fields |
|---|---|
| `organizations` | name (String 120, contact-detail filter as for display names), created_by_user_id? (FK users SET NULL; indexed, for export and deletion); no athlete reference |
| `teams` | organization_id (FK organizations RESTRICT), name (String 80), archived_at?; index organization_id. Teams and organizations are never hard-deleted in Phase 7b (no endpoint); RESTRICT keeps a record or grant from ever losing its team scope |
| `seasons` | team_id (FK teams CASCADE), name (String 60), starts_on, ends_on (Date; `ends_on >= starts_on`, at most 366 days); index team_id. Labels only: nothing is filtered by season |
| `memberships` | organization_id (FK organizations RESTRICT), team_id? (FK teams RESTRICT; NULL only for role `org_admin`), user_id? (FK users CASCADE, SET NULL from 0025; NULL while an invitation waits for an account, and for an ended membership whose account was deleted), role (String 16, String 32 from 0022: `org_admin|team_manager|coach|s_and_c|physio|clinician|nutritionist|sport_psychologist|athletic_trainer|athlete`), status (String 16, stored `invited|active|suspended|ended`), ended_reason? (String 16: `declined|withdrawn|expired|left|removed`), invite_email_hash? (String 64, indexed), invite_email_hint? (String 320), invited_by_user_id? (FK users SET NULL), invite_expires_at? (created + 14 days), accepted_at?, valid_from? (= accepted_at), valid_to? (= the end time), ended_by_user_id? (FK users SET NULL); indexes (team_id, status), (user_id, status), (organization_id, role). One non-ended membership per (team, user) and per (team, invite_email_hash): partial unique indexes `ux_memberships_team_user_open` / `ux_memberships_team_invite_open` over rows whose stored status is not `ended` (on Postgres and SQLite), plus the same service check. A stored `invited` row past `invite_expires_at` reads `ended` / `expired`; the service stores that end (status `ended`, `valid_to` = the expiry) before a new invitation of the team is checked, so an expired invitation never blocks a new one. `org_admin` rows have `team_id` NULL (NULLs never collide in the unique indexes) |

`grants` gains (0021): team_id? (FK teams RESTRICT; P7-D4) and ended_by_membership_id? (FK
memberships SET NULL: set when a membership end revoked the grant, P7-D8; drives the transition
report). T3 (P7-D32): a team-scoped grant's `role` must equal the grantee's membership role in
that team: create answers as for any address (review fix D, no account-dependent refusal),
accept is `409 team_membership_required`, and `team_scope_active` treats a stored mismatch as
ineffective (it allows nothing). Index (team_id, status). A team-scoped grant is effective only while the owner and the
grantee (in a staff role, `GRANTEE_STAFF_ROLES`) both hold a stored `active` membership of that
team (`app.core.permissions.team_scope_active`, checked by `authorize` and
`GET /shared/athletes`): a suspension pauses it without changing the row, a membership end
revokes it. One live grant per (owner, typed email or grantee) **and scope** (`team_id`, or
none); a personal and a team-scoped grant to the same person can coexist. Team-scoped grants
carry only roles `coach`, `s_and_c`, `physio`, `clinician` and (T2b) `nutritionist`,
`sport_psychologist`, `athletic_trainer`; the grantee's membership must be one of the staff roles
in `GRANTEE_STAFF_ROLES` (the same seven). `GrantOut.revoked_by` reads `team`
for a grant a membership end revoked.

Migration `0022_phase7b_roles.py` (T2b): `grants.role` and `memberships.role` widen to String 32
(`sport_psychologist` has 18 characters). No new table or column.

Migration `0023_phase7b_records.py`:

| Table | Key fields |
|---|---|
| `records` | lineage_id (UUID, = the id of version 1; indexed), version (Integer >= 1; unique (lineage_id, version)), athlete_id (FK athletes CASCADE; the subject and owner, P7-D1), team_id? (FK teams RESTRICT), record_type (String 32, `RecordType`), status (String 16: `draft|approved|superseded|archived`), event_at (timestamptz), author_user_id? (FK users SET NULL), approved_by_user_id? (FK users SET NULL), approved_at?, superseded_at?, archived_at?, source (String 16, `Source`; `reported` for human-written records), confidence (Float 0-1; 1.0 for human-written records), payload (JSON/JSONB, per-type schema below); indexes (athlete_id, record_type, status), (author_user_id), (team_id) |
| `restriction_summary_recipients` | record_id (FK records CASCADE; a `restriction_summary` version), athlete_id (FK athletes CASCADE; = the record's athlete, so the row is filtered by its owner like every athlete-data row), recipient_user_id (FK users CASCADE); unique (record_id, recipient_user_id); indexes (recipient_user_id), (athlete_id) |
| `audit_events` | actor_user_id? (FK users SET NULL), subject_athlete_id? (FK athletes CASCADE), team_id? (FK teams SET NULL), action (String 40), outcome (String 16: `allowed|denied|done`), reason? (String 40, a code), object_type (String 24: `record|membership|grant|transition_report|export`), object_id? (UUID, no FK), endpoint? (String 120, route template), seq (BigInteger NOT NULL, from 0025: insertion order; every read orders by (created_at, seq)); indexes (subject_athlete_id, created_at), (actor_user_id, created_at) |

0023 also widens `access_log.category` from String 16 to String 32 (`restriction_summary` has 19
characters; a summary read could not be logged on Postgres before).

`audit_events.action` values (T3): records `record_read` (outcome `allowed` / `denied`, reason
`author|grant|no_grant|not_current|not_recipient|summary_ended|psych_note|athlete_note|draft|minor_subject|unknown_type`),
`record_create`, `record_revise`, `record_approve`, `record_archive`, `record_draft_delete`,
`record_delete_all_versions` (reason: the record type; object: the lineage id); memberships
`org_admin_created`, `invite`, `withdraw`, `accept`, `decline`, `suspend`, `reinstate`, `end`;
`transition_report_read` (subject: the reading athlete); `account_export` (reason: the format).
Membership rows carry no subject athlete. The athlete's own record reads are not audited.

Per-type `records.payload` (exactly the request DTO's payload, `app.schemas.records`):
- `practice_note`: `text` (1-4000 characters, trimmed; newlines allowed, no other control or
  format character), `related_session_id?` (one of the subject athlete's sessions the author can
  read). Sport-agnostic: no sport fields.
- `clinical_note`: `text` (1-8000 characters, same character rule).
- `nutrition_note` (T2b): `text` (1-8000 characters, same character rule).
- `psych_note` (T2b): `text` (1-8000 characters, same character rule).
- `restriction_summary`: `lines` (1-5, each 1-120 characters, one line of plain text),
  `effective_from`, `ends_at` (Dates in the athlete's timezone, inclusive;
  `effective_from <= ends_at <= effective_from + 90 days`). Recipients are rows of
  `restriction_summary_recipients`, not payload. No attachments and no link to a clinical note.

Notes:
- **Versions** (AC7b.5): payload, event_at, record_type, athlete_id and team_id of a row are
  never updated after insert. An edit inserts version n+1 (status `draft`) of the same lineage;
  only the lineage's author creates versions. Approving version n+1 sets the previously
  approved version to `superseded` (with `superseded_at`) in the same transaction; a draft
  replaced by a newer draft becomes `superseded` too. A lineage has at most one `draft` and at
  most one `approved` version. `archived` ends the lineage (no further versions). Only `status`,
  `approved_*`, `superseded_at`, `archived_at` and `updated_at` ever change.
- **Who reads what** (P7-D1, D2, D4, D5): the subject athlete reads every non-draft version
  about them ("non-draft" = ever approved, `approved_at` set; a draft replaced by a newer draft
  is stored `superseded` but stays author-only, P7-D34); an author reads every version they authored, for as long as the row exists, even
  after their grant ended; a draft is visible to its author only. Anyone else reads only the
  lineage's current `approved` version, through `authorize` with
  `category_of_record_type(record_type)` and a live grant whose `team_id` equals the record's
  (NULL matches NULL only), from a grantee who (for a team-scoped grant) is, like the owner, an
  active member of that team in a staff role (`GRANTEE_STAFF_ROLES`). A restriction summary
  additionally requires the reader to be a named recipient, and is shown only while
  `today <= ends_at` (athlete's timezone) and not archived or superseded. Membership alone,
  `org_admin` and `team_manager` included, reads nothing (AC7b.3). A stored `record_type` that is
  not a `RecordType` is shown to nobody but the athlete and the author (fail closed).
- **Write rights** (P7-D6, T3): see docs/API.md "Records (Phase 7b)". Every write also needs a
  verified email and adult actor and subject (the athlete's deletion of a record about them,
  P7-D15, needs no verified email).
- **Athlete deletion of a record (P7-D15, T3):** `DELETE /records/{id}/lineage` by the subject
  athlete deletes every version of the lineage (and its recipient rows, CASCADE) for everyone;
  one `audit_events` row without content (`record_delete_all_versions`) remains.
- `audit_events` is append-only like `access_log` (ORM guard on update and delete, including
  bulk statements; no API route writes or reads it in Phase 7b). It records granted and denied
  record reads (denied only when the record exists), record writes, approvals and archives,
  membership changes (invite, accept, decline, withdraw, suspend, reinstate, end), transition
  report reads and account exports: ids, action, outcome and reason code only, never record
  content, names or emails (P7-D10). Allowed non-author record reads also write the usual
  `access_log` row (the athlete's "who viewed what").
- No `source` / `confidence` on the team tables and `audit_events` (account metadata, not
  estimates); `records` carries both (CLAUDE.md rule 3).

### Registries (`app.core.sharing`)
| Table | Registry | Why |
|---|---|---|
| `organizations`, `teams`, `seasons`, `memberships` | new `ORGANIZATION_TABLES` | team structure keyed by users; no column ending in `athlete_id`; no category, so no grant includes them |
| `grants` (new columns) | `ACCOUNT_METADATA_TABLES` (unchanged) | |
| `records` | new `ROW_CATEGORY_TABLES` (`{"records": "record_type"}`) | athlete data whose category depends on the row; every read path maps `record_type` through `category_of_record_type` before `authorize` |
| `restriction_summary_recipients` | `CATEGORY_OF_TABLE` -> `restriction_summary` | has `athlete_id`; every row is part of one summary |
| `audit_events` | `ACCOUNT_METADATA_TABLES` | references an athlete through `subject_athlete_id`, like `access_log`; not athlete data a grant can expose |

Test rule (`tests/test_sharing.py::test_every_athlete_owned_table_maps_to_exactly_one_category`;
T2 added the `ORGANIZATION_TABLES` checks, T3 adds the records tables): every table with an `athlete_id` or `session_id` column is in exactly
one of `CATEGORY_OF_TABLE`, `OWNER_ONLY_TABLES`, `ROW_CATEGORY_TABLES`; each
`ROW_CATEGORY_TABLES` entry names an existing column of that table; `ORGANIZATION_TABLES` have no
column ending in `athlete_id` and join the list of non-athlete tables; all registries are
pairwise disjoint (already asserted by `tests/test_phase7b_contracts.py`).

### FK and cascade summary
- Athlete deleted: `records`, `restriction_summary_recipients` and `audit_events` about them go
  (CASCADE); their memberships go with their user.
- User deleted (from 0025, review fix M): their open memberships and waiting invitations are
  deleted (explicit step); their **ended** memberships stay with `user_id`, `invite_email_hash`
  and `invite_email_hint` NULL (FK SET NULL), and the grants to them that a membership end
  revoked stay `revoked` with `grantee_user_id` / `grantee_email_hash` / `grantee_email_hint`
  NULL (explicit step; every other grant to them still goes by CASCADE), so the athlete's
  transition report and the `team` revoke label survive and name "a deleted account" (null).
  Recipient rows (CASCADE); `records.author_user_id`,
  `approved_by_user_id`, `organizations.created_by_user_id`, `memberships.invited_by_user_id` /
  `ended_by_user_id`, `audit_events.actor_user_id` become NULL. Drafts the user authored about
  other athletes are deleted first (an explicit deletion step: nobody else may ever read them).
  An organization whose last `org_admin` is deleted stays, without an admin (open question).
- Team / organization: RESTRICT from `records`, `grants`, `memberships` (never deleted in 7b);
  `seasons` CASCADE with the team; `audit_events.team_id` SET NULL.

### Export and deletion
- Export (`TABLE_EXPORTS`): organizations the user created, with their teams and seasons
  (labels and dates; T2); the user's memberships (any
  status, with organization and team names) and invitations the user sent (with
  `invite_email_hint`, never the hash: `invite_email_hash` joins `DROPPED_COLUMNS`); waiting
  invitations addressed to the user's verified email (adults only, like grants); `records` about
  the athlete that are not drafts (ever approved), plus every version the user authored (any
  subject, drafts included, P7-D2; the subject appears by display name only, nothing else of
  that athlete; extra column `team_name`; so a psych note is only in its author's and its
  athlete's export); `restriction_summary_recipients` of every exported record (as display
  names); `audit_events` whose `subject_athlete_id` is the athlete (rows where the user was only
  the actor are other athletes' records and are not exported, like `access_log`), and of those
  about a record only rows whose object is a version about the athlete that was ever approved,
  plus the athlete's own `record_delete_all_versions` rows (review fix L, P7-D1 / D34: the
  creation, revision, reads and deletion of a staff draft never reach the athlete; rows about
  versions that no longer exist stay stored but are not exported), in (created_at, seq) order;
  `audit_events.seq` joins `DROPPED_COLUMNS` (a platform-wide counter). User and
  athlete id columns become `<name>_display_name` as for every table. The coverage test seeds
  every new table.
- Export, T2 detail: in an invitation the user sent, the invited person (`user_display_name`)
  and who ended it (`ended_by_display_name`) are null until that person accepted, exactly as
  the app never names them; `organization_name` and `team_name` are added to every membership
  row.
- Deletion (`app.services.account_deletion`): review fix M adds one step (open memberships
  and waiting invitations deleted, ended memberships and the grants their end revoked
  anonymised, see the FK summary above; organizations / teams / seasons stay, the references
  above become NULL); T3 adds one
  step before the user row goes, deleting the never-approved versions (drafts) the user
  authored; then the cascades above. Approved versions the user wrote about other athletes stay
  on those athletes' records with `author_user_id` / `approved_by_user_id` NULL (P7-D33).
  `audit_events.actor_user_id` is cleared through an explicit anonymise helper
  (`app.db.models.anonymise_audit_actor`, the one update the append-only table allows, as
  `access_log.viewer_user_id`). Each export adds an `account_export` audit row.

### Retention
| Data | Window | What happens | Enforced by |
|---|---|---|---|
| `memberships` invitations never accepted | 30 days after they ended (declined, withdrawn or past `invite_expires_at`) | rows deleted | daily job step 13 (`app.services.retention.prune_membership_invitations`) |
| `records`, `restriction_summary_recipients` | none | kept until the subject athlete's account is deleted, the athlete deletes the record (P7-D15), or a draft is deleted by its author | account deletion; `DELETE /records/{id}` (drafts); `DELETE /records/{id}/lineage` (the athlete) |
| `audit_events` | none (append-only, like `access_log`) | rows go with the subject athlete; a deleted actor is anonymised | account deletion |
| Ended memberships | none | kept as roster history; on the user's account deletion anonymised (`user_id` and the invited-email hash and hint NULL), not deleted, as part of the athletes' transition reports | account deletion |

### Migrations
- `0021_phase7b_teams.py`: creates `organizations`, `teams`, `seasons`, `memberships`; adds
  `grants.team_id` and `grants.ended_by_membership_id`. Downgrade: first sets every grant with a
  `team_id` to stored `revoked` (`revoked_at` = now; dropping the column must never widen a
  team-scoped grant into an unscoped one), then drops both columns and the four tables (every
  organization, team, season, membership and invitation). Grants with role `clinician` or the
  new categories need no change: pre-7b code reads an unknown role as `revoked` and drops
  unknown categories (fail closed, Phase 5 T5).
- `0022_phase7b_roles.py` (T2b): widens `grants.role` and `memberships.role` to String 32.
  Downgrade: first sets every non-terminal grant with a T2b role or naming `nutrition` /
  `mental_health` to stored `revoked` (only ever narrows sharing), renames grant role
  `sport_psychologist` to `sport_psych` (unknown to 0021 code, so inactive and listed `revoked`),
  deletes every membership and team invitation in a T2b role (0021 code cannot read them), then
  narrows both columns back to String 16.
- `0023_phase7b_records.py` (T3): creates `records`, `restriction_summary_recipients`,
  `audit_events`; widens `access_log.category` to String 32. Downgrade drops all three, with
  every record version, every summary recipient and the whole audit history (take a copy
  first), then deletes the `access_log` rows whose category does not fit String 16 (reads of the
  dropped restriction summaries) and narrows the column back.
- `0025_audit_seq_membership_user_set_null.py` (review fixes K, M): adds `audit_events.seq`
  (BigInteger NOT NULL; on Postgres the sequence `audit_events_seq`, owned by the column and its
  server default; existing rows numbered in (created_at, id) order; the application takes each
  value from the sequence, `app.db.models.next_audit_seq`, and on SQLite, tests only, counts
  per process from `MAX(seq)`), and turns `memberships.user_id`'s FK from CASCADE into SET NULL.
  Downgrade restores CASCADE (anonymised rows keep `user_id` NULL, valid under both) and drops
  the column and the sequence (order falls back to created_at, id).
