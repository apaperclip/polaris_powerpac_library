"""
The dashboard view strategy, served to the browser.

Home Assistant loads the small loader on every page; it only names the strategy, and the dashboard code it points
to loads when a view uses `strategy: type: custom:polaris-powerpac`. Both addresses carry a fingerprint of the files'
contents, so a browser never mixes a new loader with an old copy of the dashboard code it kept.
"""

import hashlib
from pathlib import Path

from custom_components.polaris_powerpac.const import DOMAIN
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
URL_BASE = f"/{DOMAIN}/frontend"
LOADER = "polaris-powerpac-strategy.js"


def fingerprint() -> str:
    """Return a short hash of every file in the frontend folder."""
    digest = hashlib.sha256()
    for path in sorted(FRONTEND_DIR.glob("*.js")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve the frontend folder and load the strategy's loader on every page."""
    version = await hass.async_add_executor_job(fingerprint)
    await hass.http.async_register_static_paths([StaticPathConfig(URL_BASE, str(FRONTEND_DIR), cache_headers=False)])
    add_extra_js_url(hass, f"{URL_BASE}/{LOADER}?v={version}")
