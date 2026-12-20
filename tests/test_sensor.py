"""Tests for the summary sensors and the per-book status sensors."""

from datetime import date, datetime, timedelta
from typing import Any

from aiopolaris_powerpac import Account, HoldStatus
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)


def _local(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=dt_util.get_default_time_zone())


async def _at(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> State:
    entity_id = _entity_id(hass, entry, key)
    assert entity_id is not None, key
    state = hass.states.get(entity_id)
    assert state is not None, key
    return state


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up a card with one overdue book, one due later, one request ready and one waiting.

    Returns:
        The loaded config entry.

    """
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(
        checkouts=[
            mock_api.loan(1, TODAY + timedelta(days=8), title="Due Later"),
            mock_api.loan(2, TODAY - timedelta(days=3), title="Overdue Book"),
        ],
        holds=[
            mock_api.request(1),
            mock_api.request(2, HoldStatus.READY, position=None),
        ],
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.mark.parametrize(
    ("key", "titles"),
    [
        ("checked_out", ["Overdue Book", "Due Later"]),
        ("overdue", ["Overdue Book"]),
        ("requests_waiting", ["Request 1"]),
        ("requests_ready", ["Request 2"]),
    ],
)
async def test_count_sensors_list_the_books_they_count(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    key: str,
    titles: list[str],
) -> None:
    """A count sensor's state is the number of book sensors it lists, like a group's members."""
    state = _state(hass, loaded, key)
    books = [hass.states.get(entity_id) for entity_id in state.attributes["entity_id"]]

    assert int(state.state) == len(titles)
    assert [book.name for book in books if book] == [f"{loaded.title} {title}" for title in titles]


async def test_a_book_sensor_carries_the_books_details(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The dates and details of a book are on its own sensor, all of them always present."""
    journey = loaded.runtime_data.coordinator.data.checked_out[0]
    state = _state(hass, loaded, f"{journey.id}_status")

    assert state.attributes["due_date"] == (TODAY - timedelta(days=3)).isoformat()
    assert state.attributes["renewals_left"] == 2
    assert "pickup_by" in state.attributes
    assert state.attributes["pickup_by"] is None


async def test_a_book_sensor_carries_its_dated_timeline_outside_the_recorder(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Every step of the book's journey is on the sensor with its date, and is left out of the recorded history."""
    journey = loaded.runtime_data.coordinator.data.checked_out[0]
    state = _state(hass, loaded, f"{journey.id}_status")
    entity = hass.data["entity_components"]["sensor"].get_entity(state.entity_id)

    assert state.attributes["timeline"] == [
        {"on": step.on.isoformat(), "kind": step.kind, "status": step.status, "text": step.text}
        for step in journey.timeline
    ]
    assert {step["kind"] for step in state.attributes["timeline"]} >= {"checked_out", "overdue"}
    assert entity is not None
    assert "timeline" in entity._unrecorded_attributes  # noqa: SLF001


async def test_a_request_logs_its_estimates_and_the_card_measures_them(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """A request on its way logs its estimate on the book sensor, kept out of the recorder; nothing is measured yet."""
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(checkouts=[], holds=[mock_api.request(1, HoldStatus.IN_TRANSIT, position=None)])
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    journey = config_entry.runtime_data.coordinator.data.requested[0]
    book = _state(hass, config_entry, f"{journey.id}_status")
    (logged,) = book.attributes["estimate_history"]
    assert logged["on"] == TODAY.isoformat()
    assert logged["method"] == "in_transit"
    entity = hass.data["entity_components"]["sensor"].get_entity(book.entity_id)
    assert entity is not None
    assert "estimate_history" in entity._unrecorded_attributes  # noqa: SLF001

    accuracy = _state(hass, config_entry, "estimate_error_days")
    assert accuracy.state == "unknown"
    assert accuracy.attributes["measured"] == 0
    assert accuracy.attributes["by_method"] == {}


async def test_next_due_date_skips_the_overdue_book_and_lists_the_books_due(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """The next due date is the earliest one still ahead; its books are listed like a count sensor's."""
    state = _state(hass, loaded, "next_due_date")
    journey = next(j for j in loaded.runtime_data.coordinator.data.checked_out if j.title == "Due Later")

    assert state.state == (TODAY + timedelta(days=8)).isoformat()
    assert state.attributes["title"] == "Due Later"
    assert state.attributes["renewals_left"] == 2
    assert state.attributes["entity_id"] == [_entity_id(hass, loaded, f"{journey.id}_status")]


async def test_next_due_date_is_unknown_when_every_book_is_overdue(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """With only overdue books there is no next due date: the Overdue count has them."""
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(checkouts=[mock_api.loan(1, TODAY - timedelta(days=2))], holds=[])
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = _state(hass, config_entry, "next_due_date")
    assert state.state == "unknown"
    assert state.attributes["entity_id"] == []
    assert state.attributes["title"] is None


async def test_next_ready_estimate_lists_the_books_expected_then(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """The next estimated ready date lists the requests expected on it; one on its way has an estimate at once."""
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(
        checkouts=[], holds=[mock_api.request(1, HoldStatus.IN_TRANSIT, position=None), mock_api.request(2)]
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    loaded = config_entry
    state = _state(hass, loaded, "next_ready_estimate")
    data = loaded.runtime_data.coordinator.data
    expected = [
        j for j in data.requested if j.projection and j.projection.estimated_date == data.metrics.next_ready_estimate
    ]

    assert [j.title for j in expected] == ["Request 1"]
    assert data.metrics.next_ready_estimate is not None
    assert state.state == data.metrics.next_ready_estimate.isoformat()
    assert state.attributes["entity_id"] == [_entity_id(hass, loaded, f"{j.id}_status") for j in expected]
    assert state.attributes["title"] == expected[0].title


async def test_every_active_book_has_a_status_sensor_named_after_it(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
) -> None:
    """Each book's sensor shows its state and is named after the title."""
    states = {
        state.attributes["friendly_name"]: state.state
        for state in hass.states.async_all("sensor")
        if state.attributes.get("device_class") == "enum"
    }

    assert states == {
        f"{loaded.title} Due Later": "checked_out",
        f"{loaded.title} Overdue Book": "overdue",
        f"{loaded.title} Request 1": "waiting",
        f"{loaded.title} Request 2": "ready",
    }


async def test_a_new_request_gets_its_sensor_at_the_next_check(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Books that appear later are added without a reload."""
    mock_api.account = Account(
        checkouts=mock_api.account.checkouts, holds=[*mock_api.account.holds, mock_api.request(3)]
    )

    await _at(hass, freezer, _local(TODAY, 12))

    assert any(
        state.attributes.get("friendly_name") == f"{loaded.title} Request 3"
        for state in hass.states.async_all("sensor")
    )


async def test_a_returned_book_keeps_its_sensor_until_the_next_day(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """The final "returned" is recorded first; the sensor goes at the next day's rebuild."""
    returned = loaded.runtime_data.coordinator.data.checked_out[-1]
    key = f"{returned.id}_status"
    mock_api.account = Account(checkouts=mock_api.account.checkouts[1:], holds=mock_api.account.holds)

    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))
    assert _state(hass, loaded, key).state == "returned"

    await _at(hass, freezer, _local(TODAY + timedelta(days=2), 0) + timedelta(minutes=1))
    assert _entity_id(hass, loaded, key) is None
