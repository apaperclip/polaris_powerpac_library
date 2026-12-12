"""Tests for the logbook descriptions of the library's events."""

from collections.abc import Callable
from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.logbook import async_describe_events
from homeassistant.core import Event, HomeAssistant


@pytest.fixture
def describe(hass: HomeAssistant) -> dict[str, Callable[[Event], dict[str, str | None]]]:
    """
    Collect the describers the integration registers.

    Returns:
        Event type to describer.

    """
    describers: dict[str, Callable[[Event], dict[str, str | None]]] = {}

    def _register(domain: str, event_type: str, describer: Callable[[Event], dict[str, str | None]]) -> None:
        assert domain == DOMAIN
        describers[event_type] = describer

    async_describe_events(hass, _register)
    return describers


def _event(event_type: str, entry: MockConfigEntry, record_id: str, **data: Any) -> Event:
    return Event(
        f"{DOMAIN}_{event_type}",
        {"config_entry_id": entry.entry_id, "record_id": record_id, "title": "Book 1", "on": "2026-12-12", **data},
    )


async def test_only_events_that_are_not_status_changes_are_described(
    describe: dict[str, Callable[[Event], dict[str, str | None]]],
) -> None:
    """Status changes come from the book sensors' own history."""
    assert set(describe) == {
        f"{DOMAIN}_{event}"
        for event in ("request_placed", "renewed", "due_date_changed", "due_soon", "return_reverted")
    }


async def test_a_renewal_reads_as_a_sentence_on_the_books_sensor(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    describe: dict[str, Callable[[Event], dict[str, str | None]]],
) -> None:
    """The entry names the book, says what happened, and belongs to the book's status sensor."""
    journey = init_integration.runtime_data.coordinator.data.checked_out[0]
    entry = describe[f"{DOMAIN}_renewed"](_event("renewed", init_integration, journey.id, due_date="2027-01-10"))

    assert entry["name"] == "Book 1"
    assert entry["message"] == "🔁 was renewed, now due Jan 10"
    assert entry["entity_id"] is not None
    assert entry["entity_id"].startswith("sensor.")


async def test_a_new_request_mentions_its_place_in_line(
    init_integration: MockConfigEntry,
    describe: dict[str, Callable[[Event], dict[str, str | None]]],
) -> None:
    """A request's logbook entry says where it starts in line."""
    journey = init_integration.runtime_data.coordinator.data.requested[0]
    entry = describe[f"{DOMAIN}_request_placed"](_event("request_placed", init_integration, journey.id))

    assert entry["message"] == "📚 was requested (position 3 of 9)"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"days_left": 2, "due_date": "2026-12-14"}, "⏰ is due in 2 days (Dec 14)"),
        ({"days_left": 1, "due_date": "2026-12-13"}, "⏰ is due tomorrow (Dec 13)"),
    ],
)
async def test_due_soon_says_when(
    init_integration: MockConfigEntry,
    describe: dict[str, Callable[[Event], dict[str, str | None]]],
    data: dict[str, Any],
    message: str,
) -> None:
    """Due soon counts the days."""
    entry = describe[f"{DOMAIN}_due_soon"](_event("due_soon", init_integration, "gone", **data))

    assert entry["message"] == message
    assert entry["entity_id"] is None
