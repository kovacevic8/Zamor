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
from app.integrations.fake_garmin import FAKE_API_HOST, FakeGarmin
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.garmin import GarminEndpoints, GarminProvider
from app.integrations.http import ProviderHttpClient
from app.integrations.whoop import WhoopEndpoints, WhoopProvider

AnyProvider = WhoopProvider | GarminProvider


@dataclass
class ProviderRegistry:
    whoop: WhoopProvider
    cipher: TokenCipher
    fake_whoop: FakeWhoop | None = None
    """The in-process fake WHOOP server (fake mode and tests), else None."""
    garmin: GarminProvider | None = None
    fake_garmin: FakeGarmin | None = None
    """The in-process fake Garmin server (fake mode and tests), else None."""

    def __repr__(self) -> str:
        return (
            f"ProviderRegistry(whoop={self.whoop!r}, garmin={self.garmin!r}, "
            f"fake={self.fake_whoop is not None or self.fake_garmin is not None})"
        )

    def get(self, name: ProviderName) -> AnyProvider | None:
        """The adapter for `name`, or None when it has none."""
        if name == "whoop":
            return self.whoop
        if name == "garmin":
            return self.garmin
        return None

    def enabled(self, name: ProviderName) -> bool:
        provider = self.get(name)
        return provider is not None and provider.enabled

    def close(self) -> None:
        self.whoop.http.close()
        if self.garmin is not None:
            self.garmin.http.close()


def build_providers(
    settings: Settings,
    *,
    transport: httpx2.BaseTransport | None = None,
    fake_whoop: FakeWhoop | None = None,
    fake_garmin: FakeGarmin | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> ProviderRegistry:
    """Adapters from `settings`. `INTEGRATIONS_FAKE` (development and test only) or an explicit
    `fake_whoop` / `fake_garmin` routes that provider to the in-process fake with its fixed fake
    credentials; otherwise a provider is enabled only when its credentials are set. `sleep` and
    `clock` (monotonic seconds) are injectable for tests."""
    if fake_whoop is None and settings.integrations_fake:
        fake_whoop = FakeWhoop()
    if fake_garmin is None and settings.integrations_fake:
        fake_garmin = FakeGarmin()
    transport_override = transport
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
            clock=clock,
        ),
        max_pages=settings.integration_max_pages,
    )
    return ProviderRegistry(
        whoop=whoop,
        cipher=build_token_cipher(settings),
        fake_whoop=fake_whoop,
        garmin=_build_garmin(settings, transport_override, fake_garmin, sleep),
        fake_garmin=fake_garmin,
    )


def _build_garmin(
    settings: Settings,
    transport: httpx2.BaseTransport | None,
    fake: FakeGarmin | None,
    sleep: Callable[[float], None],
) -> GarminProvider:
    if fake is not None:
        client_id: str | None = fake.client_id
        client_secret: SecretStr | None = SecretStr(fake.client_secret)
        path_secret: SecretStr | None = SecretStr(fake.webhook_path_secret)
        transport = fake.transport()
        enabled = True
    else:
        client_id = settings.garmin_client_id
        client_secret = settings.garmin_client_secret
        path_secret = settings.garmin_webhook_path_secret
        enabled = client_id is not None and client_secret is not None and path_secret is not None
    return GarminProvider(
        enabled=enabled,
        client_id=client_id,
        client_secret=client_secret,
        webhook_path_secret=path_secret,
        required_permissions=frozenset(
            part.strip() for part in settings.garmin_required_permissions.split(",") if part.strip()
        ),
        endpoints=GarminEndpoints(
            authorize_url=(
                "/api/v1/fake-providers/garmin/authorize"
                if settings.integrations_fake
                else settings.garmin_authorize_url
            ),
            token_url=settings.garmin_token_url,
            api_base_url=(
                f"https://{FAKE_API_HOST}" if fake is not None else settings.garmin_api_base_url
            ),
        ),
        http=ProviderHttpClient(
            timeout_seconds=settings.integration_http_timeout_seconds,
            transport=transport,
            sleep=sleep,
        ),
    )
