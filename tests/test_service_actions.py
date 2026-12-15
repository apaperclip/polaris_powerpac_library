"""Tests for the Check library now and Get copy status actions."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiopolaris_powerpac import PolarisConnectionError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.service_actions import SERVICE_GET_COPY_STATUS, SERVICE_REFRESH_DATA
from custom_components.polaris_powerpac.tracking import CheckScope
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError


async def _check(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, Any]:
    response = await hass.services.async_call(
        DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: entry.entry_id}, blocking=True, return_response=True
    )
    assert response is not None
    return dict(response)


async def test_check_library_now_reports_the_check(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
) -> None:
    """After the day's full check, a manual one reads the requests."""
    freezer.tick(timedelta(minutes=10))

    response = await _check(hass, init_integration)

    assert response["checked"] is True
    assert response["success"] is True
    assert response["scope"] == "requests"
    assert mock_api.scopes[-1] is CheckScope.REQUESTS


async def test_a_second_call_within_five_minutes_does_not_ask_the_catalog(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
) -> None:
    """Repeated calls are answered from the stored data."""
    freezer.tick(timedelta(minutes=4))

    response = await _check(hass, init_integration)

    assert response["checked"] is False
    assert response["last_success"] is not None
    assert mock_api.scopes == [CheckScope.FULL]


async def test_a_failed_check_is_reported(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
) -> None:
    """The stored data stays, and the response says the check failed."""
    freezer.tick(timedelta(minutes=10))
    mock_api.error = PolarisConnectionError("catalog down")

    response = await _check(hass, init_integration)

    assert response["checked"] is True
    assert response["success"] is False


@pytest.mark.usefixtures("init_integration")
async def test_check_library_now_rejects_an_unknown_entry(hass: HomeAssistant) -> None:
    """An entry id nobody knows fails validation with Home Assistant's own message."""
    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: "missing"}, blocking=True)

    assert exc_info.value.translation_key == "service_config_entry_not_found"


async def test_check_library_now_rejects_an_unloaded_entry(
    init_integration: MockConfigEntry, hass: HomeAssistant
) -> None:
    """An entry that is set up but not loaded cannot be checked."""
    await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN, SERVICE_REFRESH_DATA, {ATTR_CONFIG_ENTRY_ID: init_integration.entry_id}, blocking=True
        )

    assert exc_info.value.translation_key == "service_config_entry_not_loaded"


async def test_get_copy_status_returns_the_titles_copies(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """The catalog's copy counts and branches come back as the response."""
    info = SimpleNamespace(
        bib_id="501",
        title="Book 1",
        author="An Author",
        isbns=["9780000000001"],
        format="Book",
        year="2021",
        copies_owned=5,
        copies_available=1,
        current_requests=3,
        copies=SimpleNamespace(
            as_dict=lambda: {"total": 5, "available": 1, "checked_out": 4},
            summary=lambda: "5 copies: 4 checked out",
        ),
        branches=[SimpleNamespace(name="Main", available=1, total=2)],
    )
    with patch.object(init_integration.runtime_data.client, "get_copy_status", AsyncMock(return_value=info)):
        response = await hass.services.async_call(
            DOMAIN,
            SERVICE_GET_COPY_STATUS,
            {ATTR_CONFIG_ENTRY_ID: init_integration.entry_id, "bib_id": "501"},
            blocking=True,
            return_response=True,
        )

    assert response is not None
    assert response["copy_summary"] == "5 copies: 4 checked out"
    assert response["branches"] == [{"name": "Main", "available": 1, "total": 2}]


async def test_get_copy_status_failure_is_translated(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """A catalog that cannot answer raises a translated error."""
    failing = AsyncMock(side_effect=PolarisConnectionError("down"))
    with (
        patch.object(init_integration.runtime_data.client, "get_copy_status", failing),
        pytest.raises(HomeAssistantError) as exc_info,
    ):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_GET_COPY_STATUS,
            {ATTR_CONFIG_ENTRY_ID: init_integration.entry_id, "bib_id": "501"},
            blocking=True,
            return_response=True,
        )

    assert exc_info.value.translation_key == "copy_status_failed"
