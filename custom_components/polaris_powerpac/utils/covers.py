"""
Book covers, served through Home Assistant.

A book sensor's picture is an address on Home Assistant itself, so it loads wherever Home Assistant does — any port,
a phone, remote access — and the browser never contacts the cover service. Home Assistant fetches each cover from the
address the catalog's list gave, keeps the most recently used ones in memory, and serves only covers of books a
loaded card knows, to a holder of that card's token.
"""

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import hmac
from http import HTTPStatus
import re
from typing import TYPE_CHECKING
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from aiohttp import web

from custom_components.polaris_powerpac.const import DOMAIN, LOGGER
from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from custom_components.polaris_powerpac.tracking import Journey
    from homeassistant.core import HomeAssistant

COVER_PATH = f"/api/{DOMAIN}/cover"
CACHE_SIZE = 64
MAX_BYTES = 2_000_000
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=15)
BROWSER_CACHE = "private, max-age=86400"
# Raised when browsers must drop covers they kept: 2 after covers were served cut off at their first part.
ADDRESS_VERSION = 2

# Syndetics names its sizes SC, MC and LC (small, medium, large) at the end of the address.
_SYNDETICS_SIZE = re.compile(r"/[SML]C\.(gif|jpg|png)$", re.IGNORECASE)
SYNDETICS_DOMAIN = "syndetics.com"


def _is_syndetics(host: str | None) -> bool:
    """Whether a host is Syndetics itself or one of its subdomains, never a look-alike such as evilsyndetics.com."""
    return bool(host) and (host == SYNDETICS_DOMAIN or host.endswith(f".{SYNDETICS_DOMAIN}"))


def cover_source(url: str | None) -> str | None:
    """
    Return the address Home Assistant fetches a cover from, or None when the catalog gave none it could load.

    Syndetics covers are asked for in their large size, over https. A relative address belongs to the catalog's page,
    not to any host Home Assistant knows, so it gives no cover.
    """
    if not url:
        return None
    if url.startswith("//"):
        url = f"https:{url}"
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    if _is_syndetics(parts.hostname):
        query = _SYNDETICS_SIZE.sub(r"/LC.\1", parts.query)
        return urlunsplit(("https", "secure.syndetics.com", parts.path, query, parts.fragment))
    return url


def is_placeholder(body: bytes) -> bool:
    """Whether an image is a cover service's stand-in for "no cover": a GIF one pixel wide or high."""
    if body[:6] not in {b"GIF87a", b"GIF89a"} or len(body) < 10:
        return False
    width, height = int.from_bytes(body[6:8], "little"), int.from_bytes(body[8:10], "little")
    return width <= 1 or height <= 1


@dataclass(frozen=True, slots=True)
class Cover:
    """One fetched cover; no body means the service has no cover for the book."""

    body: bytes | None
    content_type: str = ""


class CoverCache:
    """The most recently used covers, by source address, shared by every card."""

    def __init__(self, size: int = CACHE_SIZE) -> None:
        """Start empty."""
        self._size = size
        self._covers: OrderedDict[str, Cover] = OrderedDict()

    def get(self, url: str) -> Cover | None:
        """Return a cached cover and mark it as recently used."""
        cover = self._covers.get(url)
        if cover is not None:
            self._covers.move_to_end(url)
        return cover

    def put(self, url: str, cover: Cover) -> None:
        """Keep a cover, dropping the least recently used one past the limit."""
        self._covers[url] = cover
        self._covers.move_to_end(url)
        while len(self._covers) > self._size:
            self._covers.popitem(last=False)

    def known_missing(self, url: str) -> bool:
        """Whether the service is known to have no cover at this address."""
        cover = self._covers.get(url)
        return cover is not None and cover.body is None


COVERS: HassKey[CoverCache] = HassKey(f"{DOMAIN}_covers")


def cover_cache(hass: HomeAssistant) -> CoverCache:
    """Return the shared cover cache, created on first use."""
    if (cache := hass.data.get(COVERS)) is None:
        cache = hass.data[COVERS] = CoverCache()
    return cache


def cover_picture(hass: HomeAssistant, entry: PolarisPowerpacConfigEntry, journey: Journey) -> str | None:
    """
    Return the picture address for a book's sensor, or None while it has no cover.

    The version part changes with the source address, so a browser drops a cached cover the catalog replaced.
    """
    source = cover_source(journey.cover_url)
    if source is None or cover_cache(hass).known_missing(source):
        return None
    version = hashlib.sha256(f"{ADDRESS_VERSION}:{source}".encode()).hexdigest()[:12]
    return f"{COVER_PATH}/{entry.entry_id}/{journey.id}?token={entry.runtime_data.cover_token}&v={version}"


async def _fetch(hass: HomeAssistant, url: str) -> Cover | None:
    """
    Fetch a cover, or return None when the service failed and a later try may work.

    Returns:
        The cover; one without a body when the service has none for the book.

    """
    try:
        async with async_get_clientsession(hass).get(url, timeout=FETCH_TIMEOUT) as response:
            content_type = response.content_type
            if response.status == HTTPStatus.NOT_FOUND:
                return Cover(None)
            if response.status != HTTPStatus.OK or not content_type.startswith("image/"):
                LOGGER.debug("Cover %s answered %s %s", url, response.status, content_type)
                return None
            body = await response.read()
    except (aiohttp.ClientError, TimeoutError) as err:
        LOGGER.debug("Cover %s could not be fetched: %s", url, err)
        return None
    if len(body) > MAX_BYTES:
        LOGGER.debug("Cover %s is larger than %s bytes", url, MAX_BYTES)
        return None
    return Cover(None) if is_placeholder(body) else Cover(body, content_type)


class PolarisPowerpacCoverView(HomeAssistantView):
    """Serve one book's cover to a holder of its card's token."""

    url = f"{COVER_PATH}/{{entry_id}}/{{journey_id}}"
    name = f"api:{DOMAIN}:cover"
    requires_auth = False  # an <img> sends no login; the card's token in the address stands in for it

    async def get(self, request: web.Request, entry_id: str, journey_id: str) -> web.StreamResponse:
        """
        Return the cover, from memory when it was fetched before.

        Returns:
            The image, or an empty answer saying why there is none.

        """
        hass = request.app[KEY_HASS]
        entry: PolarisPowerpacConfigEntry | None = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        if not hmac.compare_digest(request.query.get("token", ""), entry.runtime_data.cover_token):
            return web.Response(status=HTTPStatus.UNAUTHORIZED)
        journey = entry.runtime_data.coordinator.data.journey(journey_id)
        source = cover_source(journey.cover_url) if journey else None
        if source is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        cache = cover_cache(hass)
        if (cover := cache.get(source)) is None:
            if (cover := await _fetch(hass, source)) is None:
                return web.Response(status=HTTPStatus.BAD_GATEWAY)
            cache.put(source, cover)
        if cover.body is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=cover.body, content_type=cover.content_type, headers={"Cache-Control": BROWSER_CACHE})
