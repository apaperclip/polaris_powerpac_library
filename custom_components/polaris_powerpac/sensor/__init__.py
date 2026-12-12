"""Sensor platform for polaris_powerpac."""

from typing import TYPE_CHECKING

from .book_status import async_track_books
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
    entry.async_on_unload(async_track_books(hass, entry, async_add_entities))
