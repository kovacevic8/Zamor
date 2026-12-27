"""Joint, tendon and bone sites described by plain counts (engine 0.8.0, docs/LOAD_MODEL.md
section 15).

Pure functions: no I/O, clock or database. The muscle estimate says nothing about tendon, joint
or bone, so for those the app shows counts of what was logged: serves, sets, minutes, running
distance, hard strength sets. Which activities feed which count is defined in the knowledge
base (`sites.yaml`, expert-set). Nothing here is AU, a level, a share or a comparison with a
limit; the only estimate is the sets-based match serve count of section 9.4, labelled as such.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence

from app.knowledge.models import KnowledgeBase, SiteFactDefinition, SiteSelector
from app.load_engine.logged import LoggedSession, is_hard
from app.load_engine.regional import serves_of
from app.load_engine.tennis_counts import (
    estimated_match_serves,
    match_serves_stated,
    sets_in_score,
)
from app.schemas.common import Surface
from app.schemas.load import SiteFact, SiteSummary
from app.schemas.parsed_session import ParsedActivity

NO_SURFACE = "surface_not_stated"
"""Key suffix of a `minutes_by_surface` fact for sessions without a surface."""

SURFACE_WORDS: Mapping[str, str] = {
    Surface.HARD.value: "on hard court",
    Surface.INDOOR_HARD.value: "on indoor hard court",
    Surface.CLAY.value: "on clay",
    Surface.GRASS.value: "on grass",
    Surface.CARPET.value: "on carpet",
    Surface.OTHER.value: "on another surface",
    NO_SURFACE: "(surface not stated)",
}
"""Label suffix of a `minutes_by_surface` fact, per session surface; also the order in which
the surfaces are listed."""

SINGLE = ""
"""Key of a fact that is one count (every measure but `minutes_by_surface`)."""


def selector_matches(
    selector: SiteSelector, activity: ParsedActivity, session: LoggedSession, kb: KnowledgeBase
) -> bool:
    """True when the activity satisfies every key the selector gives (any one of its values).

    `sports` reads the knowledge-base entry's sport, or the session's sport for an activity
    the knowledge base does not know. `movement_patterns` and `activity_ids` only match an
    activity the knowledge base knows. `kinds` reads the stored activity's own kind.
    """
    definition = (
        kb.activities.get(activity.canonical_id) if activity.canonical_id is not None else None
    )
    # every rule the selector has must match
    if selector.activity_ids and (definition is None or definition.id not in selector.activity_ids):
        return False
    if selector.movement_patterns and (
        definition is None
        or not set(selector.movement_patterns).intersection(definition.movement_patterns)
    ):
        return False
    if selector.kinds and activity.kind not in selector.kinds:
        return False
    # if I don't know the activity, go by the session's sport
    if selector.sports:
        sport = definition.sport if definition is not None else session.sport
        if sport not in selector.sports:
            return False
    return True


def _selected(
    fact: SiteFactDefinition, sessions: Sequence[LoggedSession], kb: KnowledgeBase
) -> list[tuple[LoggedSession, int, ParsedActivity]]:
    """(session, activity index, activity) for every activity any selector of `fact` matches;
    each activity once."""
    return [
        (session, index, activity)
        for session in sessions
        for index, activity in enumerate(session.activities)
        if any(selector_matches(selector, activity, session, kb) for selector in fact.feeds)
    ]


def _session_sets(session: LoggedSession) -> int:
    return sum(sets_in_score(score) for score in session.match_scores)


def fact_values(
    fact: SiteFactDefinition, sessions: Sequence[LoggedSession], kb: KnowledgeBase
) -> dict[str, float]:
    """The counts of one fact over `sessions`: keyed `SINGLE` for one count, and by surface
    value (or `NO_SURFACE`) for `minutes_by_surface`. `profile_text` has none."""
    # each kind of fact is just a different count of what was logged
    if fact.measure == "serves_counted":
        return {SINGLE: float(sum(serves_of(a) for s in sessions for a in s.activities))}
    if fact.measure == "serves_estimated":
        return {
            SINGLE: float(
                sum(
                    estimated_match_serves(_session_sets(s), match_serves_stated(s.activities))
                    for s in sessions
                )
            )
        }
    if fact.measure == "sets_played":
        return {SINGLE: float(sum(_session_sets(s) for s in sessions))}
    selected = _selected(fact, sessions, kb)
    if fact.measure == "minutes":
        return {SINGLE: sum(a.duration_min or 0.0 for _s, _i, a in selected)}
    if fact.measure == "minutes_by_surface":
        by_surface: dict[str, float] = defaultdict(float)
        for session, _index, activity in selected:
            # only activities that actually have minutes
            if activity.duration_min:
                surface = session.surface.value if session.surface is not None else NO_SURFACE
                by_surface[surface] += activity.duration_min
        return dict(by_surface)
    if fact.measure == "distance":
        return {SINGLE: sum(s.distance_of(i) or 0.0 for s, i, _a in selected)}
    if fact.measure == "hard_sets":
        return {
            SINGLE: float(sum(a.sets or 0 for s, _i, a in selected if is_hard(a, s.session_rpe)))
        }
    return {}


def weekly_sites(
    week: Sequence[LoggedSession],
    previous_week: Sequence[LoggedSession] | None,
    kb: KnowledgeBase,
    *,
    profile: Mapping[str, str | None] | None = None,
) -> list[SiteSummary]:
    """The knowledge base's sites with this week's counts and the last completed week's beside
    them (`previous_week` None: that week has no logged session, so every previous value is
    null).

    A count is listed when it is above 0 this week or last week; a count with nothing logged in
    both is omitted. A `minutes_by_surface` fact gives one count per surface, with the surface
    in its key (`court_minutes_clay`) and label. A profile fact (`profile_text`, from
    `profile`: field -> text) is listed only in a site that has at least one count, and only
    when the profile holds a value. A site without any fact is omitted. Order: the knowledge
    base's.
    """
    answers = profile or {}
    out: list[SiteSummary] = []
    for site in kb.sites.values():
        counts: list[SiteFact] = []
        texts: list[SiteFact] = []
        for fact in site.facts:
            # text from the profile, not a count
            if fact.measure == "profile_text":
                text = answers.get(fact.profile_field or "")
                if text:
                    texts.append(
                        SiteFact(
                            key=fact.key, label=fact.label, value=text, unit=None, basis=fact.basis
                        )
                    )
                continue
            now = fact_values(fact, week, kb)
            before = fact_values(fact, previous_week, kb) if previous_week is not None else None
            by_surface = fact.measure == "minutes_by_surface"
            keys = (
                [k for k in SURFACE_WORDS if k in now or (before is not None and k in before)]
                if by_surface
                else [SINGLE]
            )
            for key in keys:
                value = now.get(key, 0.0)
                previous = None if before is None else before.get(key, 0.0)
                # nothing this week and nothing last week, so don't list it
                if value <= 0 and not previous:
                    continue
                counts.append(
                    SiteFact(
                        key=f"{fact.key}_{key}" if by_surface else fact.key,
                        label=f"{fact.label} {SURFACE_WORDS[key]}" if by_surface else fact.label,
                        value=value,
                        unit=fact.unit,
                        basis=fact.basis,
                        previous_week_value=previous,
                    )
                )
        # a site with no counts doesn't show up at all
        if counts:
            out.append(SiteSummary(id=site.id, name=site.name, facts=[*counts, *texts]))
    return out
