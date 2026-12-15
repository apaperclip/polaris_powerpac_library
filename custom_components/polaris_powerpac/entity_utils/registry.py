"""Entity registry helpers."""

from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.const import BOOK_KEY_SUFFIX, DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

if TYPE_CHECKING:
    from collections.abc import Iterable

    from custom_components.polaris_powerpac.tracking import Journey
    from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant


@callback
def async_remove_entity(hass: HomeAssistant, platform: str, unique_id: str) -> None:
    """Remove an entity an option turned off, so it does not stay behind as unavailable."""
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(platform, DOMAIN, unique_id):
        registry.async_remove(entity_id)


@callback
def async_book_entity_ids(hass: HomeAssistant, entry_id: str, journeys: Iterable[Journey]) -> list[str]:
    """
    Find the status sensors of some books, keeping their order.

    Returns:
        The entity IDs of the books that have a status sensor.

    """
    registry = er.async_get(hass)
    return [
        entity_id
        for journey in journeys
        if (entity_id := registry.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_{journey.id}{BOOK_KEY_SUFFIX}"))
    ]


@callback
def async_follow_book_sensors(hass: HomeAssistant, write_state: CALLBACK_TYPE) -> CALLBACK_TYPE:
    """
    Rewrite an entity that lists book sensors whenever a sensor is added to, renamed in or removed from the registry.

    Platforms are set up one after another, so a list can be written before the book sensors it names exist.

    Returns:
        The callback that stops following.

    """

    @callback
    def _is_sensor(event_data: er.EventEntityRegistryUpdatedData) -> bool:
        return event_data[ATTR_ENTITY_ID].startswith("sensor.")

    @callback
    def _changed(_event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        write_state()

    return hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _changed, event_filter=_is_sensor)
