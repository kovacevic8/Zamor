"""Enums shared across the parser, load engine and API, and the normalised email type."""

import unicodedata
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, EmailStr


class Sport(StrEnum):
    TENNIS = "tennis"
    RUNNING = "running"
    STRENGTH = "strength"
    SOCCER = "soccer"
    BASKETBALL = "basketball"
    SWIMMING = "swimming"
    BASEBALL = "baseball"
    GOLF = "golf"
    SOFTBALL = "softball"
    VOLLEYBALL = "volleyball"
    TRACK_FIELD = "track_field"
    CYCLING = "cycling"
    OTHER = "other"


class ActivityKind(StrEnum):
    SPORT_DRILL = "sport_drill"
    MATCH = "match"
    STRENGTH = "strength"
    CONDITIONING = "conditioning"
    MOBILITY = "mobility"
    RECOVERY = "recovery"
    OTHER = "other"


class Intensity(StrEnum):
    VERY_LOW = "very_low"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"


class Source(StrEnum):
    """Where a value came from. Shown to users next to every estimate."""

    REPORTED = "reported"
    WEARABLE = "wearable"
    VIDEO = "video"
    AI_ESTIMATED = "ai_estimated"


class Surface(StrEnum):
    HARD = "hard"
    CLAY = "clay"
    GRASS = "grass"
    INDOOR_HARD = "indoor_hard"
    CARPET = "carpet"
    OTHER = "other"


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    BOTH = "both"


class Handedness(StrEnum):
    """Dominant hand of the athlete (used as parser context and, later, for asymmetry)."""

    LEFT = "left"
    RIGHT = "right"


class Backhand(StrEnum):
    """How the athlete hits a backhand (profile, migration 0030). Used only to word which arm
    a stroke is on; never an input to a load number."""

    ONE_HANDED = "one_handed"
    TWO_HANDED = "two_handed"


class Units(StrEnum):
    """Display units preference. Stored values are always metric."""

    METRIC = "metric"
    IMPERIAL = "imperial"


def _nfkc_trimmed(value: object) -> object:
    """Before `EmailStr`: compatibility forms folded (NFKC: full-width letters become ASCII).
    Only for a value that already has an ASCII `@`: a full-width or small at sign is never turned
    into the separator (such a value stays malformed, 422), and one in the local part becomes a
    second `@`, which is refused too."""
    if not isinstance(value, str) or "@" not in value:
        return value
    return unicodedata.normalize("NFKC", value).strip()


def normalise_email(value: str) -> str:
    """After `EmailStr` (which turns an IDNA domain into Unicode and applies NFC): NFKC again
    and lowercased. Every email the API accepts (and the operator CLI) goes through this, so one
    address has one stored form (launch final L6 decision e)."""
    return unicodedata.normalize("NFKC", value).lower()


NormalisedEmail = Annotated[
    EmailStr, BeforeValidator(_nfkc_trimmed), AfterValidator(normalise_email)
]
"""An email as the API stores and compares it."""
