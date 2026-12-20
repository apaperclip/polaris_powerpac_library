"""
Tests that the history a card stored with aiopolaris-powerpac 0.10.0 keeps loading unchanged.

The fixture is a whole Store file as Home Assistant writes it, produced by aiopolaris-powerpac 0.10.0 — the version
whose tracker format users' saved data is in — from about seven weeks of made-up borrowing: every loan and request
field holds a value, and the books end in every state a journey can reach. Tracking moves into the integration from
the library; these tests prove the move reads and writes that data byte for byte as before.
"""

from datetime import date, datetime
import json
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN, STORAGE_MINOR_VERSION, STORAGE_VERSION
from custom_components.polaris_powerpac.coordinator import PolarisPowerpacStore
from custom_components.polaris_powerpac.tracking import Tracker
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

FIXTURE = Path(__file__).parent / "fixtures" / "store_aiopolaris_powerpac_0_10_0.json"
LAST_FULL_CHECK = date(2026, 11, 20)


def _fixture() -> dict[str, Any]:
    stored: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return stored


def test_the_stored_tracker_round_trips_byte_for_byte() -> None:
    """Loading and saving the tracker gives back the same JSON, key order included."""
    tracker_data = _fixture()["data"]["tracker"]

    saved = Tracker.from_dict(tracker_data, due_soon_days=2).to_dict()

    assert json.dumps(saved, ensure_ascii=False) == json.dumps(tracker_data, ensure_ascii=False)


async def test_a_card_set_up_from_the_stored_history_reads_and_writes_it_unchanged(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """Home Assistant restores the stored file without a migration or a catalog request, and saves it back as it was."""
    stored = _fixture()
    assert stored["version"] == STORAGE_VERSION
    key = f"{DOMAIN}.{config_entry.entry_id}"
    hass_storage[key] = {**stored, "key": key}
    freezer.move_to(datetime(2026, 11, 20, 10, tzinfo=dt_util.get_default_time_zone()))

    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data.coordinator
    assert type(coordinator.tracker) is Tracker
    assert type(coordinator.store) is PolarisPowerpacStore
    assert mock_api.scopes == []
    assert coordinator.tracker.last_loans_update == LAST_FULL_CHECK
    assert {journey.title for journey in coordinator.data.checked_out} == {
        "Notes from the Night Train",
        "The Borrowed Hour",
        "Moss and Granite",
    }
    assert {journey.title for journey in coordinator.data.requested} == {
        "A Field Guide to Clouds",
        "Small Hours",
        "Salt and Saffron",
        "Lanterns of the North",
    }

    await coordinator.store.async_save(coordinator._stored())  # noqa: SLF001

    assert json.dumps(hass_storage[key]["data"], ensure_ascii=False) == json.dumps(stored["data"], ensure_ascii=False)


async def test_history_saved_by_a_newer_minor_version_still_loads(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """After going back one release, a file a newer minor version wrote keeps its history."""
    stored = _fixture()
    key = f"{DOMAIN}.{config_entry.entry_id}"
    hass_storage[key] = {**stored, "key": key, "minor_version": STORAGE_MINOR_VERSION + 1}
    freezer.move_to(datetime(2026, 11, 20, 10, tzinfo=dt_util.get_default_time_zone()))

    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data.coordinator
    assert mock_api.scopes == []
    assert coordinator.tracker.to_dict() == stored["data"]["tracker"]
