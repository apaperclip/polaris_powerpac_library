"""Tests for the Checked out and Requested To-do lists."""

from datetime import date, datetime, timedelta
from typing import Any

from aiopolaris_powerpac import Account, HoldStatus
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polaris_powerpac.const import CONF_BLOCK_OVERDUE_DAYS, DOMAIN
from homeassistant.components.todo import DOMAIN as TODO_DOMAIN, TodoServices
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceNotSupported
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)


def _local(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=dt_util.get_default_time_zone())


def _list(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(TODO_DOMAIN, DOMAIN, f"{entry.entry_id}_{key}")
    assert entity_id is not None
    return entity_id


async def _items(hass: HomeAssistant, entity_id: str) -> list[dict[str, Any]]:
    response = await hass.services.async_call(
        TODO_DOMAIN,
        TodoServices.GET_ITEMS,
        {ATTR_ENTITY_ID: entity_id, "status": ["needs_action", "completed"]},
        blocking=True,
        return_response=True,
    )
    assert response is not None
    return response[entity_id]["items"]  # type: ignore[index, return-value]


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up a card with books on loan, due soon and overdue, and requests waiting and ready.

    Returns:
        The loaded config entry.

    """
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(
        checkouts=[
            mock_api.loan(1, TODAY + timedelta(days=8), title="Due Later"),
            mock_api.loan(2, TODAY + timedelta(days=1), title="Due Tomorrow"),
            mock_api.loan(3, TODAY - timedelta(days=3), title="Overdue Book"),
        ],
        holds=[mock_api.request(1), mock_api.request(2, HoldStatus.READY, position=None)],
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


async def test_checked_out_lists_books_by_due_date_with_status_titles(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
) -> None:
    """Each book is one item, due on its due date, titled status first without the date."""
    entity_id = _list(hass, loaded, "checked_out")
    items = await _items(hass, entity_id)

    assert [(item["summary"], item["due"]) for item in items] == [
        ("Overdue Book · ⚠️ Overdue 3 days", (TODAY - timedelta(days=3)).isoformat()),
        ("Due Tomorrow · ⏰ Due tomorrow", (TODAY + timedelta(days=1)).isoformat()),
        ("Due Later · 📖 Checked out", (TODAY + timedelta(days=8)).isoformat()),
    ]
    assert "2 renewals left" in items[0]["description"]
    assert hass.states.get(entity_id).state == "3"


async def test_requested_lists_requests_with_their_place_in_line(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
) -> None:
    """Ready requests come first; a waiting one shows its position, and no due date in its first week."""
    items = await _items(hass, _list(hass, loaded, "requested"))

    assert [item["summary"] for item in items] == ["Request 2 · 📬 Ready", "Request 1 · ⏳ Waiting #3 of 9"]
    assert items[0].get("due") is not None
    assert items[1].get("due") is None


@pytest.mark.parametrize("config_entry", [{CONF_BLOCK_OVERDUE_DAYS: 2}], indirect=True)
async def test_an_overdue_book_past_the_limit_says_checkouts_are_blocked(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
) -> None:
    """With the blocking rule on, the title says the card is blocked."""
    items = await _items(hass, _list(hass, loaded, "checked_out"))

    assert items[0]["summary"] == "Overdue Book · ⛔ Overdue 3 days, checkouts blocked"


async def test_returned_books_stay_as_completed_items(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """A returned book is ticked off in Checked out for 30 days."""
    mock_api.account = Account(checkouts=mock_api.account.checkouts[1:], holds=mock_api.account.holds)
    when = _local(TODAY + timedelta(days=1), 8)
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()

    items = await _items(hass, _list(hass, loaded, "checked_out"))
    completed = [item for item in items if item["status"] == "completed"]

    assert [item["summary"] for item in completed] == ["Due Later · ✅ Returned"]


async def test_the_lists_cannot_be_edited(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The catalog is the only place books change."""
    with pytest.raises(ServiceNotSupported):
        await hass.services.async_call(
            TODO_DOMAIN,
            TodoServices.ADD_ITEM,
            {ATTR_ENTITY_ID: _list(hass, loaded, "checked_out"), "item": "New book"},
            blocking=True,
        )
