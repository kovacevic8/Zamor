"""Apple Health export parsing (Phase 6 AC6.1; docs/API.md "POST /imports/apple-health",
docs/DATA_MODEL.md "Phase 6").

Pure apart from reading the file it is given: no database, no network, no clock (the caller
passes the time window). The export is read **streaming** with a hardened expat parser:

- `defusedxml` with entity declarations forbidden (billion laughs, quadratic blow-up) and
  external references forbidden; a DOCTYPE with a SYSTEM or PUBLIC identifier is refused too.
  Apple's `export.xml` starts with an internal DTD of `<!ELEMENT>` / `<!ATTLIST>` declarations
  only, which is accepted.
- Every direct child of `<HealthData>` is handled when it ends and then dropped (`root.clear()`),
  so memory does not grow with the file.
- A zip is opened from the temporary file; only one member is read (`choose_member`: the single
  `.xml` file at the root or directly in the top folder, export.xml preferred, which allows
  localised names), streamed from the archive (nothing is extracted to
  disk), with a cap on the uncompressed bytes read and on the number of members.

What is kept (everything else is ignored without being looked at further):

- `<Workout>`: `workoutActivityType` (normalized by the engine; unknown types become `other`,
  so no free text is ever stored), `startDate`, `endDate`, `duration` (only in the content
  hash), heart-rate average and maximum from `<WorkoutStatistics>`, total distance (attribute or
  statistics). Energy (calories) is never read (data minimisation); `sourceName`, device and
  metadata are not read either.
- `HKQuantityTypeIdentifierRestingHeartRate` (count/min) and
  `HKQuantityTypeIdentifierHeartRateVariabilitySDNN` (ms): one value per local date, the median
  of that day's records.
- `HKCategoryTypeIdentifierSleepAnalysis`: the asleep stages (`Asleep`, `AsleepUnspecified`,
  `AsleepCore`, `AsleepDeep`, `AsleepREM`) are grouped into episodes (records less than 2 hours
  apart), merged (overlapping intervals from several devices count once) and summed per
  **wake-up date** (the local date of each episode's end, so a night across midnight is one
  night; a nap ending the same day adds to it); `InBed` intervals are used only for a date that
  has no asleep stage at all. `Awake` is ignored.

Dates are parsed with their own UTC offsets; local dates use the athlete's timezone. Records
outside `[not_before, not_after]` are skipped and counted (data minimisation).
"""

import datetime as dt
import hashlib
import lzma
import math
import re
import statistics
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.common import DTDForbidden
from defusedxml.ElementTree import DefusedXMLParser, iterparse

from app.load_engine.reconcile import WORKOUT_TYPE_FAMILY, normalize_workout_type

APPLE_MEMBER = "apple_health_export/export.xml"
EXCLUDED_XML_NAMES = frozenset({"export_cda.xml"})
"""XML files Apple puts next to export.xml that are not the export (clinical documents)."""


def _candidate(info: zipfile.ZipInfo) -> bool:
    """An `.xml` file at the archive root or directly inside one top folder; never a
    directory, a traversal or absolute name, export_cda.xml, or anything deeper (such as
    workout-routes/ or electrocardiograms/)."""
    name = info.filename
    if info.is_dir() or "\\" in name or name.startswith("/"):
        return False
    parts = name.split("/")
    if len(parts) > 2 or any(part in ("", ".", "..") for part in parts):
        return False
    base = parts[-1].lower()
    return base.endswith(".xml") and base not in EXCLUDED_XML_NAMES


