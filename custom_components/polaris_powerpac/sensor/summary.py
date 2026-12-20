"""Summary sensors: what the card has checked out and requested, and how the library usually performs."""

from collections.abc import Callable, Mapping
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.tracking import WAITING_STATES, JourneyState
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTime

from .entity import PolarisPowerpacSensorEntityDescription

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.coordinator import LibraryData
    from custom_components.polaris_powerpac.tracking import Journey


def _checked_out(data: LibraryData) -> list[Journey]:
    return list(data.checked_out)


def _overdue(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.checked_out if journey.state is JourneyState.OVERDUE]


def _requests_waiting(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.requested if journey.state in WAITING_STATES]


def _requests_ready(data: LibraryData) -> list[Journey]:
    return [journey for journey in data.requested if journey.state is JourneyState.READY]


def _due_next(data: LibraryData) -> list[Journey]:
    due = data.metrics.next_due_date
    return [
        journey
        for journey in data.checked_out
        if due and journey.loan and journey.loan.due_date == due and journey.state is not JourneyState.OVERDUE
    ]


def _arriving_next(data: LibraryData) -> list[Journey]:
    estimate = data.metrics.next_ready_estimate
    return [
        journey
        for journey in data.requested
        if estimate
        and journey.state in WAITING_STATES
        and journey.projection
        and journey.projection.estimated_date == estimate
    ]


def _accuracy_attributes(data: LibraryData) -> Mapping[str, Any]:
    accuracy = data.accuracy
    return {
        "measured": accuracy.measured,
        "bias_days": accuracy.bias_days,
        "within_range_percent": accuracy.within_range_percent,
        "week_out_error_days": accuracy.week_out_error_days,
        "by_method": {method: asdict(figures) for method, figures in accuracy.by_method.items()},
    }


def _count(books: Callable[[LibraryData], list[Journey]], key: str) -> PolarisPowerpacSensorEntityDescription:
    return PolarisPowerpacSensorEntityDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(books(data)),
        books_fn=books,
    )


def _next_due_attributes(data: LibraryData) -> Mapping[str, Any]:
    books = _due_next(data)
    row = books[0].as_row() if books else {}
    return {key: row.get(key) for key in ("title", "can_renew", "renewals_left")}


def _next_ready_attributes(data: LibraryData) -> Mapping[str, Any]:
    books = _arriving_next(data)
    row = books[0].as_row() if books else {}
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
        books_fn=_due_next,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="next_ready_estimate",
        translation_key="next_ready_estimate",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda data: data.metrics.next_ready_estimate,
        attributes_fn=_next_ready_attributes,
        books_fn=_arriving_next,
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
        key="estimate_error_days",
        translation_key="estimate_error_days",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.accuracy.error_days,
        attributes_fn=_accuracy_attributes,
    ),
    PolarisPowerpacSensorEntityDescription(
        key="books_returned",
        translation_key="books_returned",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.metrics.books_returned,
    ),
)
