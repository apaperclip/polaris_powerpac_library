"""Base entity class for polaris_powerpac."""

from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.const import ATTRIBUTION
from custom_components.polaris_powerpac.coordinator import PolarisPowerpacDataUpdateCoordinator
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

if TYPE_CHECKING:
    from homeassistant.helpers.entity import EntityDescription


class PolarisPowerpacEntity(CoordinatorEntity[PolarisPowerpacDataUpdateCoordinator]):
    """
    Base entity providing device info, unique ID and attribution.

    One device per config entry, which is one library card. The unique ID is `{entry_id}_{key}`: the card number
    behind the entry's own unique ID is personal data and stays out of the entity registry.
    """

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: PolarisPowerpacDataUpdateCoordinator,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    coordinator.config_entry.domain,
                    coordinator.config_entry.entry_id,
                ),
            },
            name=coordinator.config_entry.title,
            manufacturer="Clarivate",
            model="Polaris PowerPAC",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.client.base_url,
        )
