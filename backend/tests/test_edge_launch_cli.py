"""L6 adversarial tests: the operator CLI (`python -m app.cli`, launch final F-7, default 8).

Complements `test_operator_cli.py`: address forms the API treats as the same account (IDN /
punycode, decomposed accents, case and spaces), a refused deletion that reveals nothing about
whether the account exists, a symlink or missing directory at `--out`, and nothing secret in
stdout or the log on any path.
"""

import logging
import os
import stat
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli import main
from app.core.config import get_settings
from app.core.email import InMemoryEmailSender
from app.core.security import hash_password
from app.db.models import Athlete, AuthToken, User
from app.integrations.registry import build_providers

STORED_IDN = "ana@ex\u00e4mple.com"
"""How the API stores `ana@xn--exmple-cua.com` (pydantic EmailStr normalises the domain)."""


def _account(db: Session, email: str, *, verified: bool = True) -> User:
    user = User(
        email=email,
        password_hash=hash_password("correct horse battery"),
        email_verified_at=datetime.now(UTC) if verified else None,
    )
    athlete = Athlete(
        user=user,
        display_name="Secret Name",
        date_of_birth=date(1990, 1, 1),
        is_minor=False,
        primary_sport="tennis",
        timezone="UTC",
        units="metric",
    )
    db.add_all([user, athlete])
    db.commit()
    return user


def _run(
    argv: list[str],
    factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    sender: InMemoryEmailSender | None = None,
) -> tuple[int, str]:
    with caplog.at_level(logging.DEBUG):
        code = main(
            argv,
            session_factory=factory,
            settings=get_settings(),
            sender=sender or InMemoryEmailSender(),
            providers=lambda: build_providers(get_settings()),
        )
    out = capsys.readouterr().out
    for secret in ("@", "Secret Name", "#token=", "token=", "correct horse"):
        assert secret not in out, secret
        assert secret not in caplog.text, secret
    return code, out


def test_the_api_stores_the_unicode_form_of_an_idn_address() -> None:
    from app.schemas.auth import PasswordResetRequest

    assert PasswordResetRequest(email="ana@xn--exmple-cua.com").email == STORED_IDN


@pytest.mark.parametrize(
    "typed",
    [
        "ana@xn--exmple-cua.com",  # punycode, as raw mail headers show it
        "ana@exa\u0308mple.com",  # decomposed umlaut, as some terminals paste it
    ],
)
def test_cli_finds_an_account_by_any_form_the_api_accepts(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    typed: str,
) -> None:
    """`--email` is normalised exactly like the request schemas (`NormalisedEmail`: IDNA
    domain to Unicode, NFKC, lower case) before the lookup, so an address copied from a support
    email's raw headers (punycode) or pasted with a decomposed accent finds the account (fixed
    after L6); a value that is not an address is a usage error."""
    _account(db_session, STORED_IDN)
    code, out = _run(["list-account-status", "--email", typed], session_factory, capsys, caplog)
    assert out.startswith("status=found"), out
    assert code == 0


def test_spaces_and_case_still_find_the_account(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _account(db_session, "bob@example.com")
    code, out = _run(
        ["list-account-status", "--email", "  BoB@Example.COM \t"], session_factory, capsys, caplog
    )
    assert code == 0 and out.startswith("status=found")


def test_delete_without_confirm_says_the_same_for_known_and_unknown_and_deletes_nothing(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _account(db_session, "bob@example.com")
    outputs = []
    for email in ("bob@example.com", "nobody@example.com"):
        outputs.append(_run(["delete-account", "--email", email], session_factory, capsys, caplog))
    assert outputs[0] == outputs[1]
    assert outputs[0][0] == 2
    assert db_session.scalar(select(func.count()).select_from(User)) == 1


def test_delete_with_a_wrong_email_deletes_nobody(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _account(db_session, "bob@example.com")
    for wrong in ("bob@example.co", "bob@example.com.", "bob+x@example.com", "%@example.com", "*"):
        code, out = _run(
            ["delete-account", "--email", wrong, "--confirm"], session_factory, capsys, caplog
        )
        assert code == 1 and out.strip() in {"status=not_found", "status=failed"}, (wrong, out)
    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(User)) == 1


def test_export_never_writes_through_a_symlink_without_force(
    session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _account(db_session, "bob@example.com")
    target = tmp_path / "elsewhere.txt"
    target.write_bytes(b"keep")
    target.chmod(0o644)
    link = tmp_path / "export.json"
    link.symlink_to(target)
    code, out = _run(
        ["export-account", "--email", "bob@example.com", "--out", str(link)],
        session_factory,
        capsys,
        caplog,
    )
    assert code == 1 and "file_exists" in out
    assert target.read_bytes() == b"keep"
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o644


def test_export_into_a_missing_directory_fails_cleanly(
    session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _account(db_session, "bob@example.com")
    out_file = tmp_path / "missing" / "export.json"
    code, out = _run(
        ["export-account", "--email", "bob@example.com", "--out", str(out_file)],
        session_factory,
        capsys,
        caplog,
    )
    assert (code, out.strip()) == (1, "status=failed")
    assert "FileNotFoundError" in caplog.text  # the error class only
    assert not out_file.exists()


def test_resend_prints_no_token_and_its_link_is_the_only_new_token(
    session_factory: sessionmaker[Session],
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    user = _account(db_session, "bob@example.com", verified=False)
    sender = InMemoryEmailSender()
    code, out = _run(
        ["resend-verification", "--email", "bob@example.com"],
        session_factory,
        capsys,
        caplog,
        sender,
    )
    assert (code, out.strip()) == (0, "status=success sent=1")
    (message,) = sender.outbox
    assert message.link is not None and "#token=" in message.link
    token = message.link.split("#token=", 1)[1]
    assert token not in out and token not in caplog.text
    db_session.expire_all()
    rows = db_session.scalars(select(AuthToken).where(AuthToken.user_id == user.id)).all()
    assert len(rows) == 1 and rows[0].purpose == "verify_email"
    assert token not in rows[0].token_hash