def choose_member(infos: list[zipfile.ZipInfo]) -> zipfile.ZipInfo:
    """The one zip member to read. Localised exports may name the file differently
    ("Export.xml", a translated name), so: the single `.xml` candidate (`_candidate`); with
    several, the one named export.xml (any case), and among several of those
    `apple_health_export/export.xml`; otherwise the archive is refused. Its root
    element must then be `<HealthData>` (checked while parsing). Only this member is opened."""
    candidates = [info for info in infos if _candidate(info)]
    if len(candidates) > 1:
        candidates = [i for i in candidates if i.filename.split("/")[-1].lower() == "export.xml"]
    if len(candidates) > 1:
        candidates = [i for i in candidates if i.filename.lower() == APPLE_MEMBER]
    if len(candidates) != 1:
        raise InvalidExportError("no single export file in the archive")
    return candidates[0]


ROOT_TAG = "HealthData"
RESTING_HR = "HKQuantityTypeIdentifierRestingHeartRate"
HRV_SDNN = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
HEART_RATE = "HKQuantityTypeIdentifierHeartRate"
DISTANCE_PREFIX = "HKQuantityTypeIdentifierDistance"

SLEEP_ASLEEP_VALUES = frozenset(
    {
        "HKCategoryValueSleepAnalysisAsleep",
        "HKCategoryValueSleepAnalysisAsleepUnspecified",
        "HKCategoryValueSleepAnalysisAsleepCore",
        "HKCategoryValueSleepAnalysisAsleepDeep",
        "HKCategoryValueSleepAnalysisAsleepREM",
    }
)
SLEEP_IN_BED = "HKCategoryValueSleepAnalysisInBed"

DATE_FORMAT = "%Y-%m-%d %H:%M:%S %z"
MAX_WORKOUT_HOURS = 24
HR_RANGE = (20.0, 250.0)
RESTING_HR_RANGE = (20.0, 200.0)
HRV_RANGE = (1.0, 500.0)
MAX_SLEEP_MIN = 24 * 60
SLEEP_EPISODE_GAP = dt.timedelta(hours=2)
"""Sleep records further apart than this belong to different episodes (nights, naps)."""
MAX_DISTANCE_M = 1_000_000.0

_UUID = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")
_READ_CHUNK = 64 * 1024

DISTANCE_TO_M: dict[str, float] = {
    "m": 1.0,
    "km": 1000.0,
    "cm": 0.01,
    "mi": 1609.344,
    "yd": 0.9144,
    "ft": 0.3048,
}


class InvalidExportError(Exception):
    """The file is not a readable Apple Health export (malformed XML, hostile DTD, wrong root,
    no export.xml in the zip). The message is fixed text, never file content."""


class ExportTooLargeError(Exception):
    """The zip has too many members or its export.xml expands beyond the configured cap."""


@dataclass(frozen=True)
class ParsedWorkout:
    source_key: str
    workout_type: str
    """Engine-normalized type when known (`WORKOUT_TYPE_FAMILY`), else `other`."""
    start: dt.datetime
    end: dt.datetime
    avg_hr: float | None = None
    max_hr: float | None = None
    distance_m: float | None = None


@dataclass(frozen=True)
class DailyValue:
    metric: str
    """`resting_hr`, `hrv_sdnn` or `sleep_min`."""
    date: dt.date
    value: float
    in_bed_only: bool = False
    """Sleep only: the value comes from `InBed` intervals (no asleep stage that night)."""


@dataclass
class ParsedExport:
    workouts: list[ParsedWorkout] = field(default_factory=list)
    recovery: list[DailyValue] = field(default_factory=list)
    skipped: int = 0
    """Kept-type items dropped: outside the time window, unparseable dates or values, out of
    range."""


# --- hardened parser -----------------------------------------------------------------------


class _HardenedParser(DefusedXMLParser):
    """defusedxml's parser (entities and external references forbidden) that also refuses a
    DOCTYPE pointing at an external DTD. An internal subset of ELEMENT/ATTLIST declarations,
    which is what Apple writes, is accepted."""

    def __init__(self) -> None:
        super().__init__(forbid_dtd=False, forbid_entities=True, forbid_external=True)
        expat: Any = self.parser
        expat.StartDoctypeDeclHandler = self._refuse_external_dtd

    def _refuse_external_dtd(
        self, name: str, sysid: str | None, pubid: str | None, has_internal_subset: bool
    ) -> None:
        if sysid is not None or pubid is not None:
            raise DTDForbidden(name, sysid, pubid)


