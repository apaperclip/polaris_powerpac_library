"""
Custom integration to integrate polaris_powerpac with Home Assistant.

For more details about this integration, please refer to:
https://github.com/apaperclip/polaris_powerpac_library
"""

from typing import TYPE_CHECKING

from aiopolaris_powerpac import PolarisClient

from homeassistant.const import CONF_URL, Platform
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import homeassistant.helpers.config_validation as cv
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_CARD_NUMBER, CONF_PIN, CONF_STATUS_OVERRIDES, DOMAIN, STORAGE_MINOR_VERSION, STORAGE_VERSION
from .coordinator import PolarisPowerpacDataUpdateCoordinator, PolarisPowerpacStore
from .coordinator.base import async_delete_issues
from .data import PolarisPowerpacData
from .service_actions import async_setup_services
from .utils.covers import PolarisPowerpacCoverView
from .utils.frontend import async_register_frontend

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import PolarisPowerpacConfigEntry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.SENSOR,
    Platform.TODO,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """
    Register the service actions, the book covers' address and the dashboard strategy.

    Returns:
        True once they are registered.

    """
    async_setup_services(hass)
    hass.http.register_view(PolarisPowerpacCoverView())
    await async_register_frontend(hass)
    return True


def _store(hass: HomeAssistant, entry: PolarisPowerpacConfigEntry) -> PolarisPowerpacStore:
    return PolarisPowerpacStore(
        hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}", minor_version=STORAGE_MINOR_VERSION
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
) -> None:
    """Set up one library card: restore its history, check the catalog if due, then forward every platform."""
    # Its own cookie jar: the catalog login lives in the session.
    client = PolarisClient(
        entry.data[CONF_URL],
        entry.data[CONF_CARD_NUMBER],
        entry.data[CONF_PIN],
        status_overrides=entry.options.get(CONF_STATUS_OVERRIDES),
        session=async_create_clientsession(hass),
    )
    coordinator = PolarisPowerpacDataUpdateCoordinator(hass, entry, client, _store(hass, entry))
    entry.runtime_data = PolarisPowerpacData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
    )

    await coordinator.async_load()
    coordinator.async_check_library_code()
    await coordinator.async_config_entry_first_refresh()
    for unsubscribe in coordinator.async_schedule():
        entry.async_on_unload(unsubscribe)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
) -> None:
    """Delete the card's stored history and its repair issues along with its entry."""
    await _store(hass, entry).async_remove()
    async_delete_issues(hass, entry.entry_id)
