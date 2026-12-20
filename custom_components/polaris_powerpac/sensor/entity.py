"""Sensor entity for polaris_powerpac."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.entity_utils.registry import async_book_entity_ids, async_follow_book_sensors
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.const import ATTR_ENTITY_ID

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.coordinator import LibraryData
    from custom_components.polaris_powerpac.tracking import Journey
    from homeassistant.helpers.typing import StateType


@dataclass(frozen=True, kw_only=True)
class PolarisPowerpacSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor and how to read it from the coordinator's data."""

    value_fn: Callable[[LibraryData], StateType | date | datetime]
    attributes_fn: Callable[[LibraryData], Mapping[str, Any]] | None = None
    # The books a sensor is about, whose status sensors it lists: a count sensor's books, or the ones due next.
    books_fn: Callable[[LibraryData], list[Journey]] | None = None


class PolarisPowerpacSensor(SensorEntity, PolarisPowerpacEntity):
    """Sensor backed by one value of the coordinator's data."""

    entity_description: PolarisPowerpacSensorEntityDescription

    async def async_added_to_hass(self) -> None:
        """Follow the card's book sensors coming and going, when this sensor lists them."""
        await super().async_added_to_hass()
        if self.entity_description.books_fn is not None:
            self.async_on_remove(async_follow_book_sensors(self.hass, self.async_write_ha_state))

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return the value read from the coordinator's data."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return the books' status sensors and the attributes read from the coordinator's data, if it has any."""
        attributes: dict[str, Any] = {}
        if self.entity_description.books_fn is not None:
            attributes[ATTR_ENTITY_ID] = self._book_entity_ids()
        if self.entity_description.attributes_fn is not None:
            attributes.update(self.entity_description.attributes_fn(self.coordinator.data))
        return attributes or None

    def _book_entity_ids(self) -> list[str]:
        """Return the status sensors of the sensor's books, in the order the library lists them."""
        assert self.entity_description.books_fn is not None
        return async_book_entity_ids(
            self.hass,
            self.coordinator.config_entry.entry_id,
            self.entity_description.books_fn(self.coordinator.data),
        )
