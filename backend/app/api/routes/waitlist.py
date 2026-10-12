"""Pre-launch waitlist endpoint (docs/API.md "Waitlist"). Unauthenticated: the public landing
page posts here before any account exists. The handler validates, calls
`app.services.waitlist.join` and returns the one response body."""

from fastapi import APIRouter

from app.api.deps import ClientIpDep, DbDep, RateLimitersDep
from app.api.errors import error_responses
from app.schemas.waitlist import WaitlistRequest, WaitlistResponse
from app.services import waitlist as waitlist_service

router = APIRouter(prefix="/api/v1/waitlist", tags=["waitlist"])


@router.post(
    "",
    status_code=202,
    response_model=WaitlistResponse,
    responses=error_responses(422, 429),
)
def join_waitlist(
    payload: WaitlistRequest,
    db: DbDep,
    limiters: RateLimitersDep,
    client_ip: ClientIpDep,
) -> WaitlistResponse:
    """Stores an email, a 13-or-older self-declaration, the time and an allowlisted entry-point
    tag, nothing else. Returns 202 for a new email and for one already on the list. Rate
    limited per email and per client IP (every request counts)."""
    waitlist_service.join(db, payload, limiters.waitlist, client_ip)
    return WaitlistResponse()
