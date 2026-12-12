"""Sensor entity for polaris_powerpac."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import Event, callback
from homeassistant.helpers import entity_registry as er

if TYPE_CHECKING:
    from aiopolaris_powerpac import Journey

    from custom_components.polaris_powerpac.coordinator import LibraryData
    from homeassistant.helpers.typing import StateType

# The unique ID suffix of a book's status sensor: `{entry_id}_{journey_id}_status`.
BOOK_KEY_SUFFIX = "_status"


@dataclass(frozen=True, kw_only=True)
class PolarisPowerpacSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor and how to read it from the coordinator's data."""

    value_fn: Callable[[LibraryData], StateType | date | datetime]
    attributes_fn: Callable[[LibraryData], Mapping[str, Any]] | None = None
    # For a count sensor: the books it counts. Its state is their number, and it lists their status sensors.
    books_fn: Callable[[LibraryData], list[Journey]] | None = None


class PolarisPowerpacSensor(SensorEntity, PolarisPowerpacEntity):
    """Sensor backed by one value of the coordinator's data."""

    entity_description: PolarisPowerpacSensorEntityDescription

    async def async_added_to_hass(self) -> None:
        """Follow the card's book sensors coming and going, when this sensor lists them."""
        await super().async_added_to_hass()
        if self.entity_description.books_fn is not None:
            self.async_on_remove(
                self.hass.bus.async_listen(
                    er.EVENT_ENTITY_REGISTRY_UPDATED,
                    self._async_book_sensors_changed,
                    event_filter=self._is_book_sensor_event,
                ),
            )

    @callback
    def _is_book_sensor_event(self, event_data: er.EventEntityRegistryUpdatedData) -> bool:
        return event_data[ATTR_ENTITY_ID].startswith("sensor.")

    @callback
    def _async_book_sensors_changed(self, _event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return the value read from the coordinator's data."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return the attributes read from the coordinator's data, if the sensor has any."""
        if self.entity_description.books_fn is not None:
            return {ATTR_ENTITY_ID: self._book_entity_ids()}
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)

    def _book_entity_ids(self) -> list[str]:
        """Return the status sensors of the counted books, in the order the library lists them."""
        assert self.entity_description.books_fn is not None
        registry = er.async_get(self.hass)
        prefix = f"{self.coordinator.config_entry.entry_id}_"
        return [
            entity_id
            for journey in self.entity_description.books_fn(self.coordinator.data)
            if (entity_id := registry.async_get_entity_id("sensor", DOMAIN, f"{prefix}{journey.id}{BOOK_KEY_SUFFIX}"))
        ]
