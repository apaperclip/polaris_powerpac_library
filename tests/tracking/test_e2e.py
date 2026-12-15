"""End-to-end: the real PolarisClient, run_check and the Tracker against the fake catalog."""

from collections import Counter
from datetime import date
import json
import logging

from aiopolaris_powerpac import PolarisAuthError, PolarisClient, PolarisConnectionError, PolarisParseError
import pytest

from custom_components.polaris_powerpac.tracking import Tracker, run_check, summary

from .fake_catalog import CTX, GOOD, FakeCatalog

TODAY = date(2026, 12, 11)


def make_client(url, creds=GOOD, **kw):
    return PolarisClient(url, *creds, **kw)


async def test_run_check_end_to_end(catalog):
    fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        result = await run_check(c, tracker, TODAY)

    kinds = Counter(str(e.type) for e in result.events)
    assert kinds == {"checked_out": 7, "became_overdue": 2, "request_placed": 2}
    assert (result.details_fetched, result.details_pending, result.warnings) == (9, 0, [])
    assert len(result.account.checkouts) == 7 and len(result.titles) == 4

    # request budget: 1 login (2 requests), 2 account pages, 9 details, 1 search + 1 results, 2 availability
    assert fake.logins == 1 and fake.login_attempts == 1
    assert fake.count("itemsout") == 1 and fake.count("requests.aspx") == 1
    assert fake.count("ajaxiteminfo") == 7 and fake.count("ajaxrequestdetails") == 2
    assert fake.count("searchresults") == 1 and fake.count("ajaxResults") == 1
    assert fake.count("ajaxavailability") == 2  # per-copy detail for the 2 waiting holds

    assert [j.title for j in tracker.checked_out(TODAY)][:2] == ["Sample book one", "Sample book two"]
    waiting = tracker.requested(TODAY)
    assert len(waiting) == 2 and waiting[0].request.copy_counts["total"] == 4
    assert summary(tracker, TODAY).overdue == 2


@pytest.mark.parametrize("style", ["absolute", "rooted", "relative"])
async def test_details_links_resolve_in_every_url_style(catalog_factory, style):
    fake, url, _ = await catalog_factory(link_style=style)
    async with make_client(url) as c:
        result = await run_check(c, Tracker(), TODAY)
    assert result.details_fetched == 9 and result.warnings == []
    assert fake.count("ajaxiteminfo") == 7 and "patronaccount/patronaccount" not in " ".join(fake.hits)


async def test_second_check_reuses_session_and_skips_known_details(catalog):
    fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        await run_check(c, tracker, TODAY)
        before = len(fake.hits)
        result = await run_check(c, tracker, TODAY)
    assert result.events == [] and result.details_fetched == 0
    assert fake.logins == 1  # session reused
    later = fake.hits[before:]
    assert not any("ajaxiteminfo" in h or "ajaxrequestdetails" in h for h in later)
    assert len(later) == 6  # itemsout, requests, search, results, 2 availability


async def test_state_survives_json_roundtrip_between_checks(catalog):
    _fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        await run_check(c, tracker, TODAY)
        saved = json.loads(json.dumps(tracker.to_dict()))  # what HA's Store does
        restored = Tracker.from_dict(saved)
        result = await run_check(c, restored, TODAY)
    assert result.events == [] and result.details_fetched == 0
    assert restored.to_dict() == saved
    assert len(restored.checked_out(TODAY)) == 7 and len(restored.requested(TODAY)) == 2
    json.dumps([j.as_row() for j in restored.journeys(TODAY)])


async def test_events_are_json_safe(catalog):
    _, url, _ = catalog
    async with make_client(url) as c:
        result = await run_check(c, Tracker(), TODAY)
    for ev in result.events:
        json.dumps(ev.data)  # HA bus data must be JSON-safe
        assert isinstance(ev.on, date) and ev.record_id and ev.title


async def test_account_page_failure_leaves_tracker_untouched(catalog):
    fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        await run_check(c, tracker, TODAY)
        before = tracker.to_dict()
        fake.fail["itemsout"] = 500
        with pytest.raises(PolarisConnectionError) as err:
            await run_check(c, tracker, date(2026, 12, 12))
    assert err.value.status == 500 and tracker.to_dict() == before


async def test_paginated_list_is_refused_not_misread(catalog):
    fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        await run_check(c, tracker, TODAY)
        before = tracker.to_dict()
        fake.items_out = fake.items_out.replace("</table>", "</table><div>Page 1 of 3</div>")
        with pytest.raises(PolarisParseError, match="3 pages"):
            await run_check(c, tracker, date(2026, 12, 12))
    assert tracker.to_dict() == before  # no false "returned" for books on page 2


async def test_title_search_failure_does_not_block_the_check(catalog):
    fake, url, _ = catalog
    fake.fail["ajaxResults"] = 503
    tracker = Tracker()
    async with make_client(url) as c:
        result = await run_check(c, tracker, TODAY)
    assert result.titles == {} and "Title search" in result.warnings[0]
    assert len(result.events) == 11 and len(tracker.open_loans) == 7


async def test_failed_details_are_retried_next_check(catalog):
    fake, url, _ = catalog
    fake.fail["ajaxiteminfo"] = 500
    tracker = Tracker()
    async with make_client(url) as c:
        first = await run_check(c, tracker, TODAY)
        assert first.details_pending == 7 and len(first.warnings) == 7
        assert len(tracker.open_loans) == 7  # still recorded
        del fake.fail["ajaxiteminfo"]
        second = await run_check(c, tracker, TODAY)
    assert second.details_fetched == 7 and second.details_pending == 0
    assert fake.count("ajaxrequestdetails") == 2  # not refetched


async def test_session_expiry_is_handled_transparently(catalog):
    fake, url, _ = catalog
    tracker = Tracker()
    async with make_client(url) as c:
        await run_check(c, tracker, TODAY)
        fake.expire_sessions()
        result = await run_check(c, tracker, TODAY)
    assert result.events == [] and fake.logins == 2


async def test_bad_credentials_are_tried_exactly_once(catalog):
    """The catalog locks a card after 5 failures: never retry automatically."""
    fake, url, _ = catalog
    async with make_client(url, ("1234", "9999")) as c:
        with pytest.raises(PolarisAuthError, match="incorrect"):
            await run_check(c, Tracker(), TODAY)
    assert fake.login_attempts == 1 and fake.logins == 0
    assert fake.count("itemsout") == 0  # nothing fetched afterwards


async def test_secrets_never_appear_in_logs_or_errors(aiohttp_server, caplog):
    card, pin = "29999000111222", "73914"
    fake = FakeCatalog(good=(card, pin))
    server = await aiohttp_server(fake.app())
    url = f"{server.make_url('/polaris/default.aspx')}?ctx={CTX}"
    caplog.set_level(logging.DEBUG)
    async with make_client(url, (card, pin)) as c:
        await run_check(c, Tracker(), TODAY)
    async with make_client(url, (card, "00000")) as bad:
        with pytest.raises(PolarisAuthError) as err:
            await bad.login()
    assert card not in caplog.text and pin not in caplog.text
    assert card not in str(err.value) and "00000" not in str(err.value)
    assert card not in repr(bad.__dict__.get("_base")) and card not in bad.base_url
