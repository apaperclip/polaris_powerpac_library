"""One status sensor per book, for its state history; removed the day after the book is finished."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.const import BOOK_KEY_SUFFIX
from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.tracking import WAITING_STATES, JourneyState
from custom_components.polaris_powerpac.utils.blocking import block_date, block_overdue_days
from custom_components.polaris_powerpac.utils.covers import cover_picture
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

if TYPE_CHECKING:
    from datetime import date

    from custom_components.polaris_powerpac.coordinator import PolarisPowerpacDataUpdateCoordinator
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from custom_components.polaris_powerpac.tracking import Journey
    from homeassistant.core import CALLBACK_TYPE, HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

ACTIVE_STATES = frozenset({*WAITING_STATES, JourneyState.READY, JourneyState.CHECKED_OUT, JourneyState.OVERDUE})
# The book's own facts, as the library reports them: dates, never countdowns, so they change only when something
# happens. Every book carries all of them; the ones that do not apply yet are None.
ATTRIBUTES = (
    "author",
    "bib_id",
    "checkout_date",
    "due_date",
    "renewals_left",
    "can_renew",
    "loaning_branch",
    "owning_library",
    "placed_date",
    "position",
    "queue_length",
    "pickup_location",
    "estimated_ready",
    "estimated_earliest",
    "estimated_latest",
    "copies_on_shelf",
    "copies_checked_out",
    "copies_owned",
    "ready_on",
    "pickup_by",
    "returned_on",
)


def has_status_sensor(journey: Journey, today: date) -> bool:
    """
    Tell whether a book still gets a status sensor.

    A book keeps it while it is active and through the day it finished, so the final change is recorded before the
    sensor goes.

    Returns:
        True while the sensor should exist.

    """
    return journey.state in ACTIVE_STATES or journey.end is None or journey.end >= today


class PolarisPowerpacBookStatusSensor(SensorEntity, PolarisPowerpacEntity):
    """The current status of one book, named after its title."""

    # The whole journey on every change would bloat the recorder; the attribute is for the live state only.
    _unrecorded_attributes = frozenset({"timeline", "estimate_history"})

    def __init__(self, coordinator: PolarisPowerpacDataUpdateCoordinator, journey: Journey) -> None:
        """Set up the sensor for one book's journey."""
        super().__init__(
            coordinator,
            SensorEntityDescription(
                key=f"{journey.id}{BOOK_KEY_SUFFIX}",
                translation_key="book_status",
                device_class=SensorDeviceClass.ENUM,
                options=[state.value for state in JourneyState],
            ),
        )
        self._journey_id = journey.id
        # The library reports the title; it is the same in every language.
        self._attr_name = journey.title

    @property
    def _journey(self) -> Journey | None:
        return self.coordinator.data.journey(self._journey_id)

    @property
    def available(self) -> bool:
        """Return whether the book is still in the coordinator's data."""
        return super().available and self._journey is not None

    @property
    def native_value(self) -> str | None:
        """Return the book's current state."""
        journey = self._journey
        return journey.state.value if journey else None

    @property
    def entity_picture(self) -> str | None:
        """Return the book's cover, when the catalog shows one."""
        journey = self._journey
        return cover_picture(self.hass, self.coordinator.config_entry, journey) if journey else None

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        """Return the book's details."""
        journey = self._journey
        row = journey.as_row() if journey else {}
        blocks = block_date(journey, block_overdue_days(self.coordinator.config_entry.options)) if journey else None
        return {
            **{key: row.get(key) for key in ATTRIBUTES},
            "blocks_checkouts_on": blocks.isoformat() if blocks else None,
            "estimate_history": [
                {
                    "on": e.on.isoformat(),
                    "estimated": e.estimated.isoformat(),
                    "earliest": e.earliest.isoformat(),
                    "latest": e.latest.isoformat(),
                    "method": e.method,
                    "position": e.position,
                }
                for e in (journey.request.estimates if journey and journey.request else [])
            ],
            "timeline": [
                {"on": step.on.isoformat(), "kind": step.kind, "status": step.status, "text": step.text}
                for step in (journey.timeline if journey else [])
            ],
        }


@callback
def async_track_books(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> CALLBACK_TYPE:
    """
    Keep one status sensor per active or just-finished book, adding and removing them as the data changes.

    Returns:
        The callback that stops tracking.

    """
    coordinator = entry.runtime_data.coordinator
    prefix = f"{entry.entry_id}_"
    added: set[str] = set()

    @callback
    def _sync() -> None:
        data = coordinator.data
        wanted = {journey.id: journey for journey in data.journeys if has_status_sensor(journey, data.today)}

        if new := [journey for journey_id, journey in wanted.items() if journey_id not in added]:
            added.update(journey.id for journey in new)
            async_add_entities(PolarisPowerpacBookStatusSensor(coordinator, journey) for journey in new)

        registry = er.async_get(hass)
        for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            unique_id = registry_entry.unique_id
            if registry_entry.domain != "sensor" or not unique_id.endswith(BOOK_KEY_SUFFIX):
                continue
            journey_id = unique_id.removeprefix(prefix).removesuffix(BOOK_KEY_SUFFIX)
            if journey_id not in wanted:
                registry.async_remove(registry_entry.entity_id)
                added.discard(journey_id)

    _sync()
    return coordinator.async_add_listener(_sync)
