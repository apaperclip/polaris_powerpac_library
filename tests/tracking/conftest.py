"""Fixtures for the tracking tests: a fake Polaris PowerPAC site on localhost, served by aiohttp."""

from collections.abc import Awaitable, Callable
from typing import Any

from aiopolaris_powerpac import client
import pytest

from .fake_catalog import CTX, FakeCatalog

type CatalogFixture = tuple[FakeCatalog, str, Any]


@pytest.fixture(autouse=True)
def _no_request_pacing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests talk to a local fake server; don't wait between requests."""
    monkeypatch.setattr(client, "DEFAULT_REQUEST_INTERVAL", 0.0)


@pytest.fixture(autouse=True)
def _local_server_sockets(socket_enabled: None) -> None:
    """Let the fake catalog listen; Home Assistant's test plugin still allows connections to 127.0.0.1 only."""


@pytest.fixture
async def catalog(aiohttp_server: Any) -> CatalogFixture:
    """Return the fake catalog, its URL with the ctx parameter, and the server."""
    fake = FakeCatalog()
    server = await aiohttp_server(fake.app())
    return fake, f"{server.make_url('/polaris/default.aspx')}?ctx={CTX}", server


@pytest.fixture
async def catalog_factory(aiohttp_server: Any) -> Callable[..., Awaitable[CatalogFixture]]:
    """Return an async callable that starts a fake catalog with the given FakeCatalog options."""

    async def make(**kw: Any) -> CatalogFixture:
        fake = FakeCatalog(**kw)
        server = await aiohttp_server(fake.app())
        return fake, f"{server.make_url('/polaris/default.aspx')}?ctx={CTX}", server

    return make
