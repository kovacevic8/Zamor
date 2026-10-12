"""Phase 6 T1: account export (AC6.6) and account deletion (AC6.7).

docs/API.md "Account", docs/DATA_MODEL.md "Account export and deletion", docs/PROGRESS.md Phase
6 defaults 6 and 7. Rows are seeded directly (`tests.account_seed.seed_world`) so every table of
the metadata holds a row about the target; the clock is injected through `get_now`.
"""

import contextlib
import csv
import io
import json
import re
import zipfile
import zlib
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Table, delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models import (
    AccessLogEntry,
    Grant,
    GuardianInvite,
    PlannedSession,
    User,
    anonymise_access_log_viewer,
)
from app.knowledge.models import KnowledgeBase
from app.services import account_export
from app.services.account_export import (
    DROPPED_COLUMNS,
    EXPORTED_TABLES,
    NOT_EXPORTED,
    TABLE_EXPORTS,
    csv_cell,
    pdf_text,
)
from tests.account_seed import (
    FORMULA_NOTE,
    INVITE_CODE_HASH,
    MINOR_DOB,
    NOW,
    OTHER_INVITE_CODE_HASH,
    PASSWORD,
    PASSWORD_HASH,
    TARGET_TEXT,
    UNSEEDED_TABLES,
    Person,
    World,
    make_person,
    seed_world,
)
from tests.conftest import make_client

EXPORT = "/api/v1/account/export"
DELETE = "/api/v1/account/delete"
ME = "/api/v1/auth/me"


# --- fixtures -------------------------------------------------------------------------------


@pytest.fixture()
def clocked_app(fastapi_app: FastAPI) -> FastAPI:
    fastapi_app.dependency_overrides[get_now] = lambda: NOW
    return fastapi_app


@pytest.fixture()
def world(session_factory: sessionmaker[Session]) -> World:
    with session_factory() as db:
        return seed_world(db)


def _token(person: Person) -> str:
    return create_access_token(person.user_id, 0, get_settings())


@pytest.fixture()
def login(clocked_app: FastAPI) -> Iterator[Any]:
    clients: list[TestClient] = []

    def _login(person: Person) -> TestClient:
        client = make_client(clocked_app)
        client.__enter__()
        clients.append(client)
        client.cookies.set(get_settings().cookie_name, _token(person), domain="testserver.local")
        return client

    yield _login
    for client in clients:
        client.__exit__(None, None, None)


def _person_columns(table: Table) -> list[str]:
    return [
        column.name
        for column in table.c
        if any(fk.column.table.name in {"users", "athletes"} for fk in column.foreign_keys)
    ]


# --- registry coverage (AC6.6) ---------------------------------------------------------------


def test_every_table_is_exported_or_explicitly_excluded() -> None:
    tables = set(Base.metadata.tables)
    assert EXPORTED_TABLES.isdisjoint(NOT_EXPORTED)
    missing = tables - EXPORTED_TABLES - set(NOT_EXPORTED)
    assert missing == set(), f"add these tables to TABLE_EXPORTS or NOT_EXPORTED: {missing}"
    assert set(NOT_EXPORTED) <= tables  # no stale exclusions
    assert tables >= EXPORTED_TABLES
    assert set(account_export.TABLE_LABELS) == EXPORTED_TABLES  # every table named in the PDF


def test_every_table_referencing_a_user_or_athlete_is_handled() -> None:
    """The narrower rule from the plan: every table with a column referencing `users.id` or
    `athletes.id` directly is exported, or excluded with a reason (only the profile tables)."""
    for name, table in Base.metadata.tables.items():
        if _person_columns(table):
            assert name in EXPORTED_TABLES or name in {"users", "athletes"}, name
    for reason in NOT_EXPORTED.values():
        assert reason.strip()


def test_seed_covers_every_table(world: World) -> None:
    """The coverage tests below are only as good as the seed: a new table must get a row here."""
    assert set(Base.metadata.tables) - UNSEEDED_TABLES <= world.seeded_tables


