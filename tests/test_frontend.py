"""Tests for serving the dashboard strategy to the browser."""

from http import HTTPStatus
from typing import Any

from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.utils.frontend import fingerprint
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant


async def test_every_page_loads_the_fingerprinted_strategy_loader(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_client_no_auth: Any,
) -> None:
    """The loader is an extra module carrying the files' fingerprint, and both files are served from the integration."""
    version = fingerprint()
    loader = f"/{DOMAIN}/frontend/polaris-powerpac-strategy.js?v={version}"
    assert loader in hass.data[DATA_EXTRA_MODULE_URL].urls

    client = await hass_client_no_auth()
    response = await client.get(loader)
    assert response.status == HTTPStatus.OK
    loader_code = await response.text()
    assert "ll-strategy-dashboard-polaris-powerpac" in loader_code
    assert "ll-strategy-view-polaris-powerpac" in loader_code
    response = await client.get(f"/{DOMAIN}/frontend/polaris-powerpac-dashboard.js?v={version}")
    assert response.status == HTTPStatus.OK
    assert "export function generateView" in await response.text()


def test_the_fingerprint_changes_with_the_files(tmp_path: Any, monkeypatch: Any) -> None:
    """Any change to a frontend file gives a new address, so browsers never keep a stale copy."""
    (tmp_path / "a.js").write_text("one")
    monkeypatch.setattr("custom_components.polaris_powerpac.utils.frontend.FRONTEND_DIR", tmp_path)
    first = fingerprint()
    assert first == fingerprint()
    (tmp_path / "a.js").write_text("two")
    assert fingerprint() != first
