"""Provider tokens encrypted at rest (docs/INTEGRATIONS.md section 7).

Fernet (AES-128-CBC + HMAC-SHA256, from `cryptography`) under `PROVIDER_TOKEN_KEY`. Several
comma-separated keys rotate: the first encrypts, every key decrypts (`MultiFernet`). Without a
key, development and test use one ephemeral key per process (tokens stored with it become
unreadable after a restart); deployed environments refuse to start without one when a provider
is enabled (`app.core.config.Settings`). Nothing here ever logs or `repr`s a token or a key.
"""

import threading

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import Settings


class TokenUnreadableError(Exception):
    """A stored token cannot be decrypted with the configured key(s)."""


class TokenCipher:
    def __init__(self, keys: list[bytes]) -> None:
        if not keys:
            raise ValueError("at least one key is required")
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    def __repr__(self) -> str:
        return "TokenCipher(<redacted>)"

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, ValueError):
            raise TokenUnreadableError() from None


_EPHEMERAL_KEY: bytes | None = None
_EPHEMERAL_LOCK = threading.Lock()


def _ephemeral_key() -> bytes:
    global _EPHEMERAL_KEY
    with _EPHEMERAL_LOCK:
        if _EPHEMERAL_KEY is None:
            _EPHEMERAL_KEY = Fernet.generate_key()
        return _EPHEMERAL_KEY


def build_token_cipher(settings: Settings) -> TokenCipher:
    """The cipher for `settings`: the configured key(s), else (development and test only; the
    settings validation refuses a deployed environment without a key when a provider is
    enabled) the process's ephemeral key."""
    if settings.provider_token_key is not None:
        keys = [
            part.strip().encode("ascii")
            for part in settings.provider_token_key.get_secret_value().split(",")
        ]
        return TokenCipher(keys)
    return TokenCipher([_ephemeral_key()])
