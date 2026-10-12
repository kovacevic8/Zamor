"""Account export and deletion (docs/API.md "Account"; Phase 6 defaults 6 and 7).

Handlers validate, call `app.services.account_export` / `app.services.account_deletion`, and
return. Both act on the signed-in user only: there is no route that exports or deletes another
person's account.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import (
    ClientIpDep,
    CurrentAthlete,
    CurrentUser,
    DbDep,
    KnowledgeBaseDep,
    NowDep,
    ProvidersDep,
    RateLimitersDep,
    SettingsDep,
)
from app.api.errors import error_responses
from app.core.security import clear_auth_cookie
from app.schemas.account import AccountDeleteRequest, ExportFormat
from app.services import account_deletion, account_export

router = APIRouter(prefix="/api/v1/account", tags=["account"])


_EXPORT_CONTENT: dict[int | str, dict[str, object]] = {
    200: {
        "description": "The export as a download (`Content-Disposition: attachment`).",
        "content": {
            "application/json": {"schema": {"type": "object"}},
            "application/zip": {"schema": {"type": "string", "format": "binary"}},
            "application/pdf": {"schema": {"type": "string", "format": "binary"}},
        },
    },
    **error_responses(401, 429),
}


@router.get("/export", response_class=Response, responses=_EXPORT_CONTENT)
def export_account(
    user: CurrentUser,
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    limiters: RateLimitersDep,
    now: NowDep,
    export_format: Annotated[ExportFormat, Query(alias="format")] = ExportFormat.JSON,
) -> Response:
    """Everything about the signed-in user as JSON, a zip of CSV files, or a PDF summary."""
    exported = account_export.export_account(
        db, user, athlete, export_format, kb, limiters.export, now
    )
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{exported.filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/delete",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 429),
)
def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    user: CurrentUser,
    db: DbDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
    now: NowDep,
    providers: ProvidersDep,
) -> None:
    """Delete the signed-in user's account and everything about them, immediately and
    irreversibly, after the password is re-entered and `confirm` is exactly `DELETE`."""
    account_deletion.delete_account(db, user, payload, limiters.login, client_ip, now, providers)
    clear_auth_cookie(response, settings)
