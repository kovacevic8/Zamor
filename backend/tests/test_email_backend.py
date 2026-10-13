"""Launch final F-1: the email sender (`app.core.email`) and its settings (default 1)."""

import hashlib
import logging
import re
import ssl
from typing import Any, ClassVar

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.email import (
    ConsoleEmailSender,
    InMemoryEmailSender,
    OutgoingEmail,
    SmtpEmailSender,
    build_email_sender,
    deliver,
    email_change_confirm_email,
    email_change_notice_email,
    password_changed_email,
    password_reset_email,
    recipient_hash,
    verification_email,
)
from app.safety.language import find_violations
from tests.test_config import deployed_env, make_settings

LINK = "https://zamor.example/verify-email#token=secret-token-value"
TEMPLATES = [
    verification_email("ana@example.com", LINK),
    password_reset_email("ana@example.com", LINK),
    email_change_confirm_email("ana@example.com", LINK),
    email_change_notice_email("ana@example.com"),
    password_changed_email("ana@example.com"),
]


# --- templates ---------------------------------------------------------------------------------


@pytest.mark.parametrize("message", TEMPLATES, ids=lambda m: m.template)
def test_templates_are_plain_safe_and_untracked(message: OutgoingEmail) -> None:
    assert find_violations(message.subject) == []
    assert find_violations(message.text) == []
    assert "<img" not in message.html.lower()
    assert "<script" not in message.html.lower()
    assert "src=" not in message.html.lower()
    assert "<link" not in message.html.lower()
    urls = set(re.findall(r"https?://[^\s\"<]+", message.text + message.html))
    assert urls <= ({message.link} if message.link else set())
    assert len(message.text) < 600
    assert "Zamor" in message.subject


def test_link_templates_carry_the_link_and_notices_carry_none() -> None:
    for message in TEMPLATES[:3]:
        assert message.link == LINK and LINK in message.text and LINK in message.html
    for message in TEMPLATES[3:]:
        assert message.link is None


def test_html_part_escapes_the_link() -> None:
    message = verification_email("a@example.com", 'https://x.example/v#token="><script>')
    assert "<script>" not in message.html
    assert "&lt;script&gt;" in message.html or "&quot;&gt;&lt;script&gt;" in message.html


def test_repr_never_shows_address_or_link() -> None:
    text = repr(TEMPLATES[0])
    assert "ana@example.com" not in text and "token" not in text


# --- backends ----------------------------------------------------------------------------------


def test_console_backend_logs_template_and_hash_only(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        ConsoleEmailSender(b"k" * 32).send(TEMPLATES[0])
    assert "template=verify_email" in caplog.text
    assert recipient_hash("ana@example.com", b"k" * 32) in caplog.text
    # Keyed: another key gives another hash, and no plain SHA-256 of the address appears.
    assert recipient_hash("ana@example.com", b"x" * 32) not in caplog.text
    plain = hashlib.sha256(b"ana@example.com").hexdigest()[:12]
    assert plain not in caplog.text
    for secret in ("ana@example.com", LINK, "secret-token-value"):
        assert secret not in caplog.text


def test_deliver_logs_failures_by_class_name_and_keeps_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Flaky:
        def __init__(self) -> None:
            self.sent: list[OutgoingEmail] = []

        def send(self, message: OutgoingEmail) -> None:
            if message.template == "verify_email":
                raise OSError(f"cannot reach mail server for {message.to} {message.link}")
            self.sent.append(message)

    sender = Flaky()
    with caplog.at_level(logging.WARNING):
        ok = deliver(sender, [TEMPLATES[0], TEMPLATES[4]])
    assert ok is False
    assert [m.template for m in sender.sent] == ["password_changed"]
    assert "email not sent template=verify_email error=OSError" in caplog.text
    assert "ana@example.com" not in caplog.text and "secret-token-value" not in caplog.text


def test_in_memory_backend_filters_by_recipient() -> None:
    sender = InMemoryEmailSender()
    assert deliver(sender, TEMPLATES[:2]) is True
    assert len(sender.to("ANA@example.com")) == 2
    sender.clear()
    assert sender.outbox == []


class FakeSMTP:
    instances: ClassVar[list["FakeSMTP"]] = []

    def __init__(self, host: str, port: int, timeout: float, context: Any = None) -> None:
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.calls: list[str] = []
        self.messages: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *_args: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: ssl.SSLContext) -> None:
        assert isinstance(context, ssl.SSLContext)
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.calls.append(f"login:{username}:{password}")

    def send_message(self, message: Any) -> None:
        self.calls.append("send")
        self.messages.append(message)


def _smtp_settings(**updates: Any) -> Settings:
    base = {
        "email_backend": "smtp",
        "smtp_host": "smtp.mail.example",
        "smtp_port": 587,
        "smtp_username": "mailer",
        "email_from": "Zamor <no-reply@zamor.example>",
        "email_reply_to": "support@zamor.example",
        "smtp_timeout_seconds": 7.0,
    }
    base.update(updates)
    settings = get_settings().model_copy(update=base)
    return settings


