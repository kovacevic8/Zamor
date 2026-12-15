"""Outgoing email: one provider-agnostic sender and the account emails' templates
(docs/ARCHITECTURE.md "Email", docs/DEPLOYMENT.md "Email"; launch-final default 1).

Backends (`EMAIL_BACKEND`):

- `smtp`: `smtplib` with STARTTLS (`SMTP_STARTTLS`, port 587) or implicit TLS (`SMTP_SSL`, port
  465), a connect/read timeout, `EMAIL_FROM` and an optional `EMAIL_REPLY_TO`. Required in
  production.
- `console`: development and the staging smoke test. Logs the template name and a short hash of
  the recipient only: never the address, the link or the token.
- `memory`: tests. Keeps every message in `outbox` (refused outside development and test).

Messages are plain text plus a minimal HTML part: no images, no tracking pixels, no remote
resources, and no athlete data beyond what the email is about. Copy is short, neutral and safe
for readers aged 13 and up.

Nothing in this module logs a recipient address, a link or a token. Delivery failures are
logged by exception class name only (`deliver`), never with the message.
"""

import hashlib
import hmac
import html
import logging
import secrets
import smtplib
import ssl
import threading
from dataclasses import dataclass, field
from email.message import EmailMessage as MimeMessage
from email.utils import formatdate, make_msgid
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)

PRODUCT_NAME = "Zamor"


@dataclass(frozen=True)
class OutgoingEmail:
    """One message. `template` names the template (logged); `link` is kept only so tests can
    follow it, and is never logged."""

    to: str
    subject: str
    text: str
    html: str
    template: str
    link: str | None = None

    def __repr__(self) -> str:  # never the address, the body or the link
        return f"OutgoingEmail(template={self.template!r})"


class EmailSendError(RuntimeError):
    """A message could not be handed to the mail server. Carries no address or content."""


class EmailSender(Protocol):
    def send(self, message: OutgoingEmail) -> None:
        """Hand `message` to the transport or raise (any exception counts as a failure)."""


def recipient_hash(address: str, key: bytes) -> str:
    """A short keyed hash (HMAC-SHA256) of the lowercased address, for correlating console log
    lines in development. Keyed so a log line cannot be checked against a guessed address
    without the key (final review)."""
    digest = hmac.new(key, address.strip().lower().encode(), hashlib.sha256).hexdigest()
    return digest[:12]


_CONSOLE_KEY_LABEL = b"athleteos/console-email-recipient/v1"


def console_key(settings: Settings) -> bytes:
    """The console backend's key: derived from `RATE_LIMIT_PEPPER` (else `JWT_SECRET`) under its
    own label, never the secret itself."""
    secret = settings.rate_limit_pepper or settings.jwt_secret
    return hmac.new(secret.get_secret_value().encode(), _CONSOLE_KEY_LABEL, hashlib.sha256).digest()


class ConsoleEmailSender:
    """Development: logs that a message would be sent (template and keyed recipient hash only).
    Without a key, a random one per process (hashes still correlate within one run)."""

    def __init__(self, key: bytes | None = None) -> None:
        self._key = key if key is not None else secrets.token_bytes(32)

    def send(self, message: OutgoingEmail) -> None:
        logger.info(
            "email (console backend, not sent) template=%s to_hash=%s",
            message.template,
            recipient_hash(message.to, self._key),
        )


@dataclass
class InMemoryEmailSender:
    """Tests: keeps every message. `fail_with` makes the next sends raise (failure paths)."""

    outbox: list[OutgoingEmail] = field(default_factory=list)
    fail_with: type[Exception] | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def send(self, message: OutgoingEmail) -> None:
        if self.fail_with is not None:
            raise self.fail_with("simulated email failure")
        with self._lock:
            self.outbox.append(message)

    def to(self, address: str) -> list[OutgoingEmail]:
        return [m for m in self.outbox if m.to == address.lower()]

    def clear(self) -> None:
        with self._lock:
            self.outbox.clear()


class SmtpEmailSender:
    """SMTP with TLS. One connection per message (account emails are rare)."""

    def __init__(self, settings: Settings) -> None:
        if settings.smtp_host is None or settings.email_from is None:
            raise ValueError("SMTP_HOST and EMAIL_FROM must be set for EMAIL_BACKEND=smtp")
        self._host = settings.smtp_host
        self._port = settings.smtp_port
        self._username = settings.smtp_username
        self._password = settings.smtp_password
        self._starttls = settings.smtp_starttls
        self._ssl = settings.smtp_ssl
        self._timeout = settings.smtp_timeout_seconds
        self._from = settings.email_from
        self._reply_to = settings.email_reply_to

    def _mime(self, message: OutgoingEmail) -> MimeMessage:
        mime = MimeMessage()
        mime["From"] = self._from
        mime["To"] = message.to
        mime["Subject"] = message.subject
        mime["Date"] = formatdate(localtime=False, usegmt=True)
        mime["Message-ID"] = make_msgid(domain=self._from.rsplit("@", 1)[-1].strip("> "))
        if self._reply_to:
            mime["Reply-To"] = self._reply_to
        mime["Auto-Submitted"] = "auto-generated"
        mime.set_content(message.text)
        mime.add_alternative(message.html, subtype="html")
        return mime

    def send(self, message: OutgoingEmail) -> None:
        context = ssl.create_default_context()
        mime = self._mime(message)
        client: smtplib.SMTP
        if self._ssl:
            client = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout, context=context
            )
        else:
            client = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with client:
            if self._starttls and not self._ssl:
                client.starttls(context=context)
            if self._username is not None and self._password is not None:
                client.login(self._username, self._password.get_secret_value())
            client.send_message(mime)