# --- JSON export ----------------------------------------------------------------------------


def _export(client: TestClient, fmt: str) -> Any:
    return client.get(EXPORT, params={"format": fmt})


def test_json_export_has_every_table_with_the_targets_rows(world: World, login: Any) -> None:
    client = login(world.target)
    res = _export(client, "json")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("application/json")
    assert (
        res.headers["content-disposition"] == 'attachment; filename="zamor-export-2026-10-11.json"'
    )
    assert res.headers["cache-control"] == "no-store"
    doc = res.json()
    assert doc["export_version"] == "1"
    assert doc["generated_at"] == NOW.isoformat()
    assert doc["engine_version"] and doc["kb_version"]
    assert set(doc["tables"]) == EXPORTED_TABLES
    assert doc["profile"]["email"] == world.target.email
    assert doc["profile"]["display_name"] == "Target"
    for name in EXPORTED_TABLES:
        exported_ids = {row["id"] for row in doc["tables"][name]}
        expected = {str(i) for i in world.target_rows.get(name, set()) - world.deleted_not_exported}
        assert expected <= exported_ids, name
        assert doc["tables"][name], f"{name} exported no rows"
    # Rows about other people's own data are not in it.
    other_sessions = {str(i) for i in world.kept_rows["sessions"]}
    assert not other_sessions & {row["id"] for row in doc["tables"]["sessions"]}
    # The athlete's own text is there (their parse run is not scrubbed).
    assert doc["tables"]["parse_runs"][0]["input_text"] == TARGET_TEXT
    assert doc["tables"]["sessions"][0]["notes"] == FORMULA_NOTE


def test_json_export_names_other_people_by_display_name_only(world: World, login: Any) -> None:
    client = login(world.target)
    body = _export(client, "json").text
    doc = json.loads(body)
    for person in (world.coach, world.guardian, world.minor, world.other):
        assert person.email not in body
        assert str(person.user_id) not in body
        assert str(person.athlete_id) not in body
    assert PASSWORD_HASH not in body
    assert "password_hash" not in body and "token_version" not in body
    assert INVITE_CODE_HASH not in body and OTHER_INVITE_CODE_HASH not in body
    assert "code_hash" not in body
    grants = {row["direction"]: row for row in doc["tables"]["grants"]}
    assert grants["made"]["grantee_display_name"] == "Coachy"
    assert grants["received"]["owner_athlete_display_name"] == "Otto"
    links = {row["your_role"]: row for row in doc["tables"]["guardian_links"]}
    assert links["minor"]["guardian_display_name"] == "Guardo"
    assert links["guardian"]["minor_athlete_display_name"] == "Minnie"
    log = doc["tables"]["access_log"]
    assert [(row["viewer_display_name"], row["role"]) for row in log] == [("Coachy", "coach")]
    assert doc["tables"]["group_plans"][0]["coach_display_name"] == "Target"


def test_export_of_another_user_does_not_include_the_target(world: World, login: Any) -> None:
    body = _export(login(world.other), "json").text
    assert world.target.email not in body
    assert TARGET_TEXT not in body
    assert PASSWORD_HASH not in body


