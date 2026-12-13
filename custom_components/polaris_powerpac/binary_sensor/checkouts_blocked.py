"""Checkouts blocked: on while a book is overdue long enough for the library to block new checkouts."""

from collections.abc import Mapping
from typing import Any

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.entity_utils.registry import async_book_entity_ids, async_follow_book_sensors
from custom_components.polaris_powerpac.utils.blocking import block_date, block_overdue_days, blocking_books
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import ATTR_ENTITY_ID

ENTITY_DESCRIPTION = BinarySensorEntityDescription(
    key="checkouts_blocked",
    translation_key="checkouts_blocked",
    device_class=BinarySensorDeviceClass.PROBLEM,
)


class PolarisPowerpacCheckoutsBlockedSensor(BinarySensorEntity, PolarisPowerpacEntity):
    """Whether overdue books block new checkouts, and which books do."""

    async def async_added_to_hass(self) -> None:
        """Follow the card's book sensors, which this sensor lists."""
        await super().async_added_to_hass()
        self.async_on_remove(async_follow_book_sensors(self.hass, self.async_write_ha_state))

    @property
    def _blocking(self) -> list[Any]:
        data = self.coordinator.data
        return blocking_books(data.checked_out, block_overdue_days(self.coordinator.config_entry.options), data.today)

    @property
    def is_on(self) -> bool:
        """Return whether any book is overdue by the library's limit or more."""
        return bool(self._blocking)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """Return the books causing the block, as their status sensors, and when it started."""
        books = self._blocking
        days = block_overdue_days(self.coordinator.config_entry.options)
        since = block_date(books[0], days) if books else None
        return {
            ATTR_ENTITY_ID: async_book_entity_ids(self.hass, self.coordinator.config_entry.entry_id, books),
            "blocked_since": since.isoformat() if since else None,
        }
