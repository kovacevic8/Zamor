"""Launch final F-7: the operator CLI (`python -m app.cli`, default 8). Output carries counts and
flags only: never the email address, names, athlete text, tokens or links."""

import json
import logging
import os
import stat
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli import main, write_private_file
from app.core.config import get_settings
from app.core.email import InMemoryEmailSender
from app.db.models import AccountDeletion, AuthToken, ProviderConnection, User
from app.integrations.registry import build_providers
from tests.account_seed import TARGET_TEXT, seed_world

FORBIDDEN_FRAGMENTS = ("@example.com", "Target", "#token=", "Coachy", TARGET_TEXT)


def _run(
    argv: list[str],
    session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    sender: InMemoryEmailSender | None = None,
) -> tuple[int, str]:
    with caplog.at_level(logging.DEBUG):
        code = main(
            argv,
            session_factory=session_factory,
            settings=get_settings(),
            sender=sender or InMemoryEmailSender(),
            providers=lambda: build_providers(get_settings()),
        )
    out = capsys.readouterr().out
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in out, fragment
        assert fragment not in caplog.text, fragment
    return code, out


def test_export_account_writes_a_0600_json_file_with_counts_only_output(
    session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    out_file = tmp_path / "export.json"
    code, out = _run(
        ["export-account", "--email", world.target.email.upper(), "--out", str(out_file)],
        session_factory,
        capsys,
        caplog,
    )
    assert code == 0, out
    assert out.startswith("status=success format=json")
    assert stat.S_IMODE(os.stat(out_file).st_mode) == 0o600
    document = json.loads(out_file.read_text(encoding="utf-8"))
    assert document["profile"]["email"] == world.target.email
    assert document["profile"]["email_verified_at"] is not None
    assert document["profile"]["terms_version"] == "0123456789ab"
    assert "token_hash" not in json.dumps(document)
    assert document["tables"]["auth_tokens"][0]["purpose"] == "change_email"


def test_export_refuses_to_overwrite_without_force(
    session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    out_file = tmp_path / "export.zip"
    out_file.write_bytes(b"old")
    out_file.chmod(0o644)
    argv = ["export-account", "--email", world.target.email, "--format", "csv", "--out"]
    code, out = _run([*argv, str(out_file)], session_factory, capsys, caplog)
    assert code == 1 and "file_exists" in out
    assert out_file.read_bytes() == b"old"
    code, out = _run([*argv, str(out_file), "--force"], session_factory, capsys, caplog)
    assert code == 0
    assert out_file.read_bytes()[:2] == b"PK"
    assert stat.S_IMODE(os.stat(out_file).st_mode) == 0o600


def test_write_private_file_creates_0600(tmp_path: Path) -> None:
    path = tmp_path / "x"
    write_private_file(path, b"data", force=False)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    with pytest.raises(FileExistsError):
        write_private_file(path, b"again", force=False)


def test_unknown_email_is_not_found_for_every_command(
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    for argv in (
        ["export-account", "--email", "nobody@example.com", "--out", str(tmp_path / "x.json")],
        ["delete-account", "--email", "nobody@example.com", "--confirm"],
        ["resend-verification", "--email", "nobody@example.com"],
        ["list-account-status", "--email", "nobody@example.com"],
    ):
        code, out = _run(argv, session_factory, capsys, caplog)
        assert (code, out.strip()) == (1, "status=not_found")
    assert not (tmp_path / "x.json").exists()


def test_delete_account_requires_confirm_then_erases_and_records_the_ledger(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    email = world.target.email
    code, out = _run(["delete-account", "--email", email], session_factory, capsys, caplog)
    assert code == 2 and "confirm_required" in out
    assert db_session.scalar(select(User.id).where(User.email == email)) is not None

    code, out = _run(
        ["delete-account", "--email", email, "--confirm"], session_factory, capsys, caplog
    )
    assert code == 0 and out.startswith("status=success accounts_deleted=1")
    db_session.expire_all()
    assert db_session.scalar(select(User.id).where(User.email == email)) is None
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(AuthToken)
            .where(AuthToken.user_id == world.target.user_id)
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(ProviderConnection)
            .where(ProviderConnection.athlete_id == world.target.athlete_id)
        )
        == 0
    )
    ledger = db_session.scalars(select(AccountDeletion.user_id)).all()
    assert ledger == [world.target.user_id]


def test_resend_verification_sends_only_to_unverified_accounts(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    sender = InMemoryEmailSender()
    argv = ["resend-verification", "--email", world.target.email]
    code, out = _run(argv, session_factory, capsys, caplog, sender)
    assert (code, out.strip()) == (0, "status=already_verified sent=0")
    assert sender.outbox == []

    user = db_session.get(User, world.target.user_id)
    assert user is not None
    user.email_verified_at = None
    db_session.commit()
    code, out = _run(argv, session_factory, capsys, caplog, sender)
    assert (code, out.strip()) == (0, "status=success sent=1")
    assert [m.template for m in sender.outbox] == ["verify_email"]
    assert sender.outbox[0].to == world.target.email

    sender.fail_with = ConnectionRefusedError
    code, out = _run(argv, session_factory, capsys, caplog, sender)
    assert (code, out.strip()) == (1, "status=failed sent=0")


def test_list_account_status_prints_flags_and_counts_only(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = seed_world(db_session)
    code, out = _run(
        ["list-account-status", "--email", world.target.email], session_factory, capsys, caplog
    )
    assert code == 0
    fields = dict(part.split("=", 1) for part in out.split())
    assert fields["status"] == "found"
    assert fields["verified"] == "true" and fields["minor"] == "false"
    assert int(fields["sessions"]) >= 1
    assert set(fields) == {
        "status",
        "active",
        "verified",
        "minor",
        "terms_accepted",
        "sessions",
        "wellness_checkins",
        "soreness_entries",
        "wearable_workouts",
        "recovery_metrics",
        "provider_connections",
        "grants_made",
        "grants_received",
        "guardian_links",
    }
    assert all(value.isdigit() or value in {"true", "false", "found"} for value in fields.values())


def test_missing_arguments_are_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["delete-account"])
    assert exit_info.value.code == 2
