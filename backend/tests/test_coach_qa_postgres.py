"""Ask Zamor's daily limit under concurrency, on the migrated Postgres schema (`make test-db`;
FAILS rather than skips when DATABASE_URL is not Postgres).

Two asks that both pass the classifier at the same moment must not both get past a limit of one:
the count and the reservation happen under a lock on the athlete row."""

import threading
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, CoachQAAudit
from app.knowledge.loader import load_knowledge_base
from app.parser.client import FakeLLMClient
from app.services import coach_qa as coach_qa_service
from tests.test_edge_phase6_postgres import NOW, _athlete, _cleanup, _race, pg  # noqa: F401
from tests.test_migrations import postgres_url  # noqa: F401

pytestmark = pytest.mark.postgres

ANSWER = {
    "status": "answered",
    "paragraphs": [
        {"text": "Your primary sport is in the cited profile.", "citations": ["p.primary_sport"]}
    ],
}


def test_concurrent_asks_cannot_pass_the_daily_limit(
    pg: Engine,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(pg) as db:
        athlete = _athlete(db)
        athlete.ai_coach_opt_in = True
        db.commit()
        athlete_id = athlete.id
    kb = load_knowledge_base()
    barrier = threading.Barrier(2, timeout=5)
    real = coach_qa_service.classify_question

    def gated(question: str) -> Any:
        result = real(question)
        barrier.wait()  # both asks have passed the opt-in check and the classifier
        return result

    monkeypatch.setattr(coach_qa_service, "classify_question", gated)

    def ask(db: Session, athlete: Athlete) -> None:
        coach_qa_service.ask(
            db, athlete, "What is my main sport?", FakeLLMClient([ANSWER]), kb, NOW, 1
        )

    try:
        outcomes = _race(pg, athlete_id, [ask, ask])
        assert sorted(outcomes, key=str) == [429, "ok"], outcomes
        with Session(pg) as db:
            rows = db.scalar(
                select(func.count()).select_from(CoachQAAudit)
                .where(CoachQAAudit.athlete_id == athlete_id, CoachQAAudit.attempts > 0)
            )  # fmt: skip
        assert rows == 1
    finally:
        _cleanup(pg, athlete_id)
