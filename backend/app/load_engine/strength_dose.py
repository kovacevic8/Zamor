"""Weekly strength dose as logged: sets, reps, heaviest weight, volume load and hard sets per
lift (engine 0.8.0, docs/LOAD_MODEL.md section 16).

Pure functions: no I/O, clock or database. Reported counts in sets, reps and kilograms. Volume
load is never converted to AU, never enters a load estimate and is never compared with a limit.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.knowledge.models import KnowledgeBase, normalize_alias
from app.load_engine.logged import HARD_EFFORT_RPE, LoggedSession, is_hard
from app.schemas.common import ActivityKind
from app.schemas.load import StrengthLift, StrengthLiftTotals, WeeklyStrength
from app.schemas.parsed_session import ParsedActivity


@dataclass
class _Totals:
    sets: int = 0
    reps: int = 0
    heaviest_kg: float | None = None
    volume_load_kg: float = 0.0
    hard_sets: int = 0
    entries: int = 0
    entries_without_volume: int = 0

    def add(self, activity: ParsedActivity, session_rpe: float | None) -> None:
        self.entries += 1
        # no sets given counts as 0
        sets = activity.sets or 0
        self.sets += sets
        if activity.sets is not None and activity.reps is not None:
            self.reps += activity.sets * activity.reps
        # keep the heaviest weight of the week
        if activity.load_kg is not None:
            self.heaviest_kg = (
                activity.load_kg
                if self.heaviest_kg is None
                else max(self.heaviest_kg, activity.load_kg)
            )
        # volume needs all three (sets, reps, kg). if one is missing I still count the entry, just
        # not its volume
        if activity.sets is not None and activity.reps is not None and activity.load_kg is not None:
            self.volume_load_kg += activity.sets * activity.reps * activity.load_kg
        else:
            self.entries_without_volume += 1
        # hard sets = all the sets of an entry that was hard
        if is_hard(activity, session_rpe):
            self.hard_sets += sets

    def out(self) -> StrengthLiftTotals:
        return StrengthLiftTotals(
            sets=self.sets,
            reps=self.reps,
            heaviest_kg=self.heaviest_kg,
            volume_load_kg=self.volume_load_kg,
            hard_sets=self.hard_sets,
            entries=self.entries,
            entries_without_volume=self.entries_without_volume,
        )


def volume_load_kg(sets: int, reps: int, load_kg: float) -> float:
    """Volume load of one entry: sets x reps x kg, in kg."""
    return sets * reps * load_kg


def _lift_key(activity: ParsedActivity, kb: KnowledgeBase) -> tuple[str | None, str]:
    """(canonical id, display name) of a strength activity. A lift the knowledge base knows is
    grouped by its id and named from it; any other is grouped by its normalised name and keeps
    the athlete's first spelling."""
    definition = (
        kb.activities.get(activity.canonical_id) if activity.canonical_id is not None else None
    )
    # a lift I know: group it by its id
    if definition is not None:
        return definition.id, definition.name
    # one I don't know: group it by the name they typed
    return None, activity.name_raw.strip()


def _lifts(
    sessions: Sequence[LoggedSession], kb: KnowledgeBase
) -> dict[tuple[str | None, str], tuple[str, _Totals]]:
    """group key -> (display name, totals) over the strength activities of `sessions`."""
    found: dict[tuple[str | None, str], tuple[str, _Totals]] = {}
    # by date, so the first spelling they used is the one that gets shown
    for session in sorted(sessions, key=lambda s: s.session_date):
        for activity in session.activities:
            # only strength stuff
            if activity.kind is not ActivityKind.STRENGTH:
                continue
            canonical_id, name = _lift_key(activity, kb)
            key = (canonical_id, "" if canonical_id is not None else normalize_alias(name))
            if key not in found:
                found[key] = (name, _Totals())
            found[key][1].add(activity, session.session_rpe)
    return found


def weekly_strength(
    week: Sequence[LoggedSession],
    previous_week: Sequence[LoggedSession] | None,
    kb: KnowledgeBase,
) -> WeeklyStrength:
    """The week's strength entries (activities of kind `strength`) per lift, with the week
    before beside each (`previous_week` None: that week has no logged session).

    Per lift: `sets` = sum of stated sets; `reps` = sum of sets x reps where both are stated;
    `heaviest_kg` = the largest stated weight; `volume_load_kg` = sum of sets x reps x kg over
    the entries that state all three (the others are counted in `entries_without_volume`);
    `hard_sets` = the sets of entries that were hard (`is_hard`). Lifts logged in either week
    are listed, by this week's volume load desc, then sets desc, then name.
    """
    current = _lifts(week, kb)
    before = _lifts(previous_week, kb) if previous_week is not None else None
    # this week's lifts first, then anything that was only done last week
    keys = list(current)
    if before is not None:
        keys.extend(key for key in before if key not in current)
    lifts: list[StrengthLift] = []
    for key in keys:
        name, totals = current.get(key) or (before[key][0] if before else "", _Totals())
        previous: StrengthLiftTotals | None = None
        if before is not None:
            previous = (before[key][1] if key in before else _Totals()).out()
        lifts.append(
            StrengthLift(
                canonical_id=key[0],
                name=name,
                previous_week=previous,
                **totals.out().model_dump(),
            )
        )
    # most volume first
    lifts.sort(
        key=lambda lift: (-lift.volume_load_kg, -lift.sets, lift.name, lift.canonical_id or "")
    )
    previous_all = [entry[1] for entry in before.values()] if before is not None else None
    return WeeklyStrength(
        lifts=lifts,
        sets=sum(entry[1].sets for entry in current.values()),
        volume_load_kg=sum(entry[1].volume_load_kg for entry in current.values()),
        hard_sets=sum(entry[1].hard_sets for entry in current.values()),
        previous_week_logged=previous_week is not None,
        previous_week_sets=(
            None if previous_all is None else sum(totals.sets for totals in previous_all)
        ),
        previous_week_volume_load_kg=(
            None if previous_all is None else sum(t.volume_load_kg for t in previous_all)
        ),
        previous_week_hard_sets=(
            None if previous_all is None else sum(t.hard_sets for t in previous_all)
        ),
        hard_effort_from=HARD_EFFORT_RPE,
    )
