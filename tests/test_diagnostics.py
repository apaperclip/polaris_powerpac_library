"""Tests for the diagnostics download."""

import json

from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.diagnostics import async_get_config_entry_diagnostics
from homeassistant.core import HomeAssistant


async def test_diagnostics_hide_the_card_and_the_cardholder(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """Card number, PIN, catalog address, the card's hash and the cardholder's name never leave Home Assistant."""
    diagnostics = await async_get_config_entry_diagnostics(hass, init_integration)
    text = json.dumps(diagnostics, default=str)

    for secret in (
        init_integration.data["card_number"],
        init_integration.data["pin"] and f'"{init_integration.data["pin"]}"',
        "catalog.example.org",
        init_integration.unique_id,
        "Jane",
    ):
        assert secret not in text

    assert diagnostics["checks"]["last_scope"] == "full"
    assert diagnostics["catalog"]["has_library_code"] is True
    assert diagnostics["tracker"]["version"] == 1