def test_smtp_backend_uses_starttls_login_timeout_and_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import SecretStr

    FakeSMTP.instances.clear()
    monkeypatch.setattr("app.core.email.smtplib.SMTP", FakeSMTP)
    settings = _smtp_settings(smtp_password=SecretStr("pw"))
    sender = build_email_sender(settings)
    assert isinstance(sender, SmtpEmailSender)
    sender.send(TEMPLATES[1])
    [client] = FakeSMTP.instances
    assert (client.host, client.port, client.timeout) == ("smtp.mail.example", 587, 7.0)
    assert client.calls == ["starttls", "login:mailer:pw", "send", "quit"]
    mime = client.messages[0]
    assert mime["From"] == "Zamor <no-reply@zamor.example>"
    assert mime["To"] == "ana@example.com"
    assert mime["Reply-To"] == "support@zamor.example"
    assert mime["Auto-Submitted"] == "auto-generated"
    kinds = [part.get_content_type() for part in mime.iter_parts()]
    assert kinds == ["text/plain", "text/html"]


def test_smtp_backend_implicit_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSMTP.instances.clear()
    monkeypatch.setattr("app.core.email.smtplib.SMTP_SSL", FakeSMTP)
    settings = _smtp_settings(smtp_ssl=True, smtp_starttls=False, smtp_port=465, smtp_username=None)
    build_email_sender(settings).send(TEMPLATES[0])
    [client] = FakeSMTP.instances
    assert client.port == 465 and isinstance(client.context, ssl.SSLContext)
    assert client.calls == ["send", "quit"]  # no STARTTLS on an implicit-TLS connection


def test_build_email_sender_by_backend() -> None:
    base = get_settings()
    assert isinstance(
        build_email_sender(base.model_copy(update={"email_backend": "console"})),
        ConsoleEmailSender,
    )
    assert isinstance(
        build_email_sender(base.model_copy(update={"email_backend": "memory"})),
        InMemoryEmailSender,
    )


# --- settings ----------------------------------------------------------------------------------


def test_production_with_smtp_settings_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    settings = make_settings()
    assert settings.email_backend == "smtp"


@pytest.mark.parametrize("backend", ["console", "memory"])
def test_production_refuses_non_smtp_backends(
    monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("EMAIL_BACKEND", backend)
    with pytest.raises(ValidationError, match="EMAIL_BACKEND must be smtp when APP_ENV=production"):
        make_settings()


def test_staging_allows_console_but_never_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch, "staging")
    monkeypatch.setenv("EMAIL_BACKEND", "console")
    assert make_settings().email_backend == "console"
    monkeypatch.setenv("EMAIL_BACKEND", "memory")
    with pytest.raises(ValidationError, match="EMAIL_BACKEND=memory is not allowed"):
        make_settings()


@pytest.mark.parametrize(
    ("unset", "message"),
    [("SMTP_HOST", "SMTP_HOST must be set"), ("EMAIL_FROM", "EMAIL_FROM must be set")],
)
def test_smtp_requires_host_and_from(
    monkeypatch: pytest.MonkeyPatch, unset: str, message: str
) -> None:
    deployed_env(monkeypatch)
    monkeypatch.delenv(unset)
    with pytest.raises(ValidationError, match=message):
        make_settings()


@pytest.mark.parametrize("name", ["SMTP_HOST", "SMTP_PASSWORD", "EMAIL_FROM", "SMTP_USERNAME"])
def test_production_refuses_placeholder_email_settings_without_echo(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("SMTP_USERNAME", "mailer")
    monkeypatch.setenv("SMTP_PASSWORD", "a-real-smtp-password")
    monkeypatch.setenv(name, "REPLACE_ME_sentinel_value")
    with pytest.raises(ValidationError) as info:
        make_settings()
    assert f"{name} must not be a placeholder value" in str(info.value)
    assert "sentinel_value" not in str(info.value)


def test_starttls_and_ssl_together_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_STARTTLS", "true")
    monkeypatch.setenv("SMTP_SSL", "true")
    with pytest.raises(ValidationError, match="cannot both be true"):
        make_settings()


def test_deployed_smtp_without_tls_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    monkeypatch.setenv("SMTP_SSL", "false")
    with pytest.raises(ValidationError, match="SMTP_STARTTLS or SMTP_SSL must be true"):
        make_settings()


def test_username_without_password_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_USERNAME", "mailer")
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    with pytest.raises(ValidationError, match="SMTP_PASSWORD must be set"):
        make_settings()


def test_production_needs_an_https_public_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    deployed_env(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://zamor.example")
    with pytest.raises(ValidationError, match="PUBLIC_BASE_URL must be the public https origin"):
        make_settings()


def test_smtp_password_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-sentinel-password")
    settings = make_settings()
    assert "smtp-sentinel-password" not in repr(settings)