def test_scrubbed_parse_run_text_is_not_exported(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    from app.db.models import ParseRun

    with session_factory() as db:
        run = db.scalar(select(ParseRun).where(ParseRun.athlete_id == world.target.athlete_id))
        assert run is not None
        run.input_text = None
        run.raw_output = None
        run.scrubbed_at = NOW
        db.commit()
    doc = _export(login(world.target), "json").json()
    row = doc["tables"]["parse_runs"][0]
    assert row["input_text"] is None and row["raw_output"] is None
    assert row["scrubbed_at"] is not None


def test_minor_can_export(login: Any, session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        minor = make_person(db, "Teen", MINOR_DOB)
        db.commit()
    for fmt in ("json", "csv", "pdf"):
        assert _export(login(minor), fmt).status_code == 200, fmt
    doc = _export(login(minor), "json").json()
    assert doc["profile"]["is_minor"] is True


def test_export_requires_login(client: TestClient) -> None:
    assert client.get(EXPORT).status_code == 401


def test_unknown_format_is_422(world: World, login: Any) -> None:
    assert _export(login(world.target), "xml").status_code == 422


def test_export_is_rate_limited_per_user(world: World, login: Any) -> None:
    client = login(world.target)
    for _ in range(5):
        assert _export(client, "json").status_code == 200
    res = _export(client, "pdf")
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["retry-after"]) >= 1
    # Another user has their own bucket.
    assert _export(login(world.other), "json").status_code == 200


def test_export_logs_no_content(world: World, login: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("DEBUG"):
        for fmt in ("json", "csv", "pdf"):
            assert _export(login(world.target), fmt).status_code == 200
    text = caplog.text
    assert world.target.email not in text
    assert TARGET_TEXT not in text
    assert "Target" not in text


# --- CSV export -----------------------------------------------------------------------------


def _unzip(content: bytes) -> dict[str, list[dict[str, str]]]:
    files: dict[str, list[dict[str, str]]] = {}
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        for name in zf.namelist():
            text = zf.read(name).decode("utf-8")
            files[name] = list(csv.DictReader(io.StringIO(text)))
    return files


def test_csv_export_is_a_zip_with_one_file_per_table(world: World, login: Any) -> None:
    res = _export(login(world.target), "csv")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    assert res.headers["content-disposition"].endswith('zamor-export-2026-10-11.zip"')
    files = _unzip(res.content)
    assert set(files) == {"export_info.csv", "profile.csv"} | {f"{t}.csv" for t in EXPORTED_TABLES}
    assert files["profile.csv"][0]["email"] == world.target.email
    assert files["export_info.csv"][0]["export_version"] == "1"
    for spec in TABLE_EXPORTS:
        rows = files[f"{spec.name}.csv"]
        assert rows, spec.name
        assert list(rows[0]) == account_export.output_columns(spec)
        expected = {
            str(i) for i in world.target_rows.get(spec.name, set()) - world.deleted_not_exported
        }
        assert expected <= {row["id"] for row in rows}
    raw = res.content
    for person in (world.coach, world.guardian, world.minor, world.other):
        assert person.email.encode() not in raw
    for name in files:
        for row in files[name]:
            for value in row.values():
                assert PASSWORD_HASH not in value
                assert INVITE_CODE_HASH not in value


def test_csv_guards_against_formula_injection(world: World, login: Any) -> None:
    files = _unzip(_export(login(world.target), "csv").content)
    assert files["sessions.csv"][0]["notes"] == "'" + FORMULA_NOTE
    assert files["tournaments.csv"][0]["name"] == "'@Club Open"
    assert files["equipment.csv"][0]["name"] == "'+Main racket"
    assert files["wellness_checkins.csv"][0]["note"] == "'-private wellness note"
    # Numbers and JSON values are written as they are.
    assert files["sessions.csv"][0]["duration_min"] == "60.0"
    assert json.loads(files["activities.csv"][0]["assumptions"]) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("+SUM(A1)", "'+SUM(A1)"),
        ("-2+3", "'-2+3"),
        ("@cmd", "'@cmd"),
        ("\tx", "'\tx"),
        ("\rx", "'\rx"),
        ("plain", "plain"),
        (-5, "-5"),
        (-1.5, "-1.5"),
        (True, "true"),
        (None, ""),
        ({"a": "=x"}, '{"a": "=x"}'),
    ],
)
def test_csv_cell(value: Any, expected: str) -> None:
    assert csv_cell(value) == expected


# --- PDF export -----------------------------------------------------------------------------


def _pdf_text(content: bytes) -> str:
    """The text drawn in a PDF made by fpdf2: inflate every content stream."""
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", content, re.DOTALL):
        data = match.group(1)
        with contextlib.suppress(zlib.error):
            data = zlib.decompress(data)
        chunks.append(data.decode("latin-1"))
    return "\n".join(chunks).replace("\\(", "(").replace("\\)", ")")


