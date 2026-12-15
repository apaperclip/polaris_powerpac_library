"""Tests for the check schedule, the stored history and how failed checks are handled."""

from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch

from aiopolaris_powerpac import Account, HoldStatus, PolarisAuthError, PolarisConnectionError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_capture_events, async_fire_time_changed

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.tracking import CheckScope, Tracker
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)


def _local(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt_util.get_default_time_zone())


async def _at(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _last_check_entity(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_last_successful_check")
    assert entity_id is not None
    return entity_id


def _stored(hass_storage: dict[str, Any], entry: MockConfigEntry) -> dict[str, Any]:
    return hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up the card at 07:00 with one loan and one waiting request.

    Returns:
        The loaded config entry.

    """
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(checkouts=[mock_api.loan(1, TODAY + timedelta(days=8))], holds=[mock_api.request(1)])
    await _setup(hass, config_entry)
    return config_entry


async def test_first_setup_runs_a_full_check_and_stores_it(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """A new card is checked in full at once, and the tracker is saved."""
    assert loaded.state is ConfigEntryState.LOADED
    assert mock_api.scopes == [CheckScope.FULL]

    stored = _stored(hass_storage, loaded)
    assert Tracker.from_dict(stored["tracker"]).last_loans_update == TODAY
    assert stored["last_success"] is not None
    assert hass.states.get(_last_check_entity(hass, loaded)).attributes["scope"] == "full"


async def test_later_checks_read_only_the_requests(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """After the day's full check, the 08:00, 12:00 and 16:00 checks only read the requests page."""
    for hour in (8, 12, 16):
        await _at(hass, freezer, _local(TODAY, hour))

    assert mock_api.scopes == [CheckScope.FULL, CheckScope.REQUESTS, CheckScope.REQUESTS, CheckScope.REQUESTS]


async def test_the_first_check_of_a_new_day_is_full(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """The 08:00 check of the next day reads everything again."""
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))

    assert mock_api.scopes[-1] is CheckScope.FULL


async def test_no_catalog_request_without_open_requests(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """With nothing requested, the requests-only checks are skipped."""
    freezer.move_to(_local(TODAY, 7))
    mock_api.account = Account(checkouts=[mock_api.loan(1, TODAY + timedelta(days=8))], holds=[])
    await _setup(hass, config_entry)

    await _at(hass, freezer, _local(TODAY, 12))
    await _at(hass, freezer, _local(TODAY, 16))

    assert mock_api.scopes == [CheckScope.FULL]


async def test_a_failed_full_check_is_retried_in_full_at_the_next_slot(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """A full check that failed leaves the next one full too."""
    mock_api.error = PolarisConnectionError("catalog down")
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))
    mock_api.error = None
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 12))

    assert mock_api.scopes[-2:] == [CheckScope.FULL, CheckScope.FULL]


async def test_a_failed_check_keeps_the_last_good_data(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Entities stay available with the stored history, and the failure is recorded until a check succeeds."""
    entity_id = _last_check_entity(hass, loaded)
    last_success = hass.states.get(entity_id).state
    coordinator = loaded.runtime_data.coordinator

    mock_api.error = PolarisConnectionError("catalog down")
    await _at(hass, freezer, _local(TODAY, 12))

    assert hass.states.get(entity_id).state == last_success
    assert coordinator.data.checked_out
    assert coordinator.data.last_error == "catalog down"
    assert coordinator.data.failing_since is not None

    mock_api.error = None
    await _at(hass, freezer, _local(TODAY, 16))

    assert hass.states.get(entity_id).state != last_success
    assert coordinator.data.last_error is None
    assert coordinator.data.failing_since is None


async def test_a_first_setup_that_cannot_check_is_retried(
    hass: HomeAssistant,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """With no stored history there is nothing to show, so setup is retried later."""
    mock_api.error = PolarisConnectionError("catalog down")
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_refused_login_starts_reauthentication(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """A refused card or PIN is never retried; Home Assistant asks the user instead."""
    mock_api.error = PolarisAuthError("card or PIN incorrect")
    await _at(hass, freezer, _local(TODAY, 12))

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    assert hass.states.get(_last_check_entity(hass, loaded)).state == STATE_UNAVAILABLE


async def test_a_restart_after_the_full_check_reads_nothing(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Reloading later the same day builds everything from the stored history."""
    await _at(hass, freezer, _local(TODAY, 10))
    checks = len(mock_api.scopes)
    await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()

    assert len(mock_api.scopes) == checks
    assert loaded.runtime_data.coordinator.data.checked_out


async def test_disabled_polling_stops_the_scheduled_checks(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """With polling turned off, only an explicit refresh checks the mock_api."""
    hass.config_entries.async_update_entry(loaded, pref_disable_polling=True)
    await hass.async_block_till_done()

    await _at(hass, freezer, _local(TODAY, 12))
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))

    assert mock_api.scopes == [CheckScope.FULL]


async def test_midnight_rebuild_moves_to_the_new_day_without_a_check(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Dates and day counts move on at midnight; the catalog is not asked."""
    await _at(hass, freezer, _local(TODAY, 23))
    checks = len(mock_api.scopes)
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 0, 1))

    assert loaded.runtime_data.coordinator.data.today == TODAY + timedelta(days=1)
    assert len(mock_api.scopes) == checks


async def test_check_events_reach_the_event_bus(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Every library event is fired with the entry it belongs to."""
    ready = async_capture_events(hass, f"{DOMAIN}_request_ready")
    mock_api.account = Account(
        checkouts=mock_api.account.checkouts, holds=[mock_api.request(1, HoldStatus.READY, position=None)]
    )

    await _at(hass, freezer, _local(TODAY, 12))

    assert len(ready) == 1
    assert ready[0].data["config_entry_id"] == loaded.entry_id
    assert ready[0].data["title"] == "Request 1"


async def test_removing_the_entry_deletes_its_history(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    loaded: MockConfigEntry,
) -> None:
    """The stored tracker goes with its config entry."""
    key = f"{DOMAIN}.{loaded.entry_id}"
    assert key in hass_storage

    await hass.config_entries.async_remove(loaded.entry_id)
    await hass.async_block_till_done()

    assert key not in hass_storage


@pytest.mark.parametrize("error", [None, PolarisConnectionError("catalog down")])
async def test_every_check_ends_with_a_logout(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
    error: PolarisConnectionError | None,
) -> None:
    """The next check logs in straight away instead of being bounced to the login page."""
    mock_api.error = error
    with patch.object(loaded.runtime_data.client, "logout") as logout:
        await _at(hass, freezer, _local(TODAY, 12))

    logout.assert_awaited_once()
