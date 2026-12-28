"""Application settings from environment variables / .env (never hard-code secrets)."""

import base64
import json
import re
from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEV_JWT_SECRET = SecretStr("dev-only-insecure-jwt-secret-change-me-0000")
"""Development-only fallback (>= 32 bytes so PyJWT does not warn about a short HS256 key).
The app refuses to start with it when APP_ENV is a deployed environment (`DEPLOYED_ENVS`)."""

DEPLOYED_ENVS = frozenset({"staging", "production"})
"""Environments that run behind the production reverse proxy (docs/DEPLOYMENT.md). Every
safety check below applies to both; `staging` differs from `production` only in allowing
`LLM_PROVIDER=stub` (the local smoke test, `deploy/smoke.sh`) and a missing Anthropic key."""

MIN_JWT_SECRET_LENGTH = 32
"""HS256 keys shorter than 32 bytes are refused in deployed environments."""

MIN_RATE_LIMIT_PEPPER_LENGTH = 32
"""A `RATE_LIMIT_PEPPER` shorter than 32 bytes is refused in deployed environments."""

PLACEHOLDER_MARKER = "REPLACE_ME"
"""The marker of every placeholder secret in `deploy/env.production.example`: a deployed
environment refuses to start with a secret that still contains it."""

MIN_GARMIN_PATH_SECRET_LENGTH = 32
"""`GARMIN_WEBHOOK_PATH_SECRET` length in deployed environments (it authenticates Garmin's
push / ping notifications, which carry no signature)."""
_URL_SAFE = re.compile(r"[A-Za-z0-9_-]+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A validation error must never echo a value: the model-level refusal's `input_value`
        # is the whole settings dict (secrets, DATABASE_URL password), and startup errors land
        # in logs. Messages name settings only (docs/DEPLOYMENT.md "Configuration").
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    database_url: str = "postgresql+psycopg://athleteos:athleteos@localhost:5432/athleteos"
    db_auto_create: bool = False
    """When true the app runs `Base.metadata.create_all` at startup (SQLite local dev, e2e).
    Refused when APP_ENV=production: production schemas come from Alembic migrations."""

    demo_login_enabled: bool = False
    """Development preview only: `GET /api/v1/auth/demo` signs the visitor in as one shared demo
    athlete, so the app can be tried before real accounts are set up. Anyone who can reach the
    server becomes that athlete. Refused when APP_ENV is a deployed environment; the route does
    not exist while this is false."""

    anthropic_api_key: SecretStr | None = None
    anthropic_workspace_id: str | None = None
    """The workspace an organisation-level API key works in (`wrkspc_...`, from the Anthropic
    Console). Sent as the `anthropic-workspace-id` header; leave empty for a key that is already
    scoped to one workspace. Not a secret."""
    parser_model: str = "claude-haiku-4-5-20251001"
    parser_fallback_model: str = "claude-sonnet-5"
    llm_provider: Literal["anthropic", "stub"] = "anthropic"
    parser_timeout_seconds: float = 30.0

    # --- AI load estimator (ADR 0003, docs/LOAD_MODEL.md section 14) ---
    ai_estimate_policy: Literal["off", "unmatched", "always"] = "off"
    """`off` (default, D9): no estimator call is ever made and estimates are what the table
    gives. `unmatched` (D2): activities the knowledge base does not know get an AI estimate in
    the background. `always` (owner decision of 2026-12-04): every logged activity with a stated
    quantity is also sent to the estimator; an activity the table knows keeps the table's dose
    and may move each level by at most one from the table, and falls back to the table alone
    when the estimate fails."""
    estimator_model: str = "claude-sonnet-5-5"
    """One model for every estimate (D5); part of the stored profile key."""
    estimator_effort: Literal["low", "medium", "high"] = "medium"
    """`output_config.effort` of the estimator call; part of the stored profile key."""
    estimator_samples: Annotated[int, Field(ge=1, le=9)] = 3
    """Samples per estimate; the median level per cell is used (D5)."""
    estimator_extra_samples: Annotated[int, Field(ge=0, le=6)] = 2
    """Further samples when any cell differs by two levels or more between samples (D5)."""
    estimator_timeout_seconds: Annotated[float, Field(gt=0)] = 60.0
    """Timeout of one estimator call (one sample)."""
    estimator_max_output_tokens: Annotated[int, Field(ge=1024)] = 16000
    estimator_daily_call_cap: Annotated[int, Field(ge=0)] = 60
    """Estimator provider calls per athlete per UTC day (each sample is one call). An estimate
    is scheduled only while the calls made today plus the calls it may need
    (`estimator_samples` + `estimator_extra_samples`) fit under the cap; stored profiles never
    count. 0 schedules nothing."""
    estimator_pending_timeout_seconds: Annotated[float, Field(gt=0)] = 900.0
    """A scheduled estimate still pending after this long (the worker died) may be scheduled
    again by the next session write or Recompute."""
    estimator_retry_after_seconds: Annotated[float, Field(ge=0)] = 3600.0
    """How long a failed estimate (provider or check failure) waits before a later session
    write or Recompute may schedule it again."""
    estimator_stub_profile: bool = False
    """Only with `LLM_PROVIDER=stub`: return a fixed, deterministic test profile instead of
    `cannot_estimate`, so the flow can be exercised locally without a provider. Refused in
    production."""
    cors_origins: list[str] = ["http://localhost:3000"]
    parse_run_retention_days: Annotated[int, Field(ge=1)] = 30
    """Age in days after which the daily job (`python -m app.jobs.daily`, or
    `python -m app.jobs.scrub_parse_runs` alone) scrubs the text columns of a `parse_runs` row
    that no saved session references (docs/DATA_MODEL.md "Retention windows"). Rows linked to a
    session are scrubbed when that session is deleted instead."""
    waitlist_retention_days: Annotated[int, Field(ge=1)] = 180
    """Age in days after which the daily job deletes a `waitlist_signups` row (launch final L4,
    docs/DATA_MODEL.md "Retention windows")."""
    jobs_daily_hour_utc: Annotated[int, Field(ge=0, le=23)] = 3
    """UTC hour at which `python -m app.jobs.scheduler` starts the daily job
    (`app.jobs.daily`: retention and cleanup, docs/ARCHITECTURE.md "Scheduled jobs")."""

    jwt_secret: SecretStr = DEV_JWT_SECRET
    jwt_expire_minutes: int = 10080  # 7 days
    cookie_name: str = "athleteos_access"
    cookie_secure: bool = True
    rate_limit_pepper: SecretStr | None = None
    """Key of the HMAC that turns a rate-limit key (email, IP address, id) into the stored
    `rate_limit_events.bucket`, so no raw identifier is stored. Unset (or empty): derived from
    `JWT_SECRET`. Changing it (or JWT_SECRET while it is unset) restarts every limiter's
    count (docs/API.md "Rate limits")."""
    rate_limit_pool_size: Annotated[int, Field(ge=1)] = 5
    rate_limit_max_overflow: Annotated[int, Field(ge=0)] = 5
    rate_limit_pool_timeout_seconds: Annotated[float, Field(gt=0)] = 5.0
    """The rate limiter's own Postgres pool, separate from the request pool, one per process
    (`app.core.rate_limit.limiter_engine`). When no limiter connection frees up within the
    timeout the limited request is refused with `503 rate_limit_unavailable` (fail closed;
    docs/DEPLOYMENT.md "Database connections")."""
    login_rate_limit_attempts: Annotated[int, Field(ge=1)] = 10
    login_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 900
    """Failed logins (and failed account-deletion passwords) per email, plus per client IP when
    it is known, within the window. Every limiter below is database-backed and shared by every
    process (`app.core.rate_limit`)."""
    signup_ip_rate_limit_attempts: Annotated[int, Field(ge=1)] = 10
    signup_ip_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/auth/signup` requests that pass body validation per client IP (when it is
    known) within the window, any outcome."""
    signup_email_rate_limit_attempts: Annotated[int, Field(ge=1)] = 3
    signup_email_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/auth/signup` requests per email within the window, any outcome."""
    parse_rate_limit_per_hour: Annotated[int, Field(ge=1)] = 60
    parse_rate_limit_per_day: Annotated[int, Field(ge=1)] = 300
    """`POST /api/v1/sessions/parse` requests per athlete in any rolling hour / rolling 24 hours
    (the LLM-cost surface), any outcome."""
    narrative_daily_limit: Annotated[int, Field(ge=1)] = 20
    """Weekly-report narrative model calls per athlete per UTC day (first narratives, automatic
    rewrites and manual regenerations together); cached narratives never count."""
    waitlist_rate_limit_attempts: Annotated[int, Field(ge=1)] = 5
    waitlist_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/waitlist` requests that pass body validation (not only failures) allowed
    per email, plus per client IP when it is known, within the window (docs/API.md "Waitlist")."""
    guardian_redeem_rate_limit_attempts: Annotated[int, Field(ge=1)] = 10
    guardian_redeem_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/guardian/redeem` attempts (any outcome) allowed per user, plus per client IP
    when it is known, within the window (docs/API.md "POST /guardian/redeem")."""
    export_rate_limit_attempts: Annotated[int, Field(ge=1)] = 5
    export_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`GET /api/v1/account/export` requests (any format, any outcome past authentication)
    allowed per user within the window (docs/API.md "Account")."""
    import_max_upload_bytes: Annotated[int, Field(ge=1)] = 512 * 1024 * 1024
    """`POST /api/v1/imports/apple-health`: the largest upload accepted (the multipart body is
    streamed to a temporary file and cut off with a 413 above this)."""
    import_max_uncompressed_bytes: Annotated[int, Field(ge=1)] = 4 * 1024 * 1024 * 1024
    """Zip uploads: the most bytes read from the export.xml member (zip-bomb guard)."""
    import_max_zip_members: Annotated[int, Field(ge=1)] = 200_000
    """Zip uploads: archives with more members than this are refused (zip-bomb guard)."""
    import_max_age_days: Annotated[int, Field(ge=1)] = 180
    """Data minimisation: imported workouts and recovery values older than this are skipped."""
    import_tmp_dir: str | None = None
    """Directory for the upload's temporary file (deleted right after parsing); None = the
    system temporary directory."""
    import_rate_limit_attempts: Annotated[int, Field(ge=1)] = 5
    import_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """Apple Health file imports per user within the window."""
    batch_import_rate_limit_attempts: Annotated[int, Field(ge=1)] = 60
    batch_import_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """Companion-app batch imports per user within the window."""
    coach_qa_daily_limit: Annotated[int, Field(ge=1)] = 20
    """Ask Zamor questions per athlete per UTC day that reach the model (redirects to the
    fixed safety texts are always answered and not counted)."""
    # --- provider integrations (docs/INTEGRATIONS.md "Configuration") ------------------------
    public_base_url: str = "http://localhost:3000"
    """The app's public origin (scheme and host, no path). OAuth `redirect_uri`s are built from
    it: `{PUBLIC_BASE_URL}/api/v1/connections/{provider}/callback`."""
    provider_token_key: SecretStr | None = None
    """Fernet key(s) that encrypt provider tokens at rest: one key, or several comma-separated
    (the first encrypts, all decrypt: rotation). Required in deployed environments when a
    provider is enabled; development and test without it use an ephemeral per-process key."""
    whoop_client_id: str | None = None
    whoop_client_secret: SecretStr | None = None
    """WHOOP is enabled only when both are set (or `INTEGRATIONS_FAKE`). The secret also signs
    WHOOP webhooks."""
    whoop_scopes: str = "offline read:recovery read:sleep read:workout read:profile"
    whoop_authorize_url: str = "https://api.prod.whoop.com/oauth/oauth2/auth"
    whoop_token_url: str = "https://api.prod.whoop.com/oauth/oauth2/token"
    whoop_api_base_url: str = "https://api.prod.whoop.com/developer"
    garmin_client_id: str | None = None
    garmin_client_secret: SecretStr | None = None
    garmin_webhook_path_secret: SecretStr | None = None
    """Garmin is enabled only when all three are set (or `INTEGRATIONS_FAKE`). Push / ping
    notifications are accepted only on `/api/v1/webhooks/garmin/{GARMIN_WEBHOOK_PATH_SECRET}`
    (at least 32 characters in deployed environments; docs/INTEGRATIONS.md section 12)."""
    garmin_authorize_url: str = "https://connect.garmin.com/oauth2Confirm"
    garmin_token_url: str = "https://diauth.garmin.com/di-oauth2-service/oauth/token"
    garmin_api_base_url: str = "https://apis.garmin.com"
    """Also the only host ping `callbackURL`s may point to (https, exact host)."""
    garmin_required_permissions: str = "ACTIVITY_EXPORT,HEALTH_EXPORT"
    """Comma-separated Garmin user permissions without which the connection stops importing
    (`error` / `permissions_missing`) until the athlete grants them again in Garmin Connect
    (restored without a reconnect) or reconnects."""
    integration_http_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10.0
    integration_backfill_days: Annotated[int, Field(ge=1, le=180)] = 30
    integration_max_pages: Annotated[int, Field(ge=1, le=200)] = 20
    integration_request_budget_seconds: Annotated[float, Field(gt=0, le=150)] = 60.0
    """Total time a WHOOP fetch may spend inside a request (connect backfill, manual sync),
    retries and `Retry-After` waits included. When it runs out, what was fetched is stored, the
    response says `complete: false` and the daily job fetches the rest. Kept well below the
    proxy's 3 minute timeout (docs/INTEGRATIONS.md section 6)."""
    connection_start_rate_limit_attempts: Annotated[int, Field(ge=1)] = 10
    connection_start_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/connections/{provider}/start` per user within the window."""
    connection_sync_rate_limit_attempts: Annotated[int, Field(ge=1)] = 6
    connection_sync_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/connections/{provider}/sync` per user within the window."""
    integrations_fake: bool = False
    """Development / e2e only: WHOOP is served by the in-process fake provider
    (`app.integrations.fake_whoop`) with a local consent page. Refused unless APP_ENV is
    `development` or `test`."""

    # --- email (docs/DEPLOYMENT.md "Email", app.core.email) -------------------------------------
    email_backend: Literal["console", "smtp", "memory"] = "console"
    """`smtp` sends through SMTP_HOST; `console` (development, staging smoke test) only logs the
    template name and a hashed recipient, never the link; `memory` keeps messages in the process
    (tests only). Production requires `smtp`; `memory` is refused outside development and test."""
    smtp_host: str | None = None
    smtp_port: Annotated[int, Field(ge=1, le=65535)] = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    """Upgrade the connection with STARTTLS (port 587). Mutually exclusive with `SMTP_SSL`."""
    smtp_ssl: bool = False
    """Implicit TLS from the first byte (port 465). Mutually exclusive with `SMTP_STARTTLS`."""
    smtp_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10.0
    email_from: str | None = None
    """The From header, e.g. `Zamor <no-reply@zamor.example>`. Required with `smtp`."""
    email_reply_to: str | None = None
    """Optional Reply-To header (a monitored support address)."""
    resend_verification_rate_limit_attempts: Annotated[int, Field(ge=1)] = 3
    resend_verification_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/auth/resend-verification` per user within the window."""
    password_reset_email_rate_limit_attempts: Annotated[int, Field(ge=1)] = 3
    password_reset_ip_rate_limit_attempts: Annotated[int, Field(ge=1)] = 10
    password_reset_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/auth/password-reset/request` per email (keyed hash) and per client IP (when
    known) within the window, any outcome, whether or not the account exists."""
    change_email_rate_limit_attempts: Annotated[int, Field(ge=1)] = 3
    change_email_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`POST /api/v1/auth/change-email` requests that send a link, per user within the window
    (the password check itself is limited like a login)."""
    password_reset_min_response_seconds: Annotated[float, Field(ge=0, le=5)] = 0.4
    """`POST /auth/password-reset/request` never answers faster than this, whether or not the
    account exists (best-effort timing neutrality; the email is sent after the response)."""
    profile_rate_limit_attempts: Annotated[int, Field(ge=1)] = 30
    profile_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 3600
    """`PATCH /api/v1/auth/profile` per user within the window, any outcome (final review: bounds
    probing of the display-name filter)."""
    grant_create_rate_limit_attempts: Annotated[int, Field(ge=1)] = 20
    grant_create_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 86_400
    """`POST /api/v1/sharing/grants` per owner within the window, any outcome (launch final L3:
    limits invitation spam and probing)."""
    grant_create_min_response_seconds: Annotated[float, Field(ge=0, le=5)] = 0.3
    """`POST /api/v1/sharing/grants` never answers a created grant faster than this, whether or
    not the email belongs to an account (best-effort timing neutrality; any invitation email is
    sent after the response)."""

    # --- organizations and teams (Phase 7b, docs/API.md "Organizations and teams") ------------
    membership_invite_rate_limit_attempts: Annotated[int, Field(ge=1)] = 50
    membership_invite_rate_limit_window_seconds: Annotated[int, Field(ge=1)] = 86_400
    """`POST /api/v1/teams/{id}/invitations` per inviting user within the window, any outcome
    (limits invitation spam and probing, like grant invitations). Every created invitation is
    also held to `grant_create_min_response_seconds`."""

    # --- signup switch (docs/API.md "`POST /auth/signup`", docs/DEPLOYMENT.md) ------------------
    signups_open: bool = True
    """`SIGNUPS_OPEN`. When false, `POST /api/v1/auth/signup` answers `403 signups_closed`
    before anything else (nothing stored, nothing counted) and `GET /api/v1/legal` says
    `signups_open: false`, so the signup page shows a notice with the waitlist instead of the
    form. Existing accounts, login and the waitlist are not affected. Production sets it to
    false until the owner has the counsel and safeguarding reviews on record
    (docs/LAUNCH_CHECKLIST.md)."""

    # --- records (Phase 7b, docs/API.md "Records (Phase 7b)") -----------------------------------
    clinical_notes_enabled: bool = False
    """`CLINICAL_NOTES_ENABLED`. When false (the default), creating, revising or approving a
    `clinical_note` record answers `404 not_found` and `GET /records/capabilities` tells the
    client to hide the clinical-note editor; existing clinical notes stay readable to their
    subject athlete and author. Restriction summaries are not gated by it. It stays false in
    production until counsel and the security review have signed off on storing clinical notes
    (docs/ROADMAP.md "Phase 7b", the launch checklist)."""

    # --- legal documents (docs/DEPLOYMENT.md "Legal documents", app.core.legal) ----------------
    legal_dir: str | None = None
    """Directory holding `privacy.md` and `terms.md`. Unset: the repository's top-level `legal/`
    directory. Production refuses to start while either file still contains the template marker
    or is missing."""

    trusted_proxy_ips: Annotated[list[str], NoDecode] = []
    """Peer addresses whose `X-Forwarded-For` header is believed. List a peer only if an
    appending reverse proxy fronts it; the Next.js rewrite alone passes the header through
    unchanged (docs/API.md "Trusted proxies"). `TRUSTED_PROXY_IPS` is comma-separated
    ("127.0.0.1, ::1") or a JSON list; empty means the peer address itself is the client and
    the header is ignored.
    See `app.api.deps.get_client_ip` and docs/API.md "POST /auth/login"."""

    @field_validator("ai_estimate_policy", mode="before")
    @classmethod
    def _normalise_policy(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("anthropic_api_key", "anthropic_workspace_id", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @field_validator("rate_limit_pepper", mode="before")
    @classmethod
    def _empty_pepper_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @field_validator(
        "provider_token_key",
        "smtp_password",
        "whoop_client_secret",
        "garmin_client_secret",
        "garmin_webhook_path_secret",
        mode="before",
    )
    @classmethod
    def _empty_secret_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @field_validator("public_base_url", mode="after")
    @classmethod
    def _origin_without_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator(
        "whoop_client_id",
        "garmin_client_id",
        "smtp_host",
        "smtp_username",
        "email_from",
        "email_reply_to",
        "legal_dir",
        mode="before",
    )
    @classmethod
    def _empty_client_id_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @property
    def whoop_enabled(self) -> bool:
        """WHOOP credentials are configured, or the fake provider serves it (docs/INTEGRATIONS.md
        section 1)."""
        return self.integrations_fake or (
            self.whoop_client_id is not None and self.whoop_client_secret is not None
        )

    @property
    def garmin_enabled(self) -> bool:
        """Garmin client credentials and the webhook path secret are configured, or the fake
        provider serves it (docs/INTEGRATIONS.md section 12)."""
        return self.integrations_fake or (
            self.garmin_client_id is not None
            and self.garmin_client_secret is not None
            and self.garmin_webhook_path_secret is not None
        )

    @property
    def any_provider_enabled(self) -> bool:
        return self.whoop_enabled or self.garmin_enabled

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def _empty_secret_is_default(cls, value: object) -> object:
        """An empty JWT_SECRET env value counts as "missing" (falls back to the dev default)."""
        return DEV_JWT_SECRET if value in ("", None) else value

    @field_validator("trusted_proxy_ips", mode="before")
    @classmethod
    def _parse_trusted_proxy_ips(cls, value: object) -> object:
        """Accept a comma-separated string or a JSON list; strip whitespace, drop empties.

        A string that is valid JSON but not a list (`"10.0.0.1"`, `{"proxy": ...}`, `42`) is
        rejected rather than silently treated as one address. Addresses themselves never parse as
        JSON (`127.0.0.1` and `::1` are not JSON), so they take the comma-separated path.
        """
        if value is None:
            return []
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                if text.startswith("["):
                    raise  # meant as a JSON list but malformed: fail loudly, as before
                return [part.strip() for part in text.split(",") if part.strip()]
            if not isinstance(value, list):
                raise ValueError(
                    "TRUSTED_PROXY_IPS must be a comma-separated string or a JSON list"
                )
        if isinstance(value, list | tuple | set | frozenset):
            return [str(item).strip() for item in value if str(item).strip()]
        return value

    def _integration_problems(self) -> list[str]:
        """Provider-integration settings that are unsafe in this environment (names only, never
        values). docs/INTEGRATIONS.md "Configuration"."""
        env = self.app_env
        problems: list[str] = []
        if self.integrations_fake and env not in ("development", "test"):
            problems.append(f"INTEGRATIONS_FAKE must be false when APP_ENV={env}")
        key = self.provider_token_key.get_secret_value() if self.provider_token_key else None
        if key is not None and PLACEHOLDER_MARKER in key:
            problems.append(
                f"PROVIDER_TOKEN_KEY must not be a placeholder value when APP_ENV={env}"
            )
        elif key is not None and not _valid_fernet_keys(key):
            problems.append(
                "PROVIDER_TOKEN_KEY must be one or more comma-separated Fernet keys "
                "(urlsafe base64 of 32 bytes)"
            )
        if env in DEPLOYED_ENVS:
            problems.extend(self._garmin_problems(env))
        if env not in DEPLOYED_ENVS or not self.any_provider_enabled:
            return problems
        if key is None:
            problems.append(
                f"PROVIDER_TOKEN_KEY must be set when APP_ENV={env} and a provider is enabled"
            )
        secret = self.whoop_client_secret
        if secret is not None and PLACEHOLDER_MARKER in secret.get_secret_value():
            problems.append(
                f"WHOOP_CLIENT_SECRET must not be a placeholder value when APP_ENV={env}"
            )
        if self.whoop_client_id is not None and PLACEHOLDER_MARKER in self.whoop_client_id:
            problems.append(f"WHOOP_CLIENT_ID must not be a placeholder value when APP_ENV={env}")
        if self.whoop_enabled:
            for name, url in (
                ("WHOOP_AUTHORIZE_URL", self.whoop_authorize_url),
                ("WHOOP_TOKEN_URL", self.whoop_token_url),
                ("WHOOP_API_BASE_URL", self.whoop_api_base_url),
            ):
                if not url.startswith("https://"):
                    problems.append(f"{name} must be an https URL when APP_ENV={env}")
        if not self.public_base_url.startswith("https://") or (
            PLACEHOLDER_MARKER in self.public_base_url
        ):
            problems.append(
                f"PUBLIC_BASE_URL must be the public https origin when APP_ENV={env} and a "
                "provider is enabled"
            )
        return problems

    def _email_problems(self) -> list[str]:
        """Email settings that are unsafe in this environment (names only, never values).
        docs/DEPLOYMENT.md "Email"."""
        env = self.app_env
        problems: list[str] = []
        if self.email_backend == "memory" and env not in ("development", "test"):
            problems.append(f"EMAIL_BACKEND=memory is not allowed when APP_ENV={env}")
        if self.smtp_starttls and self.smtp_ssl:
            problems.append("SMTP_STARTTLS and SMTP_SSL cannot both be true")
        if self.smtp_username is not None and self.smtp_password is None:
            problems.append("SMTP_PASSWORD must be set when SMTP_USERNAME is set")
        if env == "production" and self.email_backend != "smtp":
            problems.append("EMAIL_BACKEND must be smtp when APP_ENV=production")
        if self.email_backend != "smtp":
            return problems
        if self.smtp_host is None:
            problems.append("SMTP_HOST must be set when EMAIL_BACKEND=smtp")
        if self.email_from is None:
            problems.append("EMAIL_FROM must be set when EMAIL_BACKEND=smtp")
        if env in DEPLOYED_ENVS:
            if not (self.smtp_starttls or self.smtp_ssl):
                problems.append(
                    f"SMTP_STARTTLS or SMTP_SSL must be true when APP_ENV={env} (no plain-text "
                    "SMTP)"
                )
            password = self.smtp_password.get_secret_value() if self.smtp_password else None
            for name, value in (
                ("SMTP_HOST", self.smtp_host),
                ("SMTP_USERNAME", self.smtp_username),
                ("SMTP_PASSWORD", password),
                ("EMAIL_FROM", self.email_from),
                ("EMAIL_REPLY_TO", self.email_reply_to),
            ):
                if value is not None and PLACEHOLDER_MARKER in value:
                    problems.append(f"{name} must not be a placeholder value when APP_ENV={env}")
        return problems

    def _garmin_problems(self, env: str) -> list[str]:
        problems: list[str] = []
        secret = self.garmin_client_secret
        if secret is not None and PLACEHOLDER_MARKER in secret.get_secret_value():
            problems.append(
                f"GARMIN_CLIENT_SECRET must not be a placeholder value when APP_ENV={env}"
            )
        if self.garmin_client_id is not None and PLACEHOLDER_MARKER in self.garmin_client_id:
            problems.append(f"GARMIN_CLIENT_ID must not be a placeholder value when APP_ENV={env}")
        configured = self.garmin_client_id is not None or secret is not None
        path_secret = self.garmin_webhook_path_secret
        if configured and path_secret is None:
            problems.append(
                f"GARMIN_WEBHOOK_PATH_SECRET must be set when APP_ENV={env} and Garmin "
                "credentials are configured"
            )
        elif path_secret is not None and (
            PLACEHOLDER_MARKER in path_secret.get_secret_value()
            or len(path_secret.get_secret_value()) < MIN_GARMIN_PATH_SECRET_LENGTH
            or not _URL_SAFE.fullmatch(path_secret.get_secret_value())
        ):
            problems.append(
                f"GARMIN_WEBHOOK_PATH_SECRET must be at least {MIN_GARMIN_PATH_SECRET_LENGTH} "
                f"URL-safe characters (not a placeholder) when APP_ENV={env}"
            )
        for name, url in (
            ("GARMIN_AUTHORIZE_URL", self.garmin_authorize_url),
            ("GARMIN_TOKEN_URL", self.garmin_token_url),
            ("GARMIN_API_BASE_URL", self.garmin_api_base_url),
        ):
            if self.garmin_enabled and not url.startswith("https://"):
                problems.append(f"{name} must be an https URL when APP_ENV={env}")
        return problems

    @model_validator(mode="after")
    def _deployed_settings_are_safe(self) -> Self:
        """Refuse to start a deployed environment (`DEPLOYED_ENVS`) with unsafe settings.

        Every problem is reported at once so an operator fixes the env file in one pass. Values
        are never echoed (only setting names). docs/DEPLOYMENT.md "Configuration".
        """
        problems: list[str] = []
        problems.extend(self._integration_problems())
        problems.extend(self._email_problems())
        if self.app_env not in DEPLOYED_ENVS:
            if problems:
                raise ValueError("; ".join(problems))
            return self
        env = self.app_env
        secret = self.jwt_secret.get_secret_value()
        if not secret or secret == DEV_JWT_SECRET.get_secret_value():
            problems.append(f"JWT_SECRET must be set to a non-default value when APP_ENV={env}")
        elif len(secret.encode()) < MIN_JWT_SECRET_LENGTH:
            problems.append(
                f"JWT_SECRET must be at least {MIN_JWT_SECRET_LENGTH} bytes when APP_ENV={env}"
            )
        elif PLACEHOLDER_MARKER in secret:
            problems.append(f"JWT_SECRET must not be a placeholder value when APP_ENV={env}")
        pepper = (
            self.rate_limit_pepper.get_secret_value()
            if self.rate_limit_pepper is not None
            else None
        )
        if pepper is None:
            if env == "production":
                problems.append("RATE_LIMIT_PEPPER must be set when APP_ENV=production")
        elif PLACEHOLDER_MARKER in pepper:
            problems.append(f"RATE_LIMIT_PEPPER must not be a placeholder value when APP_ENV={env}")
        elif len(pepper.encode()) < MIN_RATE_LIMIT_PEPPER_LENGTH:
            problems.append(
                f"RATE_LIMIT_PEPPER must be at least {MIN_RATE_LIMIT_PEPPER_LENGTH} bytes "
                f"when APP_ENV={env}"
            )
        elif pepper == secret:
            problems.append(f"RATE_LIMIT_PEPPER must differ from JWT_SECRET when APP_ENV={env}")
        if (
            self.anthropic_api_key is not None
            and PLACEHOLDER_MARKER in self.anthropic_api_key.get_secret_value()
        ):
            problems.append(f"ANTHROPIC_API_KEY must not be a placeholder value when APP_ENV={env}")
        if self.db_auto_create:
            problems.append(
                f"DB_AUTO_CREATE must be false when APP_ENV={env}; use Alembic migrations"
            )
        if self.demo_login_enabled:
            problems.append(f"DEMO_LOGIN_ENABLED must be false when APP_ENV={env}")
        if self.estimator_stub_profile and env == "production":
            problems.append("ESTIMATOR_STUB_PROFILE must be false when APP_ENV=production")
        if not self.cookie_secure:
            problems.append(f"COOKIE_SECURE must be true when APP_ENV={env}")
        if any(origin.strip() == "*" for origin in self.cors_origins):
            problems.append(f"CORS_ORIGINS must not contain '*' when APP_ENV={env}")
        if not self.trusted_proxy_ips:
            problems.append(
                f"TRUSTED_PROXY_IPS must list the reverse proxy's address when APP_ENV={env}; "
                "otherwise every per-IP rate limit is one bucket shared by all clients"
            )
        if not self.database_url.startswith("postgresql"):
            problems.append(f"DATABASE_URL must be a PostgreSQL URL when APP_ENV={env}")
        if env == "production" and (
            not self.public_base_url.startswith("https://")
            or PLACEHOLDER_MARKER in self.public_base_url
        ):
            # Email links (verification, password reset, email change) are built from it.
            problems.append(
                "PUBLIC_BASE_URL must be the public https origin when APP_ENV=production"
            )
        if env == "production":
            if self.llm_provider == "stub":
                problems.append("LLM_PROVIDER=stub is not allowed when APP_ENV=production")
            elif self.anthropic_api_key is None:
                problems.append(
                    "ANTHROPIC_API_KEY must be set when APP_ENV=production and "
                    "LLM_PROVIDER=anthropic"
                )
        if problems:
            raise ValueError("; ".join(problems))
        return self


def _valid_fernet_keys(value: str) -> bool:
    """Every comma-separated part is a urlsafe-base64 32-byte key (what `Fernet` accepts)."""
    parts = [part.strip() for part in value.split(",")]
    if not parts or any(not part for part in parts):
        return False
    for part in parts:
        try:
            raw = base64.urlsafe_b64decode(part.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            return False
        if len(raw) != 32:
            return False
    return True


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
