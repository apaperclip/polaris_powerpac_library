"""Tests for checkouts blocked by long-overdue books."""

from datetime import date, datetime, timedelta
from typing import Any

from aiopolaris_powerpac import Account
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polaris_powerpac.const import CONF_BLOCK_OVERDUE_DAYS, DOMAIN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


def _state(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> State:
    entity_id = _entity_id(hass, entry, platform, key)
    assert entity_id is not None, key
    state = hass.states.get(entity_id)
    assert state is not None, key
    return state


async def _setup(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    entry: MockConfigEntry,
    *,
    long_overdue: bool = True,
) -> None:
    freezer.move_to(datetime(2026, 12, 12, 7, tzinfo=dt_util.get_default_time_zone()))
    checkouts = [
        mock_api.loan(2, TODAY - timedelta(days=5), title="Recently Overdue"),
        mock_api.loan(3, TODAY + timedelta(days=10), title="Not Due"),
    ]
    if long_overdue:
        checkouts.append(mock_api.loan(1, TODAY - timedelta(days=31), title="Long Overdue"))
    mock_api.account = Account(checkouts=checkouts, holds=[])
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize("config_entry", [{CONF_BLOCK_OVERDUE_DAYS: 30}], indirect=True)
async def test_a_book_overdue_past_the_limit_blocks_checkouts(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """The problem sensor is on and names the book that causes it."""
    await _setup(hass, freezer, mock_api, config_entry)

    state = _state(hass, config_entry, "binary_sensor", "checkouts_blocked")
    assert state.state == "on"
    assert [hass.states.get(entity_id).name for entity_id in state.attributes["entity_id"]] == [
        f"{config_entry.title} Long Overdue"
    ]
    assert state.attributes["blocked_since"] == (TODAY - timedelta(days=1)).isoformat()

    blocked_from = _state(hass, config_entry, "sensor", "checkouts_blocked_from")
    assert blocked_from.state == (TODAY - timedelta(days=1)).isoformat()
    assert blocked_from.attributes["title"] == "Long Overdue"


@pytest.mark.parametrize("config_entry", [{CONF_BLOCK_OVERDUE_DAYS: 30}], indirect=True)
async def test_each_book_says_when_it_would_block(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """A book on loan blocks checkouts 30 days after its due date."""
    await _setup(hass, freezer, mock_api, config_entry)

    journey = next(j for j in config_entry.runtime_data.coordinator.data.checked_out if j.title == "Not Due")
    state = _state(hass, config_entry, "sensor", f"{journey.id}_status")
    assert state.attributes["blocks_checkouts_on"] == (TODAY + timedelta(days=40)).isoformat()


@pytest.mark.parametrize("config_entry", [{CONF_BLOCK_OVERDUE_DAYS: 30}], indirect=True)
async def test_the_block_starts_on_the_day_without_a_check(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """Crossing the limit is a matter of dates; the midnight rebuild turns the sensor on."""
    await _setup(hass, freezer, mock_api, config_entry, long_overdue=False)
    assert _state(hass, config_entry, "binary_sensor", "checkouts_blocked").state == "off"

    # "Recently Overdue" was due Dec 7, so it reaches 30 days overdue on Jan 6.
    when = datetime(2027, 1, 6, 0, 1, tzinfo=dt_util.get_default_time_zone())
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()

    assert _state(hass, config_entry, "binary_sensor", "checkouts_blocked").state == "on"


async def test_without_the_rule_there_are_no_block_entities(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """With the limit at 0, nothing about blocking is shown."""
    await _setup(hass, freezer, mock_api, config_entry)

    assert _entity_id(hass, config_entry, "binary_sensor", "checkouts_blocked") is None
    assert _entity_id(hass, config_entry, "sensor", "checkouts_blocked_from") is None
    journey = config_entry.runtime_data.coordinator.data.checked_out[0]
    assert _state(hass, config_entry, "sensor", f"{journey.id}_status").attributes["blocks_checkouts_on"] is None


@pytest.mark.parametrize("config_entry", [{CONF_BLOCK_OVERDUE_DAYS: 30}], indirect=True)
async def test_turning_the_rule_off_removes_the_block_entities(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """Entities an option turned off do not stay behind as unavailable."""
    await _setup(hass, freezer, mock_api, config_entry)

    hass.config_entries.async_update_entry(config_entry, options={CONF_BLOCK_OVERDUE_DAYS: 0})
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert _entity_id(hass, config_entry, "binary_sensor", "checkouts_blocked") is None
    assert _entity_id(hass, config_entry, "sensor", "checkouts_blocked_from") is None
