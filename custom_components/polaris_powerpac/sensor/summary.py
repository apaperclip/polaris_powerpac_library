"""Summary sensors: what the card has checked out and requested, and how the library usually performs."""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from aiopolaris_powerpac import JourneyState
from aiopolaris_powerpac.tracker import WAITING_STATES

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTime

from .entity import PolarisPowerpacSensorEntityDescription

if TYPE_CHECKING:
    from aiopolaris_powerpac import Journey

    from custom_components.polaris_powerpac.coordinator import LibraryData

# The book lists a count sensor carries; its state is always their length.
BOOKS = "books"


def _checked_out(data: LibraryData) -> list[Journey]:
    return list(data.checked_out)


def _overdue(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.checked_out if journey.state is JourneyState.OVERDUE]


def _requests_waiting(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.requested if journey.state in WAITING_STATES]


def _requests_ready(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.requested if journey.state is JourneyState.READY]


def _count(books: Callable[[LibraryData], list[Journey]], key: str) -> PolarisPowerpacSensorEntityDescription:
    return PolarisPowerpacSensorEntityDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(books(data)),
        attributes_fn=lambda data: {BOOKS: [journey.as_row() for journey in books(data)]},
    )


def _next_due_attributes(data: LibraryData) -> Mapping[str, Any]:
    row = data.checked_out[0].as_row() if data.checked_out else {}
    return {key: row.get(key) for key in ("title", "can_renew", "renewals_left")}


def _next_ready_attributes(data: LibraryData) -> Mapping[str, Any]:
    estimate = data.metrics.next_ready_estimate
    rows = [journey.as_row() for journey in data.requested]
    row = next((row for row in rows if estimate and row["estimated_ready"] == estimate.isoformat()), {})
    return {
        "title": row.get("title"),
        "position": row.get("position"),
        "queue_length": row.get("queue_length"),
        "estimate_method": row.get("estimate_method"),
        "estimated_earliest": row.get("estimated_earliest"),
        "estimated_latest": row.get("estimated_latest"),
        "copies_on_shelf": row.get("copies_on_shelf"),
        "copies_checked_out": row.get("copies_checked_out"),
    }


ENTITY_DESCRIPTIONS: tuple[PolarisPowerpacSensorEntityDescription, ...] = (
    _count(_checked_out, "checked_out"),
    _count(_overdue, "overdue"),
    _count(_requests_waiting, "requests_waiting"),
    _count(_requests_ready, "requests_ready"),
    PolarisPowerpacSensorEntityDescription(
        key="next_due_date",
        translation_key="next_due_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda data: data.metrics.next_due_date,
        attributes_fn=_next_due_attributes,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="next_ready_estimate",
        translation_key="next_ready_estimate",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda data: data.metrics.next_ready_estimate,
        attributes_fn=_next_ready_attributes,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="avg_wait_days",
        translation_key="avg_wait_days",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.metrics.avg_wait_days,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="avg_kept_days",
        translation_key="avg_kept_days",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.metrics.avg_kept_days,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="on_time_percent",
        translation_key="on_time_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.metrics.on_time_percent,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="books_returned",
        translation_key="books_returned",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.metrics.books_returned,
    ),
)
