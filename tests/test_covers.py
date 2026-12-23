"""Tests for book covers: the source address, the cache, and serving them through Home Assistant."""

import asyncio
from datetime import date, datetime, timedelta
from http import HTTPStatus
from typing import Any
from unittest.mock import Mock

from aiohttp.streams import StreamReader
from aiopolaris_powerpac import Account
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse

from custom_components.polaris_powerpac.const import DOMAIN
from custom_components.polaris_powerpac.utils import covers
from custom_components.polaris_powerpac.utils.covers import Cover, CoverCache, cover_source, is_placeholder
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

TODAY = date(2026, 12, 12)
CATALOG_COVER = "https://secure.syndetics.com/index.aspx?isbn=9780000000001/MC.gif"
SOURCE = "https://secure.syndetics.com/index.aspx?isbn=9780000000001/LC.gif"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
BLANK_GIF = b"GIF89a\x01\x00\x01\x00" + b"\x00" * 30


@pytest.mark.parametrize(
    ("given", "source"),
    [
        (CATALOG_COVER, SOURCE),
        (
            "http://syndetics.com/index.aspx?isbn=9780000000001/sc.jpg&client=example",
            "https://secure.syndetics.com/index.aspx?isbn=9780000000001/sc.jpg&client=example",
        ),
        (
            "//secure.syndetics.com/index.aspx?isbn=9780000000001/SC.GIF",
            "https://secure.syndetics.com/index.aspx?isbn=9780000000001/LC.GIF",
        ),
        ("https://covers.example.org/9780000000001.jpg", "https://covers.example.org/9780000000001.jpg"),
        # look-alike hosts are not Syndetics: used as given, never rewritten to Syndetics
        (
            "https://evilsyndetics.com/index.aspx?isbn=9780000000001/MC.gif",
            "https://evilsyndetics.com/index.aspx?isbn=9780000000001/MC.gif",
        ),
        (
            "https://syndetics.com.example.org/index.aspx?isbn=9780000000001/MC.gif",
            "https://syndetics.com.example.org/index.aspx?isbn=9780000000001/MC.gif",
        ),
        ("http://localhost:8765/covers/jacket.svg?isbn=1", "http://localhost:8765/covers/jacket.svg?isbn=1"),
        ("cover.gif?isbn=9780000000001", None),
        ("javascript:alert(1)", None),
        ("", None),
        (None, None),
    ],
)
def test_cover_source(given: str | None, source: str | None) -> None:
    """Syndetics covers come large over https, other absolute addresses as given, and relative ones not at all."""
    assert cover_source(given) == source


@pytest.mark.parametrize(
    ("body", "placeholder"),
    [
        (BLANK_GIF, True),
        (b"GIF87a\x01\x00\x40\x00" + b"\x00" * 30, True),
        (b"GIF89a\x40\x00\x60\x00" + b"\x00" * 30, False),
        (JPEG, False),
        (b"GIF89a", False),
    ],
)
def test_is_placeholder(body: bytes, placeholder: bool) -> None:
    """A GIF one pixel wide or high is a cover service's "no cover"; real images are not."""
    assert is_placeholder(body) is placeholder


def test_the_cache_drops_the_least_recently_used_cover() -> None:
    """Past its size the cache forgets the cover used longest ago, so memory stays bounded without cleanup."""
    cache = CoverCache(size=2)
    cache.put("a", Cover(b"a", "image/gif"))
    cache.put("b", Cover(None))
    assert cache.get("a") is not None  # a is now the most recently used
    cache.put("c", Cover(b"c", "image/gif"))

    assert cache.get("b") is None
    assert cache.get("a") is not None
    assert cache.known_missing("c") is False
    cache.put("d", Cover(None))
    assert cache.known_missing("d") is True


