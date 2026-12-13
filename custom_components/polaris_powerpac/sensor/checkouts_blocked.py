"""Checkouts blocked from: the earliest day an overdue book blocks new checkouts, and which book."""

from collections.abc import Mapping
from datetime import date
from typing import Any

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.utils.blocking import block_overdue_days, next_block
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription

ENTITY_DESCRIPTION = SensorEntityDescription(
    key="checkouts_blocked_from",
    translation_key="checkouts_blocked_from",
    device_class=SensorDeviceClass.DATE,
)


class PolarisPowerpacCheckoutsBlockedFromSensor(SensorEntity, PolarisPowerpacEntity):
    """The day the first book on loan blocks, or blocked, new checkouts."""

    @property
    def _next(self) -> tuple[date, Any] | None:
        days = block_overdue_days(self.coordinator.config_entry.options)
        return next_block(self.coordinator.data.checked_out, days)

    @property
    def native_value(self) -> date | None:
        """Return the earliest block date of the books on loan."""
        upcoming = self._next
        return upcoming[0] if upcoming else None

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """Return the book that blocks first."""
        upcoming = self._next
        return {"title": upcoming[1].title if upcoming else None}