def test_pdf_export_is_a_readable_summary(world: World, login: Any, kb: KnowledgeBase) -> None:
    res = _export(login(world.target), "pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.headers["content-disposition"].endswith('zamor-export-2026-10-11.pdf"')
    assert res.content.startswith(b"%PDF-")
    text = _pdf_text(res.content)
    for expected in (
        "Zamor data export",
        "Profile",
        "Target",
        "Sessions in the last 12 weeks",
        "2026-10-05",
        kb.activities["tennis_side_to_side_drill"].name,
        "Estimated load",
        "(AU)",
        "Estimated 360",
        "not a medical measurement",
    ):
        assert expected in text, expected
    for person in (world.coach, world.guardian, world.minor, world.other):
        assert person.email not in text
    assert TARGET_TEXT not in text  # a summary: no raw parse text


def test_pdf_copy_passes_the_safety_checker() -> None:
    from app.safety.language import find_violations

    for text in (account_export.PDF_LOAD_NOTE, *account_export.TABLE_LABELS.values()):
        assert find_violations(text) == [], text


def test_pdf_text_is_latin_1_safe() -> None:
    assert pdf_text("Čačak — “Open” …") == 'Cacak - "Open" ...'
    assert pdf_text("Zürich") == "Zürich"
    assert pdf_text("网球") == "??"
    assert pdf_text("a\nb") == "a b"


def test_pdf_with_unicode_names_and_no_sessions(
    login: Any, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        person = make_person(db, "Ćiro 网")
        db.commit()
    res = _export(login(person), "pdf")
    assert res.status_code == 200
    assert "No sessions logged in this period." in _pdf_text(res.content)


# --- deletion: request validation and re-authentication (AC6.7) -----------------------------


def _counts(db: Session) -> dict[str, int]:
    return {
        name: db.scalar(select(func.count()).select_from(table)) or 0
        for name, table in Base.metadata.tables.items()
    }


def test_delete_with_wrong_password_is_401_and_deletes_nothing(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        before = _counts(db)
    client = login(world.target)
    res = client.post(DELETE, json={"password": "wrong password", "confirm": "DELETE"})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "invalid_credentials"
    with session_factory() as db:
        after = _counts(db)
    # The failed attempt is counted against the login limiter (per email and per IP); nothing
    # else changes.
    assert after.pop("rate_limit_events") == before.pop("rate_limit_events") + 2
    assert after == before
    assert client.get(ME).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"password": PASSWORD, "confirm": "delete"},
        {"password": PASSWORD, "confirm": "DELETE "},
        {"password": PASSWORD, "confirm": "yes"},
        {"password": PASSWORD},
        {"confirm": "DELETE"},
        {"password": "", "confirm": "DELETE"},
        {"password": PASSWORD, "confirm": "DELETE", "extra": 1},
    ],
)
def test_delete_without_exact_confirmation_is_422_without_echo(
    world: World, login: Any, session_factory: sessionmaker[Session], body: dict[str, Any]
) -> None:
    client = login(world.target)
    res = client.post(DELETE, json=body)
    assert res.status_code == 422
    assert PASSWORD not in res.text
    assert "yes" not in res.text and '"delete"' not in res.text
    for entry in res.json()["detail"]:
        assert set(entry) == {"loc", "msg", "type"}
    with session_factory() as db:
        assert db.get(User, world.target.user_id) is not None


def test_delete_requires_login(client: TestClient) -> None:
    assert client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"}).status_code == 401


def test_delete_password_attempts_are_rate_limited_like_login(world: World, login: Any) -> None:
    client = login(world.target)
    attempts = get_settings().login_rate_limit_attempts
    for _ in range(attempts):
        res = client.post(DELETE, json={"password": "nope nope", "confirm": "DELETE"})
        assert res.status_code == 401
    res = client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    # The account's login is locked by the same bucket.
    login_res = client.post(
        "/api/v1/auth/login", json={"email": world.target.email, "password": PASSWORD}
    )
    assert login_res.status_code == 429
    assert client.get(ME).status_code == 200  # nothing was deleted


