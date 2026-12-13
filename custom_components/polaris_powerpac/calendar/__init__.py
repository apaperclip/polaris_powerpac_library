"""Calendar platform for polaris_powerpac: the books' journeys, one entry per book and one per stage."""

from typing import TYPE_CHECKING

from .books import ENTITY_DESCRIPTIONS, PolarisPowerpacBooksCalendar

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
    """Set up both calendars, kept side by side while the two styles are compared."""
    async_add_entities(
        PolarisPowerpacBooksCalendar(entry.runtime_data.coordinator, description) for description in ENTITY_DESCRIPTIONS
    )
