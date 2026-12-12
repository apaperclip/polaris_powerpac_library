"""Tests for the entities the example integration exposes."""

from unittest.mock import AsyncMock

from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.api import PolarisPowerpacApiClientError
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant


async def test_entities_read_the_coordinator_payload(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """Every entity takes its state from the payload the client built."""
    # seed = 1 * 47 + 1 * 13 = 60
    assert hass.states.get("sensor.demo_filter_life_remaining").state == "40"


async def test_entities_go_unavailable_when_the_poll_fails(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    mock_api: AsyncMock,
) -> None:
    """A failed refresh makes the entities unavailable rather than stale."""
    mock_api.side_effect = PolarisPowerpacApiClientError("boom")

    await init_integration.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.demo_filter_life_remaining").state == STATE_UNAVAILABLE
