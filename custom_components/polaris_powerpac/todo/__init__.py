"""To-do list platform for polaris_powerpac: the card's books, checked out and requested."""

from typing import TYPE_CHECKING

from .books import ENTITY_DESCRIPTIONS, PolarisPowerpacBooksTodoList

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
    """Set up the Checked out and Requested lists."""
    async_add_entities(
        PolarisPowerpacBooksTodoList(entry.runtime_data.coordinator, description) for description in ENTITY_DESCRIPTIONS
    )
