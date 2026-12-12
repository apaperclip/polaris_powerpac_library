"""Binary sensor platform for polaris_powerpac."""

from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.entity_utils.registry import async_remove_entity
from custom_components.polaris_powerpac.utils.blocking import block_overdue_days
from homeassistant.const import Platform

from .checkouts_blocked import ENTITY_DESCRIPTION, PolarisPowerpacCheckoutsBlockedSensor

# Read-only platform: the coordinator already serializes the fetch.
PARALLEL_UPDATES = 0

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the checkouts blocked sensor when the card's library blocks overdue cards."""
    if block_overdue_days(entry.options) <= 0:
        async_remove_entity(hass, Platform.BINARY_SENSOR, f"{entry.entry_id}_{ENTITY_DESCRIPTION.key}")
        return
    async_add_entities([PolarisPowerpacCheckoutsBlockedSensor(entry.runtime_data.coordinator, ENTITY_DESCRIPTION)])