# --- deletion: the account goes ------------------------------------------------------------


def _delete(client: TestClient) -> Any:
    return client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})


def test_delete_clears_the_cookie_and_the_old_cookie_no_longer_works(
    world: World, login: Any, clocked_app: FastAPI
) -> None:
    client = login(world.target)
    old_token = _token(world.target)
    res = _delete(client)
    assert res.status_code == 204
    assert res.content == b""
    set_cookie = res.headers["set-cookie"]
    assert set_cookie.startswith(f"{get_settings().cookie_name}=")
    assert "Max-Age=0" in set_cookie or "expires=" in set_cookie.lower()
    assert client.get(ME).status_code == 401
    with make_client(clocked_app) as replay:
        replay.cookies.set(get_settings().cookie_name, old_token, domain="testserver.local")
        assert replay.get(ME).status_code == 401
        assert replay.get(EXPORT).status_code == 401
        assert _delete(replay).status_code == 401
    login_res = client.post(
        "/api/v1/auth/login", json={"email": world.target.email, "password": PASSWORD}
    )
    assert login_res.status_code == 401


def test_deletion_coverage_no_row_about_the_target_remains(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    """AC6.7 coverage: after deletion no row in any table references the target's user or
    athlete id (introspected), every row seeded about them is gone, and every other person's
    row is still there. The only rows that mention the deletion are anonymised access-log rows
    (viewer NULL), which reference neither id."""
    assert _delete(login(world.target)).status_code == 204
    target_ids = {world.target.user_id, world.target.athlete_id}
    with session_factory() as db:
        for name, table in Base.metadata.tables.items():
            for column in _person_columns(table):
                hits = db.scalar(
                    select(func.count()).select_from(table).where(table.c[column].in_(target_ids))
                )
                assert hits == 0, f"{name}.{column} still references the deleted account"
            if "id" not in table.c:
                continue
            gone = world.target_rows.get(name, set())
            if gone:
                left = db.scalar(
                    select(func.count()).select_from(table).where(table.c.id.in_(gone))
                )
                assert left == 0, f"{name} keeps rows about the deleted account"
            kept = world.kept_rows.get(name, set())
            if kept:
                present = db.scalar(
                    select(func.count()).select_from(table).where(table.c.id.in_(kept))
                )
                assert present == len(kept), f"{name} lost other people's rows"
        # Nothing in any text column still carries the target's words.
        for name, table in Base.metadata.tables.items():
            for row in db.execute(select(table)):
                assert TARGET_TEXT not in repr(tuple(row)), name


def test_deletion_anonymises_access_log_rows_where_the_target_was_the_viewer(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        before = db.get(AccessLogEntry, world.viewer_log_id)
        assert before is not None
        kept = (before.owner_athlete_id, before.category, before.endpoint, before.created_at)
    assert _delete(login(world.target)).status_code == 204
    with session_factory() as db:
        row = db.get(AccessLogEntry, world.viewer_log_id)
        assert row is not None
        assert row.viewer_user_id is None
        assert row.grant_id is None  # the grant to the deleted user went with them
        assert (row.owner_athlete_id, row.category, row.endpoint, row.created_at) == kept
    # The owner still sees the read, from "a deleted account" (null name).
    items = login(world.other).get("/api/v1/sharing/access-log").json()["items"]
    assert [(i["viewer_display_name"], i["category"]) for i in items] == [(None, "training")]


def test_deleting_a_guardian_returns_their_approvals_to_pending(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    assert _delete(login(world.target)).status_code == 204
    with session_factory() as db:
        approved = db.get(Grant, world.approved_grant_id)
        assert approved is not None
        assert approved.status == "pending_guardian"
        assert approved.guardian_approved_by_user_id is None
        assert approved.guardian_approved_at is None
        assert approved.updated_at == NOW
        revoked = db.get(Grant, world.revoked_grant_id)
        assert revoked is not None
        assert revoked.status == "revoked" and revoked.revoked_by_user_id is None
        invite = db.get(GuardianInvite, world.redeemed_invite_id)
        assert invite is not None
        assert invite.redeemed_by_user_id is None and invite.redeemed_at is not None


def test_deleting_a_coach_removes_open_proposals_and_keeps_answered_ones(
    world: World, login: Any, session_factory: sessionmaker[Session]
) -> None:
    assert _delete(login(world.target)).status_code == 204
    with session_factory() as db:
        assert db.get(PlannedSession, world.open_proposal_id) is None
        for proposal_id, status in (
            (world.accepted_proposal_id, "accepted"),
            (world.declined_proposal_id, "declined"),
        ):
            row = db.get(PlannedSession, proposal_id)
            assert row is not None
            assert row.status == status
            assert row.created_by_user_id is None and row.group_id is None
        accepted = db.get(PlannedSession, world.accepted_proposal_id)
        assert accepted is not None and accepted.accepted_session_id is not None


def test_a_minor_can_delete_their_own_account(
    login: Any, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        minor = make_person(db, "Teen", MINOR_DOB)
        guardian = make_person(db, "Parent")
        db.commit()
    client = login(minor)
    assert client.post("/api/v1/sharing/guardian-invites").status_code == 201
    assert _delete(client).status_code == 204
    with session_factory() as db:
        assert db.get(User, minor.user_id) is None
        assert db.get(User, guardian.user_id) is not None
        assert db.scalar(select(func.count()).select_from(GuardianInvite)) == 0


def test_deleting_one_account_never_touches_another_users_login(world: World, login: Any) -> None:
    other = login(world.other)
    assert _delete(login(world.target)).status_code == 204
    assert other.get(ME).status_code == 200
    assert _export(other, "json").status_code == 200


def test_there_is_no_route_that_deletes_another_persons_account(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    account_paths = {path: set(ops) for path, ops in spec["paths"].items() if "account" in path}
    assert account_paths == {"/api/v1/account/export": {"get"}, "/api/v1/account/delete": {"post"}}
    properties = spec["components"]["schemas"]["AccountDeleteRequest"]["properties"]
    assert set(properties) == {"password", "confirm"}  # no user or athlete id to target


def test_deletion_logs_ids_only(world: World, login: Any, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("DEBUG"):
        login(world.target).post(DELETE, json={"password": "wrong pass", "confirm": "DELETE"})
        assert _delete(login(world.target)).status_code == 204
    assert world.target.email not in caplog.text
    assert PASSWORD not in caplog.text and "wrong pass" not in caplog.text
    assert "account deleted" in caplog.text


# --- access_log stays append-only -----------------------------------------------------------


def test_access_log_bulk_update_and_delete_are_refused(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(update(AccessLogEntry).values(category="load"))
        db.rollback()
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(update(AccessLogEntry).values(viewer_user_id=None))
        db.rollback()
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(delete(AccessLogEntry))
        db.rollback()
        row = db.get(AccessLogEntry, world.viewer_log_id)
        assert row is not None
        row.category = "load"
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()
        db.rollback()
        row = db.get(AccessLogEntry, world.viewer_log_id)
        assert row is not None
        db.delete(row)
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()


def test_anonymise_access_log_viewer_only_clears_the_viewer(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        assert anonymise_access_log_viewer(db, world.target.user_id) == 1
        db.commit()
        row = db.get(AccessLogEntry, world.viewer_log_id)
        assert row is not None
        assert row.viewer_user_id is None
        assert row.grant_id is not None  # only the viewer is cleared
        assert row.category == "training"
        others = db.scalars(
            select(AccessLogEntry).where(AccessLogEntry.id != world.viewer_log_id)
        ).all()
        assert all(other.viewer_user_id is not None for other in others)


def test_dropped_columns_exist() -> None:
    """A renamed secret column must not silently start being exported."""
    for table, column in DROPPED_COLUMNS:
        assert column in Base.metadata.tables[table].c
