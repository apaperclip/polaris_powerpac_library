"""Tests for serving the dashboard strategy to the browser."""

from http import HTTPStatus
from typing import Any

from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_loaded_integration


async def test_every_page_loads_the_versioned_strategy_loader(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_client_no_auth: Any,
) -> None:
    """The loader is an extra module carrying the version, and both files are served from the integration."""
    version = async_get_loaded_integration(hass, DOMAIN).version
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
