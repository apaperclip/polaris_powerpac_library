"""
Describe the library's events in the logbook.

Each book's status sensor already logs every status change, so only the events that are not status changes are
described here: a new request, a renewal, a changed due date, a book due soon, and a return the catalog took back.
The entry is attached to the book's status sensor while it exists. Messages are English, like Core's logbook
descriptions.
"""

from collections.abc import Callable
from datetime import date
from typing import Any

from custom_components.polaris_powerpac.utils.titles import short_date
from homeassistant.components.logbook import LOGBOOK_ENTRY_ENTITY_ID, LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import BOOK_KEY_SUFFIX, DOMAIN


def _date(value: Any) -> str | None:
    return short_date(date.fromisoformat(value)) if isinstance(value, str) else None


def _request_placed(hass: HomeAssistant, data: dict[str, Any]) -> str:
    journey = _journey(hass, data)
    row = journey.as_row() if journey else {}
    if row.get("position") and row.get("queue_length"):
        return f"📚 was requested (position {row['position']} of {row['queue_length']})"
    return "📚 was requested"


def _renewed(_hass: HomeAssistant, data: dict[str, Any]) -> str:
    due = _date(data.get("due_date"))
    return f"🔁 was renewed, now due {due}" if due else "🔁 was renewed"


def _due_date_changed(_hass: HomeAssistant, data: dict[str, Any]) -> str:
    due = _date(data.get("due_date"))
    return f"📅 due date changed to {due}" if due else "📅 due date changed"


def _due_soon(_hass: HomeAssistant, data: dict[str, Any]) -> str:
    days, due = data.get("days_left"), _date(data.get("due_date"))
    when = {0: "today", 1: "tomorrow"}.get(days, f"in {days} days") if isinstance(days, int) else "soon"
    return f"⏰ is due {when} ({due})" if due else f"⏰ is due {when}"


def _return_reverted(_hass: HomeAssistant, _data: dict[str, Any]) -> str:
    return "↩️ shows as checked out again"


MESSAGES: dict[str, Callable[[HomeAssistant, dict[str, Any]], str]] = {
    "request_placed": _request_placed,
    "renewed": _renewed,
    "due_date_changed": _due_date_changed,
    "due_soon": _due_soon,
    "return_reverted": _return_reverted,
}


def _journey(hass: HomeAssistant, data: dict[str, Any]) -> Any:
    """Find the book an event is about, if its card is loaded and the book is still in the data."""
    entry = hass.config_entries.async_get_entry(data.get("config_entry_id", ""))
    if entry is None or entry.domain != DOMAIN or not hasattr(entry, "runtime_data"):
        return None
    return entry.runtime_data.coordinator.data.journey_for_record(data.get("record_id", ""))


def _entity_id(hass: HomeAssistant, data: dict[str, Any]) -> str | None:
    journey = _journey(hass, data)
    if journey is None:
        return None
    unique_id = f"{data['config_entry_id']}_{journey.id}{BOOK_KEY_SUFFIX}"
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str | None]]], None],
) -> None:
    """Describe the library events that are not status changes."""

    for event_type, message in MESSAGES.items():

        @callback
        def _describe(
            event: Event, message: Callable[[HomeAssistant, dict[str, Any]], str] = message
        ) -> dict[str, str | None]:
            data = dict(event.data)
            return {
                LOGBOOK_ENTRY_NAME: data.get("title") or "A library book",
                LOGBOOK_ENTRY_MESSAGE: message(hass, data),
                LOGBOOK_ENTRY_ENTITY_ID: _entity_id(hass, data),
            }

        async_describe_event(DOMAIN, f"{DOMAIN}_{event_type}", _describe)