class _CappedReader:
    """A read-only stream that raises `ExportTooLargeError` past `limit` bytes."""

    def __init__(self, raw: IO[bytes], limit: int) -> None:
        self._raw = raw
        self._limit = limit
        self._read = 0

    def read(self, size: int = -1) -> bytes:
        chunk = self._raw.read(_READ_CHUNK if size is None or size < 0 else size)
        self._read += len(chunk)
        if self._read > self._limit:
            raise ExportTooLargeError("export.xml expands beyond the limit")
        return chunk


def sniff_kind(path: Path) -> str | None:
    """`zip`, `xml` or None, from the first bytes of the file (never from its name alone)."""
    with path.open("rb") as handle:
        head = handle.read(512)
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    text = head.removeprefix(b"\xef\xbb\xbf").lstrip()
    if text.startswith(b"<"):
        return "xml"
    return None


@contextmanager
def open_export(path: Path, kind: str, *, max_uncompressed: int, max_members: int) -> Iterator[Any]:
    """The export.xml byte stream of an uploaded `.xml` file or `.zip` archive."""
    if kind == "xml":
        with path.open("rb") as handle:
            yield handle
        return
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise InvalidExportError("not a readable zip archive") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > max_members:
            raise ExportTooLargeError("the archive has too many members")
        info = choose_member(infos)
        if info.flag_bits & 0x1:
            raise InvalidExportError("encrypted archive member")
        if info.file_size > max_uncompressed:
            raise ExportTooLargeError("export.xml is larger than the limit")
        try:
            with archive.open(info) as member:
                yield _CappedReader(member, max_uncompressed)
        except (
            zipfile.BadZipFile,
            EOFError,
            NotImplementedError,
            RuntimeError,
            zlib.error,
            lzma.LZMAError,
            OSError,
        ) as exc:
            # A corrupted member fails while it is being decompressed: zlib.error (deflate),
            # LZMAError, OSError (bzip2, truncated data), BadZipFile (CRC mismatch).
            raise InvalidExportError("unreadable archive member") from exc


# --- values -----------------------------------------------------------------------------------


