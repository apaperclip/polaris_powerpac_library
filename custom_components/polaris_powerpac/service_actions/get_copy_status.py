"""Handler for the get_copy_status service action: how many copies of a title are where."""

from typing import TYPE_CHECKING

from aiopolaris_powerpac import PolarisError

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service import async_get_config_entry

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse
    from homeassistant.util.json import JsonValueType

ATTR_BIB_ID = "bib_id"


async def async_handle_get_copy_status(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """
    Look up a title in the card's catalog: copies by status and by branch, and the requests on it.

    The catalog's public pages answer this; the card does not log in.

    Returns:
        The title's details and copy counts.

    Raises:
        ServiceValidationError: If the targeted entry does not exist or is not loaded.
        HomeAssistantError: If the catalog could not be asked or did not know the title.

    """
    entry: PolarisPowerpacConfigEntry = async_get_config_entry(hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID])
    bib_id = call.data[ATTR_BIB_ID]
    try:
        info = await entry.runtime_data.client.get_copy_status(bib_id)
    except PolarisError as exception:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="copy_status_failed",
            translation_placeholders={"bib_id": bib_id},
        ) from exception

    isbns: list[JsonValueType] = list(info.isbns or [])
    copies: JsonValueType = dict(info.copies.as_dict()) if info.copies else None
    branches: list[JsonValueType] = [
        {"name": branch.name, "available": branch.available, "total": branch.total} for branch in info.branches or []
    ]
    return {
        "bib_id": info.bib_id,
        "title": info.title,
        "author": info.author,
        "isbns": isbns,
        "format": info.format,
        "year": info.year,
        "copies_owned": info.copies_owned,
        "copies_available": info.copies_available,
        "current_requests": info.current_requests,
        "copies": copies,
        "copy_summary": info.copies.summary() if info.copies else None,
        "branches": branches,
    }
