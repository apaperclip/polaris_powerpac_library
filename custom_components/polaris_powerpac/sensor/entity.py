"""Sensor entity for polaris_powerpac."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from homeassistant.components.sensor import SensorEntity, SensorEntityDescription

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.coordinator import LibraryData
    from homeassistant.helpers.typing import StateType


@dataclass(frozen=True, kw_only=True)
class PolarisPowerpacSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor and how to read it from the coordinator's data."""

    value_fn: Callable[[LibraryData], StateType | date | datetime]
    attributes_fn: Callable[[LibraryData], Mapping[str, Any]] | None = None


class PolarisPowerpacSensor(SensorEntity, PolarisPowerpacEntity):
    """Sensor backed by one value of the coordinator's data."""

    entity_description: PolarisPowerpacSensorEntityDescription
    # The book lists are bulk data for dashboards; recording them would bloat the history.
    _unrecorded_attributes = frozenset({"books"})

    @property
    def native_value(self) -> StateType | date | datetime:
        """Return the value read from the coordinator's data."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return the attributes read from the coordinator's data, if the sensor has any."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)
