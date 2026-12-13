"""Tests for the repair issues a card raises and clears."""

from datetime import date, datetime, timedelta
from typing import Any

from aiopolaris_powerpac import PolarisConnectionError, PolarisParseError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)


def _local(day: date, hour: int) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=dt_util.get_default_time_zone())


async def _at(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: datetime) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


def _issues(hass: HomeAssistant) -> set[str]:
    return {issue_id for (domain, issue_id) in ir.async_get(hass).issues if domain == DOMAIN}


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up the card at 07:00.

    Returns:
        The loaded config entry.

    """
    freezer.move_to(_local(TODAY, 7))
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


async def test_an_address_without_the_library_code_raises_an_issue(
    hass: HomeAssistant,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """Without ctx= the catalog hides the requests in line; the user is told how to fix the address."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=config_entry.title,
        unique_id=config_entry.unique_id,
        data={**config_entry.data, CONF_URL: "https://catalog.example.org/polaris/"},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _issues(hass) == {f"missing_library_code_{entry.entry_id}"}


@pytest.mark.usefixtures("loaded")
async def test_an_address_with_the_library_code_raises_nothing(hass: HomeAssistant) -> None:
    """A normal setup has no issues."""
    assert _issues(hass) == set()


async def test_unreadable_pages_three_times_raise_an_issue_until_a_check_works(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """One unreadable page is a hiccup; three in a row point at a changed catalog."""
    mock_api.error = PolarisParseError("layout")
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 12))
    assert _issues(hass) == set()

    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 16))
    assert _issues(hass) == {f"catalog_changed_{loaded.entry_id}"}

    mock_api.error = None
    await _at(hass, freezer, _local(TODAY + timedelta(days=2), 8))
    assert _issues(hass) == set()


async def test_a_day_without_a_successful_check_raises_an_issue(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """Checks failing for a whole day are worth telling the user about."""
    mock_api.error = PolarisConnectionError("down")
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 8))
    await _at(hass, freezer, _local(TODAY + timedelta(days=1), 16))
    assert _issues(hass) == set()

    await _at(hass, freezer, _local(TODAY + timedelta(days=2), 8))
    assert _issues(hass) == {f"checks_failing_{loaded.entry_id}"}


async def test_removing_the_card_removes_its_issues(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    loaded: MockConfigEntry,
) -> None:
    """No issue outlives its card."""
    mock_api.error = PolarisConnectionError("down")
    await _at(hass, freezer, _local(TODAY + timedelta(days=2), 8))
    await _at(hass, freezer, _local(TODAY + timedelta(days=3), 8))
    assert _issues(hass)

    await hass.config_entries.async_remove(loaded.entry_id)
    await hass.async_block_till_done()

    assert _issues(hass) == set()
