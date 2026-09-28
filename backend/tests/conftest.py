from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.knowledge.loader import load_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.main import create_app


@pytest.fixture(scope="session")
def kb() -> KnowledgeBase:
    return load_knowledge_base()


@pytest.fixture()
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


def make_activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "side to side hitting",
        "canonical_id": "tennis_side_to_side_drill",
        "kind": "sport_drill",
        "duration_min": 5,
        "intensity": "high",
        "confidence": 0.8,
    }
    base.update(overrides)
    return base


def make_session(
    activities: list[dict[str, Any]] | None = None, **overrides: Any
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "tennis",
        "activities": activities if activities is not None else [make_activity()],
        "overall_confidence": 0.8,
    }
    base.update(overrides)
    return base
