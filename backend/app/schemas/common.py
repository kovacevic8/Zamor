"""Enums shared across the parser, load engine and API."""

from enum import StrEnum


class Sport(StrEnum):
    TENNIS = "tennis"
    RUNNING = "running"
    STRENGTH = "strength"
    SOCCER = "soccer"
    BASKETBALL = "basketball"
    SWIMMING = "swimming"
    BASEBALL = "baseball"
    GOLF = "golf"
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


class Units(StrEnum):
    """Display units preference. Stored values are always metric."""

    METRIC = "metric"
    IMPERIAL = "imperial"
