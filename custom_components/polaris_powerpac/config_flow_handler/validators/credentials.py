"""Validation of a catalog address and a library card against the catalog itself."""

from typing import TYPE_CHECKING

from aiopolaris_powerpac import PolarisClient, normalize_catalog_url
from yarl import URL

from homeassistant.helpers.aiohttp_client import async_create_clientsession

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def validate_login(hass: HomeAssistant, url: str, card_number: str, pin: str) -> str:
    """
    Find the catalog behind a URL and log in to it once with the card.

    A failed login counts towards the catalog's lockout, so this runs only when the user submits a form.

    Args:
        hass: The Home Assistant instance.
        url: Any page of the catalog, or the library's homepage.
        card_number: The library card number.
        pin: The card's PIN.

    Returns:
        The catalog address to store: its base URL, with the library code (`ctx`) when the catalog has one.

    Raises:
        ValueError: If the URL is malformed.
        PolarisNotCatalogError: If the URL is not, and does not link to, a PowerPAC catalog.
        PolarisConnectionError: If the catalog cannot be reached.
        PolarisAuthError: If the catalog refuses the card or PIN.

    """
    normalize_catalog_url(url)
    session = async_create_clientsession(hass, auto_cleanup=False)
    try:
        client = PolarisClient(url, card_number, pin, session=session)
        base_url = await client.verify_catalog()
        await client.login()
    finally:
        session.detach()
    return str(URL(base_url).with_query(ctx=client.ctx)) if client.ctx else base_url


__all__ = ["validate_login"]
