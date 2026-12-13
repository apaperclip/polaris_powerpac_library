"""Handler for the refresh_data service action: check the library now."""

from datetime import timedelta
from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.helpers.service import async_get_config_entry
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse

# A call this soon after the last catalog check is answered from the stored data.
MIN_INTERVAL = timedelta(minutes=5)


async def async_handle_refresh_data(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """
    Check the card's catalog now, with the same scope rule as the scheduled checks.

    Before the day's full check has succeeded this is a full check, afterwards a requests-only one, and nothing at
    all while no request is open.

    Returns:
        Whether the catalog was asked, what the check read, and when the data last came from the catalog.

    Raises:
        ServiceValidationError: If the targeted entry does not exist or is not loaded.

    """
    entry: PolarisPowerpacConfigEntry = async_get_config_entry(hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID])
    coordinator = entry.runtime_data.coordinator
    attempt = coordinator.last_check_attempt

    if attempt is None or dt_util.utcnow() - attempt >= MIN_INTERVAL:
        await coordinator.async_refresh()

    data = coordinator.data
    checked = coordinator.last_check_attempt != attempt
    return {
        "checked": checked,
        "success": coordinator.last_update_success and data.last_error is None,
        "scope": data.last_scope.value if checked and data.last_scope else None,
        "last_success": data.last_success.isoformat() if data.last_success else None,
    }
