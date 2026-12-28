"""Business errors: `{"detail": {"code": ..., "message": ...}}` exactly as in docs/API.md.

Clients switch on `code`; `message` may be shown verbatim (safety-reviewed copy).

Request validation errors (`422`) are `{"detail": [{loc, msg, type}, ...]}` and nothing else per
entry: FastAPI's default handler also echoes `input` (the submitted value, e.g. a password or an
athlete's text) and `ctx`; ours never does, and never logs the request body.
"""

import math
from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from app.schemas.auth import ErrorDetail


class ErrorResponse(BaseModel):
    """OpenAPI documentation model for business-error responses."""

    model_config = ConfigDict(extra="forbid")

    detail: ErrorDetail


class ApiError(HTTPException):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code,
            detail={"code": code, "message": message},
            headers=headers,
        )
        self.code = code
        self.message = message


NOT_AUTHENTICATED = "not_authenticated"
INVALID_CREDENTIALS = "invalid_credentials"
RATE_LIMITED = "rate_limited"
EMAIL_TAKEN = "email_taken"
SIGNUP_UNDER_13 = "signup_under_13"
SIGNUPS_CLOSED = "signups_closed"
NOT_FOUND = "not_found"
PARSER_UNAVAILABLE = "parser_unavailable"
PARSE_RUN_NOT_FOUND = "parse_run_not_found"
PARSE_RUN_ALREADY_USED = "parse_run_already_used"
PARSE_RUN_FAILED = "parse_run_failed"
INVALID_ACTIVITY = "invalid_activity"
WRONG_PASSWORD = "wrong_password"
AGE_CONFIRMATION_REQUIRED = "age_confirmation_required"
UNKNOWN_ACTIVITY = "unknown_activity"
UNKNOWN_REGION = "unknown_region"
UNKNOWN_AREA = "unknown_area"
INVALID_PHRASE = "invalid_phrase"
RESERVED_PHRASE = "reserved_phrase"
DATE_IN_FUTURE = "date_in_future"
INVALID_RANGE = "invalid_range"
REGENERATE_LIMIT = "regenerate_limit"
TOO_MANY_MATCHES = "too_many_matches"
INVALID_MATCH = "invalid_match"
GRANTEE_NOT_ELIGIBLE = "grantee_not_eligible"
INVALID_GRANT_PERIOD = "invalid_grant_period"
GRANT_EXISTS = "grant_exists"
INVITATION_CHANGED = "invitation_changed"
INVALID_GRANT_STATE = "invalid_grant_state"
GUARDIAN_NOT_APPLICABLE = "guardian_not_applicable"
GUARDIAN_MUST_BE_ADULT = "guardian_must_be_adult"
GUARDIAN_LINK_EXISTS = "guardian_link_exists"
INVALID_LINK_STATE = "invalid_link_state"
GUARDIAN_LIMIT = "guardian_limit"
INVALID_PLAN_STATE = "invalid_plan_state"
INVALID_PLAN = "invalid_plan"
FAMILY_NOT_APPLICABLE = "family_not_applicable"
INVALID_IMPORT = "invalid_import"
IMPORT_TOO_LARGE = "import_too_large"
IMPORT_FAILED = "import_failed"
UNSUPPORTED_IMPORT_FILE = "unsupported_import_file"
INVALID_WORKOUT_STATE = "invalid_workout_state"
SESSION_ALREADY_LINKED = "session_already_linked"
INVALID_WORKOUT = "invalid_workout"
COACH_QA_NOT_ENABLED = "coach_qa_not_enabled"
COACH_QA_LIMIT = "coach_qa_limit"
COACH_QA_UNAVAILABLE = "coach_qa_unavailable"
RATE_LIMIT_UNAVAILABLE = "rate_limit_unavailable"
PROVIDER_DISABLED = "provider_disabled"
NOT_CONNECTED = "not_connected"
RECONNECT_REQUIRED = "reconnect_required"
PROVIDER_UNAVAILABLE = "provider_unavailable"
INVALID_SIGNATURE = "invalid_signature"
PAYLOAD_TOO_LARGE = "payload_too_large"
INVALID_WEBHOOK = "invalid_webhook"
EMAIL_NOT_VERIFIED = "email_not_verified"
INVALID_TOKEN = "invalid_token"
EMAIL_UNAVAILABLE = "email_unavailable"
DISPLAY_NAME_NOT_ALLOWED = "display_name_not_allowed"
LEGAL_NOT_ACCEPTED = "legal_not_accepted"
EMAIL_UNCHANGED = "email_unchanged"
SPORTS_CONFLICT = "sports_conflict"
ADULTS_ONLY = "adults_only"
CATEGORY_NOT_ALLOWED_FOR_ROLE = "category_not_allowed_for_role"
TEAM_MEMBERSHIP_REQUIRED = "team_membership_required"
NAME_NOT_ALLOWED = "name_not_allowed"
MEMBERSHIP_EXISTS = "membership_exists"
INVALID_MEMBERSHIP_STATE = "invalid_membership_state"
LAST_ORG_ADMIN = "last_org_admin"
TEAM_ARCHIVED = "team_archived"
INVALID_RECORD_STATE = "invalid_record_state"
RECORD_VERSION_CONFLICT = "record_version_conflict"
RECORD_TYPE_MISMATCH = "record_type_mismatch"
INVALID_EVENT_TIME = "invalid_event_time"
INVALID_RECIPIENTS = "invalid_recipients"
INVALID_SUMMARY_PERIOD = "invalid_summary_period"
SHARE_CONFIRMATION_REQUIRED = "share_confirmation_required"
SUMMARY_CHANGED = "summary_changed"