def build_email_sender(settings: Settings) -> EmailSender:
    """The configured backend (`Settings` has already refused unsafe combinations)."""
    if settings.email_backend == "smtp":
        return SmtpEmailSender(settings)
    if settings.email_backend == "memory":
        return InMemoryEmailSender()
    return ConsoleEmailSender(console_key(settings))


def deliver(sender: EmailSender, messages: list[OutgoingEmail]) -> bool:
    """Send each message; True when all were handed over. A failure is logged by template and
    exception class name only and never raised: an email must not break the request that caused
    it (callers that must report it, such as resend-verification, check the result)."""
    ok = True
    for message in messages:
        try:
            sender.send(message)
        except Exception as error:
            ok = False
            logger.warning(
                "email not sent template=%s error=%s", message.template, type(error).__name__
            )
    return ok


# --- templates ---------------------------------------------------------------------------------


def _html(paragraphs: list[str], link: str | None = None, link_label: str | None = None) -> str:
    """A minimal HTML part: escaped paragraphs and at most one plain link. No images, styles
    from remote hosts or tracking."""
    parts = [f"<p>{html.escape(text)}</p>" for text in paragraphs]
    if link is not None:
        label = html.escape(link_label or link)
        parts.insert(1, f'<p><a href="{html.escape(link, quote=True)}">{label}</a></p>')
    body = "\n".join(parts)
    return (
        '<!doctype html>\n<html><head><meta charset="utf-8"></head>'
        f'<body style="font-family: sans-serif; line-height: 1.5;">\n{body}\n</body></html>\n'
    )


def _text(paragraphs: list[str], link: str | None = None) -> str:
    lines = list(paragraphs)
    if link is not None:
        lines.insert(1, link)
    return "\n\n".join(lines) + "\n"


def _footer() -> str:
    return f"This is an automatic message from {PRODUCT_NAME}. You don't need to reply."


def verification_email(to: str, link: str) -> OutgoingEmail:
    paragraphs = [
        f"Please confirm this email address for your {PRODUCT_NAME} account:",
        "The link works once and expires in 24 hours. If you didn't create an account, you can "
        "ignore this email.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Confirm your email for {PRODUCT_NAME}",
        text=_text(paragraphs, link),
        html=_html(paragraphs, link, "Confirm email"),
        template="verify_email",
        link=link,
    )


def password_reset_email(to: str, link: str) -> OutgoingEmail:
    paragraphs = [
        f"Someone asked to reset the password for your {PRODUCT_NAME} account. To choose a new "
        "password, open this link:",
        "The link works once and expires in 30 minutes. If you didn't ask for this, you can "
        "ignore this email; your password stays the same.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Reset your {PRODUCT_NAME} password",
        text=_text(paragraphs, link),
        html=_html(paragraphs, link, "Reset password"),
        template="reset_password",
        link=link,
    )


def email_change_confirm_email(to: str, link: str) -> OutgoingEmail:
    paragraphs = [
        f"Please confirm that you want to use this email address for your {PRODUCT_NAME} account:",
        "The link works once and expires in 24 hours. If you didn't ask for this, you can "
        "ignore this email and nothing will change.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Confirm your new email for {PRODUCT_NAME}",
        text=_text(paragraphs, link),
        html=_html(paragraphs, link, "Confirm new email"),
        template="change_email_confirm",
        link=link,
    )


def email_change_notice_email(to: str) -> OutgoingEmail:
    paragraphs = [
        f"Someone asked to change the email address of your {PRODUCT_NAME} account to a "
        "different address. Nothing changes unless the new address is confirmed.",
        "If this wasn't you, please change your password in Settings.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Email change requested for your {PRODUCT_NAME} account",
        text=_text(paragraphs),
        html=_html(paragraphs),
        template="change_email_notice",
    )


def password_changed_email(to: str) -> OutgoingEmail:
    paragraphs = [
        f"The password for your {PRODUCT_NAME} account was just changed, and you were signed "
        "out on other devices.",
        "If this wasn't you, please reset your password from the sign-in page.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Your {PRODUCT_NAME} password was changed",
        text=_text(paragraphs),
        html=_html(paragraphs),
        template="password_changed",
    )


def grant_invitation_email(to: str, link: str) -> OutgoingEmail:
    """Launch final L3: sent only to an address that already belongs to a verified adult account
    (never to an unknown address). Names no one and carries no data: who shares what is shown
    in the app, after sign-in."""
    paragraphs = [
        f"Someone would like to share some of their training information with you on "
        f"{PRODUCT_NAME}. Open the app to see who it is and to accept or decline:",
        "Nothing is shared with you until you accept. If you don't recognise the person, you "
        "can decline.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"Someone wants to share with you on {PRODUCT_NAME}",
        text=_text(paragraphs, link),
        html=_html(paragraphs, link, f"Open {PRODUCT_NAME}"),
        template="grant_invitation",
        link=link,
    )


def team_invitation_email(to: str, link: str) -> OutgoingEmail:
    """Phase 7b: sent only to an address that already belongs to a verified adult account (never
    to an unknown, unverified or under-18 address). Names no person, organization or team and
    carries no data: the invitation is shown in the app, after sign-in."""
    paragraphs = [
        f"You've been invited to join a team on {PRODUCT_NAME}. Open the app to see the "
        "invitation and to accept or decline:",
        "Joining a team shows your name and role to the team. None of your training, "
        "wellness or health information is shared unless you choose to share it. If you "
        "don't recognise the invitation, you can decline.",
        _footer(),
    ]
    return OutgoingEmail(
        to=to,
        subject=f"You've been invited to a team on {PRODUCT_NAME}",
        text=_text(paragraphs, link),
        html=_html(paragraphs, link, f"Open {PRODUCT_NAME}"),
        template="team_invitation",
        link=link,
    )
