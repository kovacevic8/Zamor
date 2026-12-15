"""Load and cross-validate the YAML knowledge base."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.knowledge.models import (
    SITE_MEASURES_WITH_FEEDS,
    SITE_PROFILE_FIELDS,
    STRUCTURE_EMPHASIS_FACTORS,
    STRUCTURELESS_REGIONS,
    UPPER_LIMB_REGIONS,
    ActivityDefinition,
    ActivityFile,
    KnowledgeBase,
    MovementPattern,
    NamedEntry,
    SiteDefinition,
    SiteFile,
    StructureDefinition,
    StructureFile,
    StructureKind,
    normalize_alias,
)
from app.schemas.common import Sport

DEFAULT_KB_DIR = Path(__file__).resolve().parents[2] / "knowledge_base"

SHARE_SUM_TOLERANCE = 1e-6
"""How far the `base_share`s of one region may be from summing to 1.0."""

VOLUME_SHARE_TOLERANCE = 1e-3
"""How far a `share_basis: volume` share may be from its volume-proportional value (the file
holds shares rounded to 4 decimals, with the rounding remainder on the largest muscle)."""


class KnowledgeBaseError(ValueError):
    """Raised when the knowledge base is invalid. Messages list every problem found."""


def _read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _load_named(path: Path, key: str) -> dict[str, NamedEntry]:
    raw = _read_yaml(path)
    entries = [NamedEntry.model_validate(item) for item in raw[key]]
    result: dict[str, NamedEntry] = {}
    for entry in entries:
        if entry.id in result:
            raise KnowledgeBaseError(f"{path.name}: duplicate id '{entry.id}'")
        result[entry.id] = entry
    return result


def _load_patterns(path: Path) -> dict[str, MovementPattern]:
    raw = _read_yaml(path)
    result: dict[str, MovementPattern] = {}
    for item in raw["movement_patterns"]:
        entry = MovementPattern.model_validate(item)
        if entry.id in result:
            raise KnowledgeBaseError(f"{path.name}: duplicate id '{entry.id}'")
        result[entry.id] = entry
    return result


AREALESS_REGIONS: frozenset[str] = frozenset({"whole_body"})
"""Load regions that map to no pain-log body area."""


def _load_body_areas(
    path: Path, regions: dict[str, NamedEntry], errors: list[str]
) -> tuple[dict[str, NamedEntry], dict[str, str]]:
    """Read and validate `body_areas.yaml` (KB 0.7.0): the pain-log areas and the region ->
    area mapping. Every load region except `AREALESS_REGIONS` maps to exactly one known area;
    no unknown region is mapped. A knowledge base without the file has no areas."""
    if not path.exists():
        return {}, {}
    areas = _load_named(path, "body_areas")
    raw = _read_yaml(path).get("region_to_area") or {}
    mapping: dict[str, str] = {}
    for region_id, area_id in raw.items():
        where = f"{path.name}:region_to_area:{region_id}"
        if region_id not in regions:
            errors.append(f"{where}: unknown body region")
        elif region_id in AREALESS_REGIONS:
            errors.append(f"{where}: this region has no body area")
        if area_id not in areas:
            errors.append(f"{where}: unknown body area '{area_id}'")
        mapping[str(region_id)] = str(area_id)
    for region_id in regions:
        if region_id not in AREALESS_REGIONS and region_id not in mapping:
            errors.append(f"{path.name}: region '{region_id}' maps to no body area")
    return areas, mapping


def _load_structures(
    path: Path, regions: dict[str, NamedEntry], errors: list[str]
) -> dict[str, StructureDefinition]:
    """Read and validate `structures.yaml` (KB 0.6.0, docs/LOAD_MODEL.md section 13.2).

    Appends to `errors`: a duplicate id, an unknown region, a structure on a region that has
    none (`whole_body`), a region without any structure, shares of a region that do not sum to
    1.0, a volume-based share that is not a muscle, lacks a volume or is not in proportion to
    it, and a hand-set share without an evidence note.
    """
    file = StructureFile.model_validate(_read_yaml(path))
    structures: dict[str, StructureDefinition] = {}
    by_region: dict[str, list[StructureDefinition]] = {}
    for structure in file.structures:
        where = f"{path.name}:{structure.id}"
        if structure.id in structures:
            errors.append(f"{where}: duplicate structure id")
        structures[structure.id] = structure
        if structure.region not in regions:
            errors.append(f"{where}: unknown body region '{structure.region}'")
            continue
        if structure.region in STRUCTURELESS_REGIONS:
            errors.append(f"{where}: region '{structure.region}' has no structures")
            continue
        by_region.setdefault(structure.region, []).append(structure)
        if structure.share_basis == "volume":
            if structure.kind is not StructureKind.MUSCLE:
                errors.append(f"{where}: share_basis 'volume' is only allowed for a muscle")
            if structure.volume_cm3 is None:
                errors.append(f"{where}: share_basis 'volume' needs volume_cm3")
        else:
            if structure.volume_cm3 is not None:
                errors.append(f"{where}: volume_cm3 is only allowed with share_basis 'volume'")
            if not structure.evidence:
                errors.append(f"{where}: a hand-set base_share needs an evidence note")

    for region_id in regions:
        if region_id in STRUCTURELESS_REGIONS:
            continue
        members = by_region.get(region_id, [])
        if not members:
            errors.append(f"{path.name}: body region '{region_id}' has no structure")
            continue
        total = sum(member.base_share for member in members)
        if abs(total - 1.0) > SHARE_SUM_TOLERANCE:
            errors.append(
                f"{path.name}: base_share of region '{region_id}' sums to {total:.6f}, not 1.0"
            )
            continue
        by_volume = [m for m in members if m.share_basis == "volume" and m.volume_cm3 is not None]
        volume = sum(m.volume_cm3 or 0.0 for m in by_volume)
        left = 1.0 - sum(m.base_share for m in members if m.share_basis != "volume")
        for member in by_volume:
            expected = left * (member.volume_cm3 or 0.0) / volume
            if abs(member.base_share - expected) > VOLUME_SHARE_TOLERANCE:
                errors.append(
                    f"{path.name}:{member.id}: base_share {member.base_share} is not in "
                    f"proportion to volume_cm3 (expected {expected:.4f})"
                )
    return structures


def _load_sites(
    path: Path,
    activities: dict[str, ActivityDefinition],
    patterns: dict[str, MovementPattern],
    errors: list[str],
) -> dict[str, SiteDefinition]:
    """Read and validate `sites.yaml` (KB 0.7.0, docs/LOAD_MODEL.md section 15): the joint,
    tendon and bone sites and which logged activities feed each of their counts. The file must
    carry an evidence note (the definitions are expert-set). Appends to `errors`: a duplicate
    site id or fact key, an unknown activity id or movement pattern, an empty selector, a
    summing measure without `feeds`, `feeds` on a measure that does not sum over activities, a
    `profile_text` fact without a known `profile_field` (or a `profile_field` elsewhere), and a
    counting fact without a unit. A knowledge base without the file has no sites."""
    if not path.exists():
        return {}
    file = SiteFile.model_validate(_read_yaml(path))
    sites: dict[str, SiteDefinition] = {}
    for site in file.sites:
        if site.id in sites:
            errors.append(f"{path.name}:{site.id}: duplicate site id")
        sites[site.id] = site
        keys: set[str] = set()
        for fact in site.facts:
            where = f"{path.name}:{site.id}:{fact.key}"
            if fact.key in keys:
                errors.append(f"{where}: duplicate fact key")
            keys.add(fact.key)
            if fact.measure in SITE_MEASURES_WITH_FEEDS:
                if not fact.feeds:
                    errors.append(f"{where}: measure '{fact.measure}' needs feeds")
            elif fact.feeds:
                errors.append(f"{where}: measure '{fact.measure}' takes no feeds")
            if fact.measure == "profile_text":
                if fact.profile_field not in SITE_PROFILE_FIELDS:
                    allowed = ", ".join(sorted(SITE_PROFILE_FIELDS))
                    errors.append(f"{where}: profile_field must be one of {allowed}")
            else:
                if fact.profile_field is not None:
                    errors.append(f"{where}: profile_field is only for measure 'profile_text'")
                if not fact.unit:
                    errors.append(f"{where}: a counting fact needs a unit")
            for selector in fact.feeds:
                if not (
                    selector.activity_ids
                    or selector.movement_patterns
                    or selector.kinds
                    or selector.sports
                ):
                    errors.append(f"{where}: empty selector in feeds")
                for activity_id in selector.activity_ids:
                    if activity_id not in activities:
                        errors.append(f"{where}: unknown activity '{activity_id}'")
                for pattern in selector.movement_patterns:
                    if pattern not in patterns:
                        errors.append(f"{where}: unknown movement pattern '{pattern}'")
    return sites


def load_knowledge_base(kb_dir: Path = DEFAULT_KB_DIR) -> KnowledgeBase:
    version_raw = _read_yaml(kb_dir / "version.yaml")
    version = str(version_raw["version"])
    regions = _load_named(kb_dir / "body_regions.yaml", "body_regions")
    load_types = _load_named(kb_dir / "load_types.yaml", "load_types")
    patterns = _load_patterns(kb_dir / "movement_patterns.yaml")

    activities: dict[str, ActivityDefinition] = {}
    alias_index: dict[str, str] = {}
    errors: list[str] = []

    structures = _load_structures(kb_dir / "structures.yaml", regions, errors)
    body_areas, region_to_area = _load_body_areas(kb_dir / "body_areas.yaml", regions, errors)
    for entry in patterns.values():
        where = f"movement_patterns.yaml:{entry.id}"
        for structure_id, factor in entry.structure_emphasis.items():
            if structure_id not in structures:
                errors.append(f"{where}: unknown structure '{structure_id}'")
            if factor not in STRUCTURE_EMPHASIS_FACTORS:
                allowed = ", ".join(str(f) for f in sorted(STRUCTURE_EMPHASIS_FACTORS))
                errors.append(
                    f"{where}: structure_emphasis for '{structure_id}' is {factor}; "
                    f"allowed values are {allowed}"
                )
        if entry.structure_emphasis and not entry.structure_emphasis_evidence:
            errors.append(f"{where}: structure_emphasis needs structure_emphasis_evidence")

    for path in sorted((kb_dir / "activities").glob("*.yaml")):
        file = ActivityFile.model_validate(_read_yaml(path))
        for act in file.activities:
            where = f"{path.name}:{act.id}"
            if act.id in activities:
                errors.append(f"{where}: duplicate activity id")
            activities[act.id] = act
            for pattern in act.movement_patterns:
                if pattern not in patterns:
                    errors.append(f"{where}: unknown movement pattern '{pattern}'")
            for region, weights in act.regions.items():
                if region not in regions:
                    errors.append(f"{where}: unknown body region '{region}'")
                if not weights:
                    errors.append(f"{where}: region '{region}' has no load types")
                for load_type in weights:
                    if load_type not in load_types:
                        errors.append(f"{where}: unknown load type '{load_type}'")
            if act.dominant_side_share is not None and not UPPER_LIMB_REGIONS & act.regions.keys():
                errors.append(
                    f"{where}: dominant_side_share is set but the entry loads none of "
                    f"{', '.join(sorted(UPPER_LIMB_REGIONS))}"
                )
            if act.dominant_side_share is not None and act.sport is not Sport.TENNIS:
                # docs/LOAD_MODEL.md section 8.2: the engine ignores shares on non-tennis entries
                errors.append(
                    f"{where}: dominant_side_share is set on a '{act.sport.value}' entry; "
                    "only tennis entries may carry it"
                )
            for alias in [act.id.replace("_", " "), act.name, *act.aliases]:
                key = normalize_alias(alias)
                if not key:
                    errors.append(f"{where}: empty alias")
                    continue
                existing = alias_index.get(key)
                if existing is not None and existing != act.id:
                    errors.append(f"{where}: alias '{alias}' already used by '{existing}'")
                alias_index[key] = act.id

    sites = _load_sites(kb_dir / "sites.yaml", activities, patterns, errors)

    if errors:
        raise KnowledgeBaseError("Invalid knowledge base:\n- " + "\n- ".join(errors))

    return KnowledgeBase(
        version=version,
        body_regions=regions,
        load_types=load_types,
        movement_patterns=patterns,
        activities=activities,
        alias_index=alias_index,
        structures=structures,
        sites=sites,
        body_areas=body_areas,
        region_to_area=region_to_area,
    )


@lru_cache(maxsize=1)
def get_knowledge_base() -> KnowledgeBase:
    """Process-wide cached knowledge base (FastAPI dependency)."""
    return load_knowledge_base()