def parse_date(value: str | None) -> dt.datetime | None:
    """`2026-10-10 07:12:33 +0200` -> an aware datetime, None when missing or malformed."""
    if not value:
        return None
    try:
        parsed = dt.datetime.strptime(value.strip(), DATE_FORMAT)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _number(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _in_range(value: float | None, bounds: tuple[float, float]) -> float | None:
    if value is None:
        return None
    return value if bounds[0] <= value <= bounds[1] else None


def _converted(value: float | None, unit: str | None, table: dict[str, float]) -> float | None:
    if value is None or unit is None or unit not in table or value < 0:
        return None
    return value * table[unit]


def normalized_type(raw: str) -> str:
    """The engine-normalized workout type when it is a known one, else `other`."""
    normalized = normalize_workout_type(raw)
    return normalized if normalized in WORKOUT_TYPE_FAMILY else "other"


def content_key(workout_type: str, start: str, end: str, duration: str) -> str:
    """SHA-256 (hex) of the workout's identifying content, for exports without a UUID."""
    digest = hashlib.sha256(f"{workout_type}|{start}|{end}|{duration}".encode())
    return digest.hexdigest()


def canonical_uuid_key(key: str) -> str:
    """A UUID-shaped source key in lowercase (the file import stores UUIDs lowercased), so the
    same workout sent by a companion app in uppercase dedupes with a file import; any other
    key unchanged."""
    return key.lower() if _UUID.match(key) else key


def _workout_uuid(elem: Element) -> str | None:
    candidates = [elem.get("uuid"), elem.get("UUID")]
    for child in elem:
        if child.tag == "MetadataEntry" and child.get("key") in ("HKExternalUUID", "UUID"):
            candidates.append(child.get("value"))
    for candidate in candidates:
        if candidate and _UUID.match(candidate):
            return candidate.lower()
    return None


def _workout(elem: Element) -> ParsedWorkout | None:
    raw_type = elem.get("workoutActivityType") or ""
    start = parse_date(elem.get("startDate"))
    end = parse_date(elem.get("endDate"))
    if start is None or end is None or end <= start:
        return None
    if end - start > dt.timedelta(hours=MAX_WORKOUT_HOURS):
        return None
    workout_type = normalized_type(raw_type)
    avg_hr = max_hr = None
    distance = _converted(
        _number(elem.get("totalDistance")), elem.get("totalDistanceUnit"), DISTANCE_TO_M
    )
    for child in elem:
        if child.tag != "WorkoutStatistics":
            continue
        stat_type = child.get("type") or ""
        unit = child.get("unit")
        if stat_type == HEART_RATE and unit == "count/min":
            avg_hr = _in_range(_number(child.get("average")), HR_RANGE)
            max_hr = _in_range(_number(child.get("maximum")), HR_RANGE)
        elif stat_type.startswith(DISTANCE_PREFIX) and distance is None:
            distance = _converted(_number(child.get("sum")), unit, DISTANCE_TO_M)
    if distance is not None and distance > MAX_DISTANCE_M:
        distance = None
    key = _workout_uuid(elem) or content_key(
        workout_type,
        start.isoformat(),
        end.isoformat(),
        elem.get("duration") or "",
    )
    return ParsedWorkout(
        source_key=key,
        workout_type=workout_type,
        start=start,
        end=end,
        avg_hr=avg_hr,
        max_hr=max_hr,
        distance_m=None if distance is None else round(distance, 1),
    )


def _merged_minutes(intervals: list[tuple[dt.datetime, dt.datetime]]) -> float:
    """Total minutes covered by the union of the intervals (overlaps count once)."""
    total = 0.0
    current_start: dt.datetime | None = None
    current_end: dt.datetime | None = None
    for start, end in sorted(intervals):
        if current_end is None or start > current_end:
            if current_start is not None and current_end is not None:
                total += (current_end - current_start).total_seconds()
            current_start, current_end = start, end
        elif end > current_end:
            current_end = end
    if current_start is not None and current_end is not None:
        total += (current_end - current_start).total_seconds()
    return total / 60.0


def minutes_by_wake_date(
    intervals: list[tuple[dt.datetime, dt.datetime]], tz: dt.tzinfo
) -> dict[dt.date, float]:
    """Sleep minutes per wake-up date. Intervals are grouped into episodes (a gap of more than
    `SLEEP_EPISODE_GAP` starts a new one), so a night that crosses midnight stays one night;
    each episode's minutes are the union of its intervals (overlapping records from several
    devices count once) and belong to the local date of the episode's end. Several episodes
    ending on the same date (a nap) add up."""
    out: dict[dt.date, float] = defaultdict(float)
    episode: list[tuple[dt.datetime, dt.datetime]] = []
    episode_end: dt.datetime | None = None
    for start, end in sorted(intervals):
        if episode_end is not None and start > episode_end + SLEEP_EPISODE_GAP:
            out[episode_end.astimezone(tz).date()] += _merged_minutes(episode)
            episode = []
            episode_end = None
        episode.append((start, end))
        episode_end = end if episode_end is None else max(episode_end, end)
    if episode_end is not None:
        out[episode_end.astimezone(tz).date()] += _merged_minutes(episode)
    return dict(out)


# --- the streaming pass -----------------------------------------------------------------------


class _Collector:
    def __init__(self, tz: dt.tzinfo, not_before: dt.datetime, not_after: dt.datetime) -> None:
        self.tz = tz
        self.not_before = not_before
        self.not_after = not_after
        self.result = ParsedExport()
        self.daily: dict[str, dict[dt.date, list[float]]] = {
            "resting_hr": defaultdict(list),
            "hrv_sdnn": defaultdict(list),
        }
        self.asleep: list[tuple[dt.datetime, dt.datetime]] = []
        self.in_bed: list[tuple[dt.datetime, dt.datetime]] = []

    def _inside(self, instant: dt.datetime) -> bool:
        return self.not_before <= instant <= self.not_after

    def workout(self, elem: Element) -> None:
        parsed = _workout(elem)
        if parsed is None or not self._inside(parsed.start):
            self.result.skipped += 1
            return
        self.result.workouts.append(parsed)

    def record(self, elem: Element) -> None:
        record_type = elem.get("type")
        if record_type in (RESTING_HR, HRV_SDNN):
            self._quantity(elem, record_type)
        elif record_type == SLEEP:
            self._sleep(elem)

    def _quantity(self, elem: Element, record_type: str) -> None:
        metric, unit, bounds = (
            ("resting_hr", "count/min", RESTING_HR_RANGE)
            if record_type == RESTING_HR
            else ("hrv_sdnn", "ms", HRV_RANGE)
        )
        start = parse_date(elem.get("startDate"))
        value = _in_range(_number(elem.get("value")), bounds)
        if start is None or value is None or elem.get("unit") != unit or not self._inside(start):
            self.result.skipped += 1
            return
        self.daily[metric][start.astimezone(self.tz).date()].append(value)

    def _sleep(self, elem: Element) -> None:
        value = elem.get("value")
        if value not in SLEEP_ASLEEP_VALUES and value != SLEEP_IN_BED:
            return  # Awake and unknown stages are not sleep
        start = parse_date(elem.get("startDate"))
        end = parse_date(elem.get("endDate"))
        if start is None or end is None or end <= start or not self._inside(end):
            self.result.skipped += 1
            return
        target = self.asleep if value in SLEEP_ASLEEP_VALUES else self.in_bed
        target.append((start, end))

    def finish(self) -> ParsedExport:
        for metric, by_date in self.daily.items():
            for day in sorted(by_date):
                self.result.recovery.append(
                    DailyValue(metric, day, float(statistics.median(by_date[day])))
                )
        asleep = minutes_by_wake_date(self.asleep, self.tz)
        in_bed = minutes_by_wake_date(self.in_bed, self.tz)
        for day in sorted(set(asleep) | set(in_bed)):
            in_bed_only = day not in asleep
            minutes = in_bed[day] if in_bed_only else asleep[day]
            if 0 < minutes <= MAX_SLEEP_MIN:
                self.result.recovery.append(
                    DailyValue("sleep_min", day, round(minutes, 1), in_bed_only=in_bed_only)
                )
            else:
                self.result.skipped += 1
        return self.result


def parse_export(
    stream: Any, *, tz: dt.tzinfo, not_before: dt.datetime, not_after: dt.datetime
) -> ParsedExport:
    """One streaming pass over an export.xml byte stream. Raises `InvalidExportError` for
    malformed or hostile XML and for a root element other than `<HealthData>`;
    `ExportTooLargeError` when a capped zip member overflows."""
    collector = _Collector(tz, not_before, not_after)
    depth = 0
    root: Element | None = None
    try:
        for event, elem in iterparse(stream, events=("start", "end"), parser=_HardenedParser()):
            if event == "start":
                depth += 1
                if root is None:
                    root = elem
                    if elem.tag != ROOT_TAG:
                        raise InvalidExportError("not an Apple Health export")
                continue
            depth -= 1
            if depth != 1 or root is None:
                continue
            if elem.tag == "Workout":
                collector.workout(elem)
            elif elem.tag == "Record":
                collector.record(elem)
            root.clear()
    except (ParseError, DefusedXmlException) as exc:
        raise InvalidExportError("malformed or unsafe XML") from exc
    if root is None:
        raise InvalidExportError("empty document")
    return collector.finish()
