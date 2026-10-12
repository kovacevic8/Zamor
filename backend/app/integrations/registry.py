"""The app's provider adapters, built once from `Settings` (`create_app` stores them on
`app.state.providers`, like the rate limiters). Tests build their own with a fake transport."""

import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx2
from pydantic import SecretStr

from app.core.config import Settings
from app.integrations.base import ProviderName
from app.integrations.crypto import TokenCipher, build_token_cipher
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.http import ProviderHttpClient
from app.integrations.whoop import WhoopEndpoints, WhoopProvider


@dataclass
class ProviderRegistry:
    whoop: WhoopProvider
    cipher: TokenCipher
    fake_whoop: FakeWhoop | None = None
    """The in-process fake WHOOP server (fake mode and tests), else None."""

    def __repr__(self) -> str:
        return f"ProviderRegistry(whoop={self.whoop!r}, fake={self.fake_whoop is not None})"

    def get(self, name: ProviderName) -> WhoopProvider | None:
        """The adapter for `name`, or None when it has none yet (Garmin until J3)."""
        return self.whoop if name == "whoop" else None

    def enabled(self, name: ProviderName) -> bool:
        provider = self.get(name)
        return provider is not None and provider.enabled

    def close(self) -> None:
        self.whoop.http.close()


def build_providers(
    settings: Settings,
    *,
    transport: httpx2.BaseTransport | None = None,
    fake_whoop: FakeWhoop | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> ProviderRegistry:
    """Adapters from `settings`. `INTEGRATIONS_FAKE` (development and test only) or an explicit
    `fake_whoop` routes WHOOP to the in-process fake with its fixed fake credentials; otherwise
    WHOOP is enabled only when its client id and secret are set."""
    if fake_whoop is None and settings.integrations_fake:
        fake_whoop = FakeWhoop()
    if fake_whoop is not None:
        client_id: str | None = fake_whoop.client_id
        client_secret: SecretStr | None = SecretStr(fake_whoop.client_secret)
        transport = fake_whoop.transport()
        enabled = True
    else:
        client_id = settings.whoop_client_id
        client_secret = settings.whoop_client_secret
        enabled = settings.whoop_enabled
    whoop = WhoopProvider(
        enabled=enabled,
        client_id=client_id,
        client_secret=client_secret,
        scopes=settings.whoop_scopes,
        endpoints=WhoopEndpoints(
            authorize_url=(
                "/api/v1/fake-providers/whoop/authorize"
                if settings.integrations_fake
                else settings.whoop_authorize_url
            ),
            token_url=settings.whoop_token_url,
            api_base_url=settings.whoop_api_base_url,
        ),
        http=ProviderHttpClient(
            timeout_seconds=settings.integration_http_timeout_seconds,
            transport=transport,
            sleep=sleep,
        ),
        max_pages=settings.integration_max_pages,
    )
    return ProviderRegistry(whoop=whoop, cipher=build_token_cipher(settings), fake_whoop=fake_whoop)
