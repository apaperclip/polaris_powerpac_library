"""The last successful check sensor: how current the card's data is."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory

from .entity import PolarisPowerpacSensorEntityDescription

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.coordinator import LibraryData


def _attributes(data: LibraryData) -> Mapping[str, Any]:
    return {
        "scope": data.last_scope.value if data.last_scope else None,
        "last_full_check": data.last_full_check.isoformat() if data.last_full_check else None,
    }


ENTITY_DESCRIPTIONS: tuple[PolarisPowerpacSensorEntityDescription, ...] = (
    PolarisPowerpacSensorEntityDescription(
        key="last_successful_check",
        translation_key="last_successful_check",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.last_success,
        attributes_fn=_attributes,
    ),
)
