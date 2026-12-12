"""Tests for the device and the entities every library card gets."""

from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er


async def test_last_successful_check_is_a_diagnostic_timestamp(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """The sensor shows when the catalog last answered, and how much that check read."""
    registry_entry = er.async_get(hass).async_get(
        er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{init_integration.entry_id}_last_successful_check")
        or ""
    )
    assert registry_entry is not None
    assert registry_entry.entity_category is EntityCategory.DIAGNOSTIC

    state = hass.states.get(registry_entry.entity_id)
    assert state is not None
    assert state.attributes["device_class"] == "timestamp"
    assert state.attributes["scope"] == "full"
    assert state.attributes["last_full_check"] is not None


async def test_the_card_is_a_service_device_named_after_the_entry(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """One service device per card, linking to the catalog."""
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, init_integration.entry_id), init_integration.entry_id
    )

    assert device is not None
    assert device.name == init_integration.title
    assert device.entry_type is dr.DeviceEntryType.SERVICE
    assert device.configuration_url == "https://catalog.example.org/polaris/"