def not_authenticated() -> ApiError:
    return ApiError(401, NOT_AUTHENTICATED, "Please log in to continue.")


def invalid_credentials() -> ApiError:
    return ApiError(401, INVALID_CREDENTIALS, "Email or password is incorrect.")


def rate_limited(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many login attempts. Please try again in a few minutes.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def waitlist_rate_limited(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many requests. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def signup_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /auth/signup` beyond the per-email or per-IP signups of the window."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many sign-up attempts. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def about(seconds: int) -> str:
    """A rounded, plain-language wait ("about 5 minutes", "about 3 hours")."""
    minutes = max(1, math.ceil(seconds / 60))
    if minutes == 1:
        return "about a minute"
    if minutes < 90:
        return f"about {minutes} minutes"
    return f"about {max(2, round(seconds / 3600))} hours"


def parse_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /sessions/parse` beyond the athlete's hourly or daily parses. One neutral wording
    for both windows; only the wait differs."""
    wait = max(1, int(retry_after_seconds))
    return ApiError(
        429,
        RATE_LIMITED,
        f"You've reached the limit for reading sessions for now. Try again in {about(wait)}.",
        headers={"Retry-After": str(wait)},
    )


def rate_limit_unavailable(retry_after_seconds: int) -> ApiError:
    """A rate-limited request whose limiter could not get a database connection in time
    (`app.core.rate_limit.RateLimitUnavailableError`). Fail closed: the request is refused."""
    return ApiError(
        503,
        RATE_LIMIT_UNAVAILABLE,
        "We're busy right now. Please try again in a few seconds.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


async def rate_limit_unavailable_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Exception handler for `RateLimitUnavailableError` (registered in `create_app`)."""
    retry_after = int(getattr(exc, "retry_after_seconds", 5))
    error = rate_limit_unavailable(retry_after)
    return JSONResponse(
        status_code=error.status_code, content={"detail": error.detail}, headers=error.headers
    )


def email_taken() -> ApiError:
    return ApiError(409, EMAIL_TAKEN, "An account with this email already exists.")


def signups_closed() -> ApiError:
    """`POST /auth/signup` while `SIGNUPS_OPEN` is false. The same answer for every request."""
    return ApiError(
        403,
        SIGNUPS_CLOSED,
        "Zamor isn't open for new accounts yet. You can join the waitlist on the home page.",
    )


def signup_under_13() -> ApiError:
    return ApiError(
        403,
        SIGNUP_UNDER_13,
        "AthleteOS isn't available for athletes under 13 yet. "
        "We're building a guardian-approved way to join.",
    )


def not_found() -> ApiError:
    return ApiError(404, NOT_FOUND, "Not found.")


def parser_unavailable() -> ApiError:
    return ApiError(
        503,
        PARSER_UNAVAILABLE,
        "The session parser is temporarily unavailable. "
        "Your text was not saved; please try again shortly.",
    )


def parse_run_not_found() -> ApiError:
    return ApiError(404, PARSE_RUN_NOT_FOUND, "Not found.")


def parse_run_already_used() -> ApiError:
    """`POST /sessions` with a `parse_run_id` another session already references (a repeated
    save of the same draft); nothing is stored, so the session is never counted twice."""
    return ApiError(409, PARSE_RUN_ALREADY_USED, "This session has already been saved.")


def parse_run_failed() -> ApiError:
    """`POST /sessions` with the id of a parse run whose `status` is `failure`."""
    return ApiError(
        422,
        PARSE_RUN_FAILED,
        "That text couldn't be read into a session, so it can't be saved from it. "
        "Please try again.",
    )


def invalid_activity(message: str) -> ApiError:
    return ApiError(422, INVALID_ACTIVITY, message)


def wrong_password() -> ApiError:
    return ApiError(400, WRONG_PASSWORD, "Current password is incorrect.")


def age_confirmation_required() -> ApiError:
    """The waitlist's "I'm 13 or older" box was not ticked. A self-declaration gate, not
    verification (docs/SAFETY_AND_LANGUAGE.md "Minors")."""
    return ApiError(
        422, AGE_CONFIRMATION_REQUIRED, "You need to be 13 or older to join the waitlist."
    )


def unknown_activity() -> ApiError:
    """`POST /vocabulary` with a `canonical_id` the knowledge base does not have."""
    return ApiError(
        422, UNKNOWN_ACTIVITY, "That activity isn't in the knowledge base. Pick one from the list."
    )


def unknown_region() -> ApiError:
    """`POST /soreness` with a `region_id` that is not a knowledge-base body region."""
    return ApiError(
        422, UNKNOWN_REGION, "That body region isn't one Zamor knows. Pick one from the body map."
    )


def unknown_area() -> ApiError:
    """A soreness entry or health-problem record with an `area` that is not a body area."""
    return ApiError(
        422, UNKNOWN_AREA, "That body area isn't one Zamor knows. Pick one from the list."
    )


def invalid_phrase() -> ApiError:
    """A vocabulary phrase that is empty once normalised (no letters or digits)."""
    return ApiError(422, INVALID_PHRASE, "The phrase needs at least one letter or number.")


def reserved_phrase() -> ApiError:
    """A vocabulary phrase that the parser treats as a repeat phrase ("the usual")."""
    return ApiError(
        422,
        RESERVED_PHRASE,
        "That phrase is used for repeating a session, so it can't be saved.",
    )


def date_in_future() -> ApiError:
    """A check-in or soreness date after today in the athlete's timezone."""
    return ApiError(422, DATE_IN_FUTURE, "That date hasn't happened yet.")


def invalid_range(max_days: int) -> ApiError:
    """`start` after `end`, or a window longer than `max_days` days."""
    return ApiError(
        422,
        INVALID_RANGE,
        f"The date range must run forwards and cover at most {max_days} days.",
    )


def regenerate_limit(retry_after_seconds: int) -> ApiError:
    """`POST /reports/weekly/regenerate` after the day's regenerations are used up."""
    return ApiError(
        429,
        REGENERATE_LIMIT,
        "You can refresh this summary 3 times a day. Please try again tomorrow.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def too_many_matches(limit: int) -> ApiError:
    """`POST /sessions/{id}/matches` on a session that already holds `limit` matches."""
    return ApiError(422, TOO_MANY_MATCHES, f"A session can hold at most {limit} matches.")


def invalid_match(message: str) -> ApiError:
    """`PATCH /matches/{id}` whose merged match fails `MatchIn` validation."""
    return ApiError(422, INVALID_MATCH, message)


# --- Phase 5 sharing (docs/API.md "Sharing (Phase 5)", "Guardian links") ------------------

_NO_PRESSURE = "Sharing is always your choice; a coach can never require it."


def grantee_is_self() -> ApiError:
    """`POST /sharing/grants` with the caller's own email (compared with the caller's own
    address, so it reveals nothing about other accounts). Launch final L3: every other email
    gets the same `201 pending_acceptance` whether or not it has an account."""
    return ApiError(
        422,
        GRANTEE_NOT_ELIGIBLE,
        "That's your own email. Enter the email of the person you want to share with.",
    )


def guardian_grantee_not_eligible() -> ApiError:
    """A guardian-role grant to someone who is not the caller's active, verified guardian."""
    return ApiError(
        422,
        GRANTEE_NOT_ELIGIBLE,
        "You can share with a guardian once they are linked to your account and the 48-hour "
        f"waiting period is over. {_NO_PRESSURE}",
    )


def invalid_grant_period(max_days: int) -> ApiError:
    return ApiError(
        422,
        INVALID_GRANT_PERIOD,
        f"The end date must be in the future and at most {max_days} days after sharing starts.",
    )


def grant_exists() -> ApiError:
    return ApiError(
        409,
        GRANT_EXISTS,
        "You already share with this person. Edit that sharing instead.",
    )


def invitation_duplicate() -> ApiError:
    """Accepting an invitation from an athlete who already shares with the caller."""
    return ApiError(
        409,
        GRANT_EXISTS,
        "This athlete already shares with you. You can decline this one; they can edit the "
        "sharing you already have.",
    )


def profile_rate_limited(retry_after_seconds: int) -> ApiError:
    """`PATCH /auth/profile` beyond the user's changes of the window (any outcome)."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many profile changes. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def invitation_changed() -> ApiError:
    """`invitation_changed` when a grantee accepts an invitation that the athlete changed after
    the grantee looked at it (role, categories, digest or end date differ)."""
    return ApiError(
        409,
        INVITATION_CHANGED,
        "This invitation has changed since you opened it. Please review it again.",
    )


def grant_create_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /sharing/grants` beyond the owner's attempts of the window (any outcome)."""
    return ApiError(
        429,
        RATE_LIMITED,
        "You've sent a lot of sharing invitations today. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def invalid_grant_state() -> ApiError:
    return ApiError(
        409,
        INVALID_GRANT_STATE,
        "This sharing can't be changed in its current state.",
    )


def grant_changed() -> ApiError:
    """`invalid_grant_state` when a guardian approves a grant that the minor changed after the
    guardian looked at it (categories, digest or end date differ)."""
    return ApiError(
        409,
        INVALID_GRANT_STATE,
        "This sharing has changed since you opened it. Please review it again.",
    )


def self_approval() -> ApiError:
    """`invalid_grant_state` when a guardian tries to approve a grant made to themselves."""
    return ApiError(
        409,
        INVALID_GRANT_STATE,
        "You can't approve sharing with yourself. Another guardian needs to approve it.",
    )


def guardian_not_applicable() -> ApiError:
    return ApiError(
        422,
        GUARDIAN_NOT_APPLICABLE,
        "Guardian links are for athletes under 18.",
    )


def family_not_applicable() -> ApiError:
    """A `family`-role grant from an owner under 18 (a minor shares with a parent through a
    verified guardian link and the `guardian` role instead)."""
    return ApiError(
        422,
        FAMILY_NOT_APPLICABLE,
        "Under 18? Share with a parent or guardian once they are linked to your account.",
    )


def guardian_must_be_adult() -> ApiError:
    return ApiError(
        422,
        GUARDIAN_MUST_BE_ADULT,
        "Only an adult (18 or older) with their own account can be a guardian.",
    )


def guardian_link_exists() -> ApiError:
    return ApiError(409, GUARDIAN_LINK_EXISTS, "You are already linked to this athlete.")


def invalid_link_state() -> ApiError:
    return ApiError(409, INVALID_LINK_STATE, "This link can't be changed in its current state.")


def guardian_redeem_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /guardian/redeem` beyond the per-user or per-IP attempts of the window."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many attempts. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def guardian_limit(max_guardians: int) -> ApiError:
    """`POST /guardian/redeem` for a minor who already has `max_guardians` linked or waiting."""
    return ApiError(
        409,
        GUARDIAN_LIMIT,
        f"This athlete already has {max_guardians} guardians linked or waiting, which is the "
        "most an account can have. The athlete can remove one before another is added.",
    )


# --- Phase 5 planning (docs/API.md "Planning (Phase 5)") ------------------------------------


def invalid_plan_state() -> ApiError:
    """Accepting or declining a planned session that is no longer open."""
    return ApiError(
        409,
        INVALID_PLAN_STATE,
        "This planned session has already been answered or withdrawn.",
    )


def invalid_plan() -> ApiError:
    """An own plan's title the language checker rejects (docs/SAFETY_AND_LANGUAGE.md)."""
    return ApiError(
        422,
        INVALID_PLAN,
        "Please reword the title. Keep it to a short description of the session.",
    )


# --- Phase 6 account export and deletion (docs/API.md "Account") ----------------------------


def export_rate_limited(retry_after_seconds: int) -> ApiError:
    """`GET /account/export` beyond the per-user exports of the window."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many exports. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def account_delete_wrong_password() -> ApiError:
    """`POST /account/delete` with a password that does not match the signed-in account."""
    return ApiError(401, INVALID_CREDENTIALS, "Password is incorrect.")


def account_delete_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /account/delete` while the login limiter's bucket for this account or IP is full."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many attempts. Please try again in a few minutes.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


password_check_rate_limited = account_delete_rate_limited
"""The same answer for every password re-check that shares the login limiter: account
deletion and `POST /auth/change-email`."""


# --- Phase 6 imports, reconciliation, Ask Zamor (docs/API.md "Imports", "Ask Zamor") -------


def invalid_import() -> ApiError:
    """The upload is not a readable Apple Health export (malformed or unsafe XML, no export.xml
    in the zip). Nothing was stored; the message never quotes the file."""
    return ApiError(
        422,
        INVALID_IMPORT,
        "We couldn't read that file as an Apple Health export. Nothing was imported. Export it "
        "again from the Health app and upload the zip or export.xml.",
    )


def import_too_large(max_bytes: int) -> ApiError:
    megabytes = max(1, max_bytes // (1024 * 1024))
    return ApiError(
        413,
        IMPORT_TOO_LARGE,
        f"That file is too large to import (the limit is {megabytes} MB). Nothing was imported.",
    )


def unsupported_import_file() -> ApiError:
    return ApiError(
        415,
        UNSUPPORTED_IMPORT_FILE,
        "Upload the Apple Health export as a .zip file or as export.xml.",
    )


def import_failed() -> ApiError:
    """A background Apple Health import that could not finish (the worker failed or was
    interrupted). Only ever a job's `error_code`, never an HTTP error."""
    return ApiError(
        500,
        IMPORT_FAILED,
        "We couldn't finish importing that file. Please try again; anything already imported "
        "is not added twice.",
    )


def import_rate_limited(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many imports. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def invalid_workout_state() -> ApiError:
    return ApiError(
        409,
        INVALID_WORKOUT_STATE,
        "This workout has already been reviewed. Undo that first to change it.",
    )


def session_already_linked() -> ApiError:
    return ApiError(
        409,
        SESSION_ALREADY_LINKED,
        "That session is already linked to another imported workout.",
    )


def invalid_workout(message: str) -> ApiError:
    return ApiError(422, INVALID_WORKOUT, message)


def coach_qa_not_enabled() -> ApiError:
    return ApiError(
        409,
        COACH_QA_NOT_ENABLED,
        "Ask Zamor is off. Turn it on in settings to ask questions about your logged training.",
    )


def coach_qa_limit(daily_limit: int, retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        COACH_QA_LIMIT,
        f"You can ask Zamor {daily_limit} questions a day. Please try again tomorrow.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def coach_qa_unavailable() -> ApiError:
    return ApiError(
        503,
        COACH_QA_UNAVAILABLE,
        "Ask Zamor is temporarily unavailable. Please try again shortly.",
    )


# --- Integrations (docs/API.md "Connections", docs/INTEGRATIONS.md) ----------------------------


def provider_disabled() -> ApiError:
    return ApiError(409, PROVIDER_DISABLED, "This app can't be connected right now.")


def not_connected() -> ApiError:
    return ApiError(409, NOT_CONNECTED, "This app isn't connected yet. Connect it first.")


def reconnect_required() -> ApiError:
    return ApiError(
        409,
        RECONNECT_REQUIRED,
        "This connection has stopped working. Connect the app again to keep syncing.",
    )


def provider_unavailable() -> ApiError:
    return ApiError(
        503,
        PROVIDER_UNAVAILABLE,
        "We couldn't reach the app just now. Please try again later.",
        headers={"Retry-After": "60"},
    )


def connection_rate_limited(retry_after_seconds: int) -> ApiError:
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many requests. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def invalid_signature() -> ApiError:
    return ApiError(401, INVALID_SIGNATURE, "Invalid signature.")


def invalid_webhook() -> ApiError:
    return ApiError(422, INVALID_WEBHOOK, "Malformed webhook payload.")


def payload_too_large() -> ApiError:
    return ApiError(413, PAYLOAD_TOO_LARGE, "Payload too large.")


# --- Launch final: email, verification, password reset, legal (docs/API.md "Auth endpoints") ---


def email_not_verified() -> ApiError:
    """A gated action (sharing, guardian invites, connecting an app) before the account's email
    address is confirmed (launch-final default 2)."""
    return ApiError(
        403,
        EMAIL_NOT_VERIFIED,
        "Please confirm your email address first. You can ask for a new link in Settings.",
    )


def invalid_token() -> ApiError:
    """One answer for an unknown, expired, already used or mismatched emailed link."""
    return ApiError(
        400, INVALID_TOKEN, "This link is invalid or has expired. Please ask for a new one."
    )


def email_unavailable() -> ApiError:
    """A requested email (resend verification) could not be handed to the mail server."""
    return ApiError(
        503,
        EMAIL_UNAVAILABLE,
        "We couldn't send the email just now. Please try again in a few minutes.",
        headers={"Retry-After": "60"},
    )


def email_rate_limited(retry_after_seconds: int) -> ApiError:
    """Resend verification, password reset requests and email changes beyond their limits."""
    return ApiError(
        429,
        RATE_LIMITED,
        "Too many emails requested. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def display_name_not_allowed() -> ApiError:
    """A display name that looks like it carries contact details. Never echoes the value."""
    return ApiError(
        422,
        DISPLAY_NAME_NOT_ALLOWED,
        "Names can't include contact details like phone numbers, emails or social handles.",
    )


def sports_conflict() -> ApiError:
    """Signup or `PATCH /auth/profile` whose `secondary_sports` would contain the primary sport."""
    return ApiError(
        422,
        SPORTS_CONFLICT,
        "Your main sport is already covered. Pick other sports as secondary sports.",
    )


def legal_not_accepted() -> ApiError:
    """Signup without accepting the current terms and privacy notice versions."""
    return ApiError(
        422,
        LEGAL_NOT_ACCEPTED,
        "Please read and accept the current terms and privacy notice to create an account.",
    )


def email_change_taken() -> ApiError:
    """Confirming an email change to an address another account now uses. Neutral wording."""
    return ApiError(
        409, EMAIL_TAKEN, "That email address can't be used. Please choose a different one."
    )


def email_unchanged() -> ApiError:
    return ApiError(422, EMAIL_UNCHANGED, "That's already the email address on your account.")


# --- Phase 7b: organizations, teams and team-scoped grants (docs/API.md "Organizations and
# teams (Phase 7b)") ---------------------------------------------------------------------------


def adults_only() -> ApiError:
    """A Phase 7b endpoint called by an account under 18, or a grant a minor may not make
    (team-scoped, role `clinician`, or naming `clinical` / `restriction_summary`). Never used
    for a minor *subject* asked about by someone else: that is a plain 404 (P7-D12)."""
    return ApiError(403, ADULTS_ONLY, "This part of Zamor is for people aged 18 or over.")


def category_not_allowed_for_role() -> ApiError:
    """`PATCH /sharing/grants/{id}` adding a category the grant's stored role may not hold."""
    return ApiError(
        422,
        CATEGORY_NOT_ALLOWED_FOR_ROLE,
        "That kind of information can only be shared with someone in a different role.",
    )


def team_membership_required() -> ApiError:
    """Accepting a team-scoped grant without an active staff membership of that team."""
    return ApiError(
        409, TEAM_MEMBERSHIP_REQUIRED, "You need to be active staff on this team to accept this."
    )


def name_not_allowed() -> ApiError:
    """An organization or team name carrying contact details. Never echoes the value."""
    return ApiError(
        422,
        NAME_NOT_ALLOWED,
        "Names can't include contact details like phone numbers, emails or social handles.",
    )


def membership_exists() -> ApiError:
    return ApiError(409, MEMBERSHIP_EXISTS, "You're already part of this team.")


def invalid_membership_state() -> ApiError:
    return ApiError(
        409, INVALID_MEMBERSHIP_STATE, "This membership can't be changed in its current state."
    )


def last_org_admin() -> ApiError:
    return ApiError(409, LAST_ORG_ADMIN, "An organization needs at least one admin.")


def membership_invite_rate_limited(retry_after_seconds: int) -> ApiError:
    """`POST /teams/{id}/invitations` beyond the inviter's attempts of the window (any outcome)."""
    return ApiError(
        429,
        RATE_LIMITED,
        "You've sent a lot of invitations today. Please try again later.",
        headers={"Retry-After": str(max(1, int(retry_after_seconds)))},
    )


def membership_invitation_exists() -> ApiError:
    """`POST /teams/{id}/invitations` when the address's keyed hash matches a non-ended
    membership or a waiting invitation of that team. Same code as `membership_exists` (the
    invitee's answer on accept), worded for the inviter; identical for known and unknown
    accounts (the match is on the hash of the typed address)."""
    return ApiError(
        409,
        MEMBERSHIP_EXISTS,
        "This address already has an invitation or membership on this team.",
    )


def team_archived() -> ApiError:
    """`POST /records` in the context of an archived team (asked only after the caller's write
    right in that scope is established, so only a writer learns it)."""
    return ApiError(409, TEAM_ARCHIVED, "This team is archived, so records can't be added to it.")


# --- Phase 7b T3: records (docs/API.md "Records (Phase 7b)") ---------------------------------


def invalid_record_state() -> ApiError:
    return ApiError(409, INVALID_RECORD_STATE, "This record can't be changed in its current state.")


def record_version_conflict() -> ApiError:
    return ApiError(
        409,
        RECORD_VERSION_CONFLICT,
        "This record has changed since you opened it. Please review it again.",
    )


def record_type_mismatch() -> ApiError:
    return ApiError(422, RECORD_TYPE_MISMATCH, "A revision must keep the record's type.")


def invalid_event_time() -> ApiError:
    return ApiError(422, INVALID_EVENT_TIME, "That time hasn't happened yet.")


def invalid_recipients() -> ApiError:
    return ApiError(
        422,
        INVALID_RECIPIENTS,
        "Choose recipients from the list of people this athlete shares summaries with.",
    )


def invalid_summary_period() -> ApiError:
    return ApiError(
        422,
        INVALID_SUMMARY_PERIOD,
        "Pick dates from the last 30 days onwards, ending today or later.",
    )


def share_confirmation_required() -> ApiError:
    return ApiError(
        422, SHARE_CONFIRMATION_REQUIRED, "Review who will see this summary before sharing it."
    )


def summary_changed() -> ApiError:
    return ApiError(
        409, SUMMARY_CHANGED, "Who can see this summary has changed. Please review it again."
    )


def error_responses(*status_codes: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI `responses` entries for the given business-error status codes."""
    return {code: {"model": ErrorResponse} for code in status_codes}


def _public_validation_entry(error: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only `loc`, `msg`, `type`; drop `input`, `ctx` and `url` (docs/API.md "Errors")."""
    raw_loc = error.get("loc", ())
    loc: list[str | int] = [part if isinstance(part, str | int) else str(part) for part in raw_loc]
    return {"loc": loc, "msg": str(error.get("msg", "")), "type": str(error.get("type", ""))}


async def request_validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Global `RequestValidationError` handler registered in `create_app()`.

    Typed `(Request, Exception)` to satisfy Starlette's `ExceptionHandler`; it is only ever
    registered for `RequestValidationError`. It never logs the body or the submitted values.
    """
    entries = exc.errors() if isinstance(exc, RequestValidationError) else []
    return JSONResponse(
        status_code=422,
        content={"detail": [_public_validation_entry(entry) for entry in entries]},
    )
