"""Service action registration for polaris_powerpac."""

from typing import TYPE_CHECKING

import probatio

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import SupportsResponse, callback
from homeassistant.helpers import config_validation as cv

from .get_copy_status import ATTR_BIB_ID, async_handle_get_copy_status
from .refresh_data import async_handle_refresh_data

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse

SERVICE_REFRESH_DATA = "refresh_data"
SERVICE_GET_COPY_STATUS = "get_copy_status"

REFRESH_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
    },
)
GET_COPY_STATUS_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required(ATTR_BIB_ID): cv.string,
    },
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's service actions once, at component level."""

    async def handle_refresh_data(call: ServiceCall) -> ServiceResponse:
        """
        Run the refresh_data action.

        Returns:
            The handler's response data.

        """
        return await async_handle_refresh_data(hass, call)

    async def handle_get_copy_status(call: ServiceCall) -> ServiceResponse:
        """
        Run the get_copy_status action.

        Returns:
            The handler's response data.

        """
        return await async_handle_get_copy_status(hass, call)

    if not hass.services.has_service(DOMAIN, SERVICE_REFRESH_DATA):
        hass.services.async_register(
            DOMAIN,
            SERVICE_REFRESH_DATA,
            handle_refresh_data,
            schema=REFRESH_DATA_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_GET_COPY_STATUS):
        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_COPY_STATUS,
            handle_get_copy_status,
            schema=GET_COPY_STATUS_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
