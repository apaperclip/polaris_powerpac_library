"""
Diagnostics support for polaris_powerpac.

The download holds the card's stored history, which is the user's reading list; the card number, PIN, catalog
address, the entry's unique ID (a hash of the card number) and its title (the cardholder's name) are redacted.

https://contributors.home-assistant.io/core/integrations/diagnostics/
"""

from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from custom_components.polaris_powerpac.const import CONF_CARD_NUMBER, CONF_PIN
from homeassistant.const import CONF_URL
from homeassistant.helpers.redact import REDACTED, async_redact_data

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import PolarisPowerpacConfigEntry

TO_REDACT = {
    CONF_CARD_NUMBER,
    CONF_PIN,
    CONF_URL,
}


def _library_version() -> str | None:
    try:
        return version("aiopolaris-powerpac")
    except PackageNotFoundError:
        return None


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: PolarisPowerpacConfigEntry,
) -> dict[str, Any]:
    """
    Return diagnostics for a config entry.

    Returns:
        The redacted entry, the state of the checks, and the stored history.

    """
    coordinator = entry.runtime_data.coordinator
    data = coordinator.data
    library_version = await hass.async_add_executor_job(_library_version)

    return {
        "entry": {
            "title": REDACTED,
            "unique_id": REDACTED,
            "version": entry.version,
            "minor_version": entry.minor_version,
            "state": str(entry.state),
            "pref_disable_polling": entry.pref_disable_polling,
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "library_version": library_version,
        "catalog": {
            "has_library_code": bool(coordinator.client.ctx),
        },
        "checks": {
            "today": _iso(data.today),
            "last_success": _iso(data.last_success),
            "last_full_check": _iso(data.last_full_check),
            "last_scope": data.last_scope.value if data.last_scope else None,
            "last_check_attempt": _iso(coordinator.last_check_attempt),
            "last_error": data.last_error,
            "failing_since": _iso(data.failing_since),
            "last_warnings": coordinator.last_warnings,
            "last_update_success": coordinator.last_update_success,
            "last_exception": str(coordinator.last_exception) if coordinator.last_exception else None,
        },
        "counts": {
            "journeys": len(data.journeys),
            "checked_out": len(data.checked_out),
            "requested": len(data.requested),
            "recently_finished": len(data.recently_finished),
        },
        "tracker": coordinator.tracker.to_dict(),
    }
