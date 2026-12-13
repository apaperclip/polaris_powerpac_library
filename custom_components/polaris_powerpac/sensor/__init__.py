"""Sensor platform for polaris_powerpac."""

from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.entity_utils.registry import async_remove_entity
from custom_components.polaris_powerpac.utils.blocking import block_overdue_days
from homeassistant.const import Platform

from .book_status import async_track_books
from .checkouts_blocked import ENTITY_DESCRIPTION as BLOCKED_FROM, PolarisPowerpacCheckoutsBlockedFromSensor
from .entity import PolarisPowerpacSensor
from .last_check import ENTITY_DESCRIPTIONS as LAST_CHECK_DESCRIPTIONS
from .summary import ENTITY_DESCRIPTIONS as SUMMARY_DESCRIPTIONS

# Read-only platform: the coordinator already serializes the fetch.
PARALLEL_UPDATES = 0

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

ENTITY_DESCRIPTIONS = (*SUMMARY_DESCRIPTIONS, *LAST_CHECK_DESCRIPTIONS)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    async_add_entities(
        PolarisPowerpacSensor(entry.runtime_data.coordinator, description) for description in ENTITY_DESCRIPTIONS
    )
    if block_overdue_days(entry.options) > 0:
        async_add_entities([PolarisPowerpacCheckoutsBlockedFromSensor(entry.runtime_data.coordinator, BLOCKED_FROM)])
    else:
        async_remove_entity(hass, Platform.SENSOR, f"{entry.entry_id}_{BLOCKED_FROM.key}")
    entry.async_on_unload(async_track_books(hass, entry, async_add_entities))
