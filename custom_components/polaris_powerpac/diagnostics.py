"""
Diagnostics support for polaris_powerpac.

https://contributors.home-assistant.io/core/integrations/diagnostics/
"""

from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.const import CONF_CARD_NUMBER, CONF_PIN
from homeassistant.const import CONF_URL
from homeassistant.helpers.redact import async_redact_data

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import PolarisPowerpacConfigEntry

TO_REDACT = {
    CONF_CARD_NUMBER,
    CONF_PIN,
    CONF_URL,
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
) -> dict[str, Any]:
    """
    Return diagnostics for a config entry.

    Returns:
        The redacted entry configuration and the current coordinator state.

    """
    coordinator = entry.runtime_data.coordinator
    data = coordinator.data

    return {
        "entry": {
            "version": entry.version,
            "minor_version": entry.minor_version,
            "state": str(entry.state),
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": str(coordinator.last_exception) if coordinator.last_exception else None,
            "last_success": str(data.last_success),
            "last_full_check": str(data.last_full_check),
            "last_scope": str(data.last_scope),
            "last_error": data.last_error,
            "failing_since": str(data.failing_since),
            "metrics": str(data.metrics),
        },
    }
