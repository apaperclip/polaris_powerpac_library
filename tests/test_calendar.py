"""Tests for the Books and Book stages calendars."""

import dataclasses
from datetime import date, datetime, timedelta
from typing import Any

from aiopolaris_powerpac import Account, HoldStatus
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

DEC_1 = date(2026, 12, 1)


def _local(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=dt_util.get_default_time_zone())


async def _at(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


def _calendar(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(CALENDAR_DOMAIN, DOMAIN, f"{entry.entry_id}_{key}")
    assert entity_id is not None
    return entity_id


async def _events(hass: HomeAssistant, entity_id: str) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        CALENDAR_DOMAIN,
        "get_events",
        {
            ATTR_ENTITY_ID: entity_id,
            "start_date_time": _local(DEC_1 - timedelta(days=1), 0),
            "end_date_time": _local(DEC_1 + timedelta(days=60), 0),
        },
        blocking=True,
        return_response=True,
    )
    assert response is not None
    return response[entity_id]["events"]  # type: ignore[index, return-value]


@pytest.fixture
async def history(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Replay one book: requested Dec 1, in transit Dec 9, ready Dec 10, picked up Dec 12 and due Jan 2.

    Returns:
        The loaded config entry, on Dec 12.

    """
    request = mock_api.request(1)
    freezer.move_to(_local(DEC_1, 7))
    mock_api.account = Account(checkouts=[], holds=[request])
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    mock_api.account = Account(
        checkouts=[], holds=[dataclasses.replace(request, status=HoldStatus.IN_TRANSIT, queue_position=None)]
    )
    await _at(hass, freezer, _local(DEC_1 + timedelta(days=8), 8))
    ready = dataclasses.replace(
        request, status=HoldStatus.READY, queue_position=None, pickup_by=DEC_1 + timedelta(days=16)
    )
    mock_api.account = Account(checkouts=[], holds=[ready])
    await _at(hass, freezer, _local(DEC_1 + timedelta(days=9), 8))
    loan = dataclasses.replace(mock_api.loan(1, DEC_1 + timedelta(days=32), title="Request 1"), bib_id=request.bib_id)
    mock_api.account = Account(checkouts=[loan], holds=[])
    await _at(hass, freezer, _local(DEC_1 + timedelta(days=11), 8))
    return config_entry


async def test_books_has_one_entry_per_book_from_request_to_due_date(
    hass: HomeAssistant,
    history: MockConfigEntry,
) -> None:
    """The entry spans the whole journey, with an exclusive end, titled with where the book is now."""
    events = await _events(hass, _calendar(hass, history, "books"))

    assert [(event["start"], event["end"], event["summary"]) for event in events] == [
        ("2026-12-01", "2027-01-03", "📖 Due Jan 2 · Request 1"),
    ]


async def test_book_stages_reads_as_the_books_history(
    hass: HomeAssistant,
    history: MockConfigEntry,
) -> None:
    """Past stages keep their own emoji; the waiting stage says how long it waited."""
    events = await _events(hass, _calendar(hass, history, "book_stages"))

    assert [(event["start"], event["end"], event["summary"]) for event in events] == [
        ("2026-12-01", "2026-12-09", "⏳ Waited 8 days · Request 1"),
        ("2026-12-09", "2026-12-10", "🚚 In transit · Request 1"),
        ("2026-12-10", "2026-12-12", "📬 Ready · Request 1"),
        ("2026-12-12", "2027-01-03", "📖 Due Jan 2 · Request 1"),
    ]


async def test_a_late_return_shows_its_overdue_days(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    history: MockConfigEntry,
) -> None:
    """Returned three days late: the overdue days get their own stage, and the book's entry says so."""
    mock_api.account = Account(checkouts=[], holds=[])
    await _at(hass, freezer, _local(DEC_1 + timedelta(days=35), 8))

    books = await _events(hass, _calendar(hass, history, "books"))
    stages = await _events(hass, _calendar(hass, history, "book_stages"))

    assert books[0]["summary"] == "✅ Returned Jan 5, 3 days late · Request 1"
    assert [(event["start"], event["end"], event["summary"]) for event in stages[-2:]] == [
        ("2026-12-12", "2027-01-03", "📖 Checked out · Request 1"),
        ("2027-01-03", "2027-01-06", "✅ Returned Jan 5, 3 days late · Request 1"),
    ]


async def test_the_calendar_is_on_while_a_book_is_out(hass: HomeAssistant, history: MockConfigEntry) -> None:
    """The current entry is the book on loan."""
    state = hass.states.get(_calendar(hass, history, "books"))

    assert state is not None
    assert state.state == "on"
    assert state.attributes["message"] == "📖 Due Jan 2 · Request 1"