@pytest.fixture
async def covered(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up a card with one book that has a cover and one that has none.

    Returns:
        The loaded config entry.

    """
    freezer.move_to(datetime(2026, 12, 12, 7, tzinfo=dt_util.get_default_time_zone()))
    with_cover = mock_api.loan(1, TODAY + timedelta(days=8), title="With Cover")
    with_cover.cover_url = CATALOG_COVER
    mock_api.account = Account(
        checkouts=[with_cover, mock_api.loan(2, TODAY + timedelta(days=9), title="No Cover")], holds=[]
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def _picture(hass: HomeAssistant, entry: MockConfigEntry, title: str) -> str | None:
    journey = next(j for j in entry.runtime_data.coordinator.data.checked_out if j.title == title)
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{journey.id}_status")
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state.attributes.get("entity_picture")


async def test_a_book_with_a_cover_pictures_it_through_home_assistant(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """The picture is an address on Home Assistant; the cover is fetched once, large, then served from memory."""
    aioclient_mock.get(SOURCE, content=JPEG, headers={"Content-Type": "image/jpeg"})
    picture = _picture(hass, covered, "With Cover")
    assert picture is not None
    assert picture.startswith(f"/api/{DOMAIN}/cover/{covered.entry_id}/")
    assert f"token={covered.runtime_data.cover_token}" in picture
    assert _picture(hass, covered, "No Cover") is None

    client = await hass_client_no_auth()
    for _ in range(2):
        response = await client.get(picture)
        assert response.status == HTTPStatus.OK
        assert await response.read() == JPEG
        assert response.headers["Content-Type"] == "image/jpeg"
        assert "max-age" in response.headers["Cache-Control"]
    assert aioclient_mock.call_count == 1


async def test_a_cover_without_the_cards_token_is_refused(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Without the token, or for a card or book that does not exist, nothing is fetched."""
    picture = _picture(hass, covered, "With Cover")
    assert picture is not None
    path = picture.split("?")[0]
    client = await hass_client_no_auth()

    assert (await client.get(path)).status == HTTPStatus.UNAUTHORIZED
    assert (await client.get(f"{path}?token=wrong")).status == HTTPStatus.UNAUTHORIZED
    token = covered.runtime_data.cover_token
    assert (await client.get(f"/api/{DOMAIN}/cover/unknown/x?token={token}")).status == HTTPStatus.NOT_FOUND
    book_gone = f"/api/{DOMAIN}/cover/{covered.entry_id}/unknown?token={token}"
    assert (await client.get(book_gone)).status == HTTPStatus.NOT_FOUND
    assert aioclient_mock.call_count == 0


async def test_a_services_blank_image_means_no_cover(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Syndetics' one-pixel stand-in is remembered as "no cover", and the sensor drops its picture at the next update."""
    aioclient_mock.get(SOURCE, content=BLANK_GIF, headers={"Content-Type": "image/gif"})
    picture = _picture(hass, covered, "With Cover")
    assert picture is not None
    client = await hass_client_no_auth()

    assert (await client.get(picture)).status == HTTPStatus.NOT_FOUND
    covered.runtime_data.coordinator.async_update_listeners()
    await hass.async_block_till_done()
    assert _picture(hass, covered, "With Cover") is None


@pytest.mark.parametrize(
    ("status", "content_type", "exc"),
    [
        (HTTPStatus.INTERNAL_SERVER_ERROR, "text/html", None),
        (HTTPStatus.OK, "text/html", None),
        (HTTPStatus.OK, "image/jpeg", TimeoutError),
    ],
)
async def test_a_failing_cover_service_is_tried_again_later(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
    status: HTTPStatus,
    content_type: str,
    exc: type[Exception] | None,
) -> None:
    """An error, a page instead of an image or a timeout is not remembered: the next view asks again."""
    aioclient_mock.get(SOURCE, status=status, content=b"x", headers={"Content-Type": content_type}, exc=exc)
    picture = _picture(hass, covered, "With Cover")
    assert picture is not None
    client = await hass_client_no_auth()

    assert (await client.get(picture)).status == HTTPStatus.BAD_GATEWAY
    assert (await client.get(picture)).status == HTTPStatus.BAD_GATEWAY
    assert aioclient_mock.call_count == 2
    assert _picture(hass, covered, "With Cover") is not None


async def test_a_cover_the_service_does_not_have_is_not_found(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """A 404 from the service is remembered as "no cover"."""
    aioclient_mock.get(SOURCE, status=HTTPStatus.NOT_FOUND)
    picture = _picture(hass, covered, "With Cover")
    assert picture is not None
    client = await hass_client_no_auth()

    assert (await client.get(picture)).status == HTTPStatus.NOT_FOUND
    assert (await client.get(picture)).status == HTTPStatus.NOT_FOUND
    assert aioclient_mock.call_count == 1


def _trickled(data: bytes) -> StreamReader:
    """A response body that arrives in two parts, the second on a later turn of the event loop, as from a real server."""
    stream = StreamReader(Mock(_reading_paused=False), limit=2**16)
    half = len(data) // 2
    stream.feed_data(data[:half])

    def rest() -> None:
        stream.feed_data(data[half:])
        stream.feed_eof()

    asyncio.get_running_loop().call_soon(rest)
    return stream


async def test_a_cover_arriving_in_parts_is_served_whole(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A large cover comes in several parts; all of them are kept, not only the first."""
    monkeypatch.setattr(AiohttpClientMockResponse, "content", property(lambda self: _trickled(self.response)))
    large = JPEG + bytes(range(256)) * 400
    aioclient_mock.get(SOURCE, content=large, headers={"Content-Type": "image/jpeg"})
    client = await hass_client_no_auth()
    response = await client.get(_picture(hass, covered, "With Cover"))
    assert response.status == HTTPStatus.OK
    assert await response.read() == large


async def test_a_cover_over_the_size_limit_is_not_kept(
    hass: HomeAssistant,
    covered: MockConfigEntry,
    hass_client_no_auth: Any,
    aioclient_mock: AiohttpClientMocker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cover past the size limit is refused and asked for again next time."""
    monkeypatch.setattr(AiohttpClientMockResponse, "content", property(lambda self: _trickled(self.response)))
    monkeypatch.setattr(covers, "MAX_BYTES", 1000)
    aioclient_mock.get(SOURCE, content=JPEG + b"\x00" * 1500, headers={"Content-Type": "image/jpeg"})
    client = await hass_client_no_auth()
    assert (await client.get(_picture(hass, covered, "With Cover"))).status == HTTPStatus.BAD_GATEWAY
