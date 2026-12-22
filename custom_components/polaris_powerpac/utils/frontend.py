"""
The dashboard view strategy, served to the browser.

Home Assistant loads the small loader on every page; it only names the strategy, and the dashboard code it points
to loads when a view uses `strategy: type: custom:polaris-powerpac`. Both addresses carry the integration's version,
so an update reaches browsers without a hard refresh.
"""

from pathlib import Path

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_loaded_integration

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
URL_BASE = f"/{DOMAIN}/frontend"
LOADER = "polaris-powerpac-strategy.js"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the frontend folder and load the strategy's loader on every page."""
    version = async_get_loaded_integration(hass, DOMAIN).version
    await hass.http.async_register_static_paths([StaticPathConfig(URL_BASE, str(FRONTEND_DIR), cache_headers=False)])
    add_extra_js_url(hass, f"{URL_BASE}/{LOADER}?v={version}")
