"""Phase 7: sport capability flags and the athlete's sport list rules (docs/API.md "Sport
capabilities").

The frontend shows sport-specific screens (tennis matches, tournaments, equipment, surface,
serve counts, asymmetry) only when the matching flag is true; it never hard-codes
`sport === "tennis"`. The flags are computed here, server-side, from the athlete's primary and
secondary sports, and nothing else. Every flag is tennis-only today: the match endpoints store
tennis set scores (`6-4 7-6(5)`, retirements, walkovers), so `matches` is not a generic
"game" flag; a generic one arrives with Phase 10 sport depth.

The flags gate UI only. The tennis endpoints stay permissive for every athlete (someone may have
logged tennis before changing sport) and enforce ownership, not capability.
"""

from collections.abc import Iterable

from app.api import errors
from app.schemas.auth import SportCapabilities
from app.schemas.common import Sport


_ALL_FALSE = SportCapabilities(
    matches=False,
    tournaments=False,
    equipment=False,
    surface=False,
    serve_counts=False,
    asymmetry=False,
)

_TENNIS = SportCapabilities(
    matches=True,
    tournaments=True,
    equipment=True,
    surface=True,
    serve_counts=True,
    asymmetry=True,
)


def capabilities_for(sports: Iterable[Sport]) -> SportCapabilities:
    """The capability flags for an athlete whose sports (primary first, then secondary) are
    `sports`. A flag is true when any of the sports grants it; order does not matter. Pure."""
    flags = _ALL_FALSE
    for sport in sports:
        if sport is Sport.TENNIS:
            flags = _TENNIS
    return flags


def athlete_sports(primary: Sport, secondary: Iterable[Sport]) -> list[Sport]:
    """Primary first, then the secondary sports in their stored order."""
    return [primary, *secondary]


def check_sports(primary: Sport, secondary: list[Sport]) -> None:
    """The stored-list rules the DTOs cannot check alone: the primary sport is never also a
    secondary one (`422 sports_conflict`). Length and uniqueness are DTO validation (plain 422)."""
    if primary in secondary:
        raise errors.sports_conflict()
