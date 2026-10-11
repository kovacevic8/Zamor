"""Load and cross-validate the YAML knowledge base."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.knowledge.models import (
    UPPER_LIMB_REGIONS,
    ActivityDefinition,
    ActivityFile,
    KnowledgeBase,
    NamedEntry,
    normalize_alias,
)
from app.schemas.common import Sport

DEFAULT_KB_DIR = Path(__file__).resolve().parents[2] / "knowledge_base"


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


def load_knowledge_base(kb_dir: Path = DEFAULT_KB_DIR) -> KnowledgeBase:
    version_raw = _read_yaml(kb_dir / "version.yaml")
    version = str(version_raw["version"])
    regions = _load_named(kb_dir / "body_regions.yaml", "body_regions")
    load_types = _load_named(kb_dir / "load_types.yaml", "load_types")
    patterns = _load_named(kb_dir / "movement_patterns.yaml", "movement_patterns")

    activities: dict[str, ActivityDefinition] = {}
    alias_index: dict[str, str] = {}
    errors: list[str] = []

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

    if errors:
        raise KnowledgeBaseError("Invalid knowledge base:\n- " + "\n- ".join(errors))

    return KnowledgeBase(
        version=version,
        body_regions=regions,
        load_types=load_types,
        movement_patterns=patterns,
        activities=activities,
        alias_index=alias_index,
    )


@lru_cache(maxsize=1)
def get_knowledge_base() -> KnowledgeBase:
    """Process-wide cached knowledge base (FastAPI dependency)."""
    return load_knowledge_base()
