"""Tests for script/demo_catalog.py: the real client and the integration's tracker read the demo like a catalog."""

from datetime import date, timedelta
import importlib
from pathlib import Path
import shutil
from types import ModuleType
from typing import Any

from aiopolaris_powerpac import PolarisAuthError, PolarisClient, client
import pytest
import yaml

from custom_components.polaris_powerpac.tracking import EventType, JourneyState, Tracker, estimate_accuracy, run_check

SCRIPT = Path(__file__).parents[1]
SCENARIO = SCRIPT / "demo-catalog.yaml"


@pytest.fixture
def demo_catalog(monkeypatch: pytest.MonkeyPatch, socket_enabled: None) -> ModuleType:
    """Return the demo catalog module, with the client's pacing off for a fast local server."""
    monkeypatch.syspath_prepend(str(SCRIPT))
    monkeypatch.setattr(client, "DEFAULT_REQUEST_INTERVAL", 0.0)
    return importlib.import_module("demo_catalog")


async def _serve(demo_catalog: ModuleType, aiohttp_server: Any, scenario: Path) -> str:
    server = await aiohttp_server(demo_catalog.build_app(demo_catalog.Scenario(scenario)))
    return f"{server.make_url('/polaris/default.aspx')}?ctx={demo_catalog.CTX}"


async def _check(url: str, tracker: Tracker, today: date) -> list[EventType]:
    async with PolarisClient(url, "1234", "0000") as polaris:
        await polaris.verify_catalog()
        result = await run_check(polaris, tracker, today)
    assert result.warnings == []
    return [event.type for event in result.events]


PHASES = {
    JourneyState.WAITING,
    JourneyState.COPY_FOUND,
    JourneyState.IN_TRANSIT,
    JourneyState.READY,
    JourneyState.SUSPENDED,
    JourneyState.CHECKED_OUT,
    JourneyState.OVERDUE,
}

STORY = """
card: "1234"
pin: "0000"
loop: true
checked_out:
  - { title: Kept Book, author: "Writer, A", checked_out: -9, due: 12, renewals_left: 2,
      progress: [{ due: 30, renewals_left: 1 }, { returned: true }] }
requests:
  - { title: Long Wait, author: "Writer, B", status: waiting, position: 3, of: 9, placed: -21,
      copies: { out: 5, held: 2 }, progress: [{ position: 2 }, { status: ready, pickup_by: 7 },
      { picked_up: { due: 21 } }, { returned: true }] }
  - { title: Late Arrival, author: "Writer, C", starts: 1, status: waiting, position: 6, of: 6 }
  - { title: Halfway, author: "Writer, D", status: waiting, position: 4, of: 4, offset: 2,
      progress: [{ position: 3 }, { status: copy_found }, { status: in_transit }] }
"""


async def _story_check(url: str, tracker: Tracker, today: date) -> list[EventType]:
    """Run one check and log out, as the integration does; the logout moves the story on."""
    async with PolarisClient(url, "1234", "0000") as polaris:
        result = await run_check(polaris, tracker, today)
        await polaris.logout()
    assert result.warnings == []
    return [event.type for event in result.events]


def _state(tracker: Tracker, today: date, title: str) -> JourneyState | None:
    return next((j.state for j in tracker.journeys(today) if j.title == title and j.is_open), None)


class _Clock(date):
    """The demo's calendar, moved on by the test."""

    current = date(2026, 12, 1)

    @classmethod
    def today(cls) -> date:  # type: ignore[override]
        return cls.current


async def test_the_default_scenario_keeps_every_phase_filled_while_it_loops(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At every check, for longer than the stories last, some book is in every phase a dashboard shows."""
    scenario = tmp_path / "demo-catalog.yaml"
    shutil.copy(SCENARIO, scenario)
    monkeypatch.setattr(demo_catalog, "date", _Clock)
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = _Clock.current

    for check in range(20):
        day = today + timedelta(days=check // 3)  # three checks a day, as Home Assistant schedules them
        _Clock.current = day
        assert EventType.RETURN_REVERTED not in await _story_check(url, tracker, day)
        open_states = {journey.state for journey in tracker.journeys(day) if journey.is_open}
        assert open_states >= PHASES, f"check {check}: missing {PHASES - open_states}"
    assert all(journey.cover_url for journey in tracker.journeys(today))
    assert any(r.copy_counts for r in tracker.requests.values() if r.is_open and r.queue_position)
    assert estimate_accuracy(tracker, day).measured > 0  # requests estimated, then ready: the demo measures accuracy


async def test_every_book_has_a_cover(demo_catalog: ModuleType, aiohttp_client: Any, tmp_path: Path) -> None:
    """The demo draws a cover for each book, so dashboards can be designed with pictures."""
    scenario = tmp_path / "demo-catalog.yaml"
    shutil.copy(SCENARIO, scenario)  # the demo saves its progress beside the scenario
    session = await aiohttp_client(demo_catalog.build_app(demo_catalog.Scenario(scenario)))
    response = await session.get("/covers/jacket.svg", params={"isbn": "0"})
    assert response.status == 200
    assert response.content_type == "image/svg+xml"
    assert "<svg" in await response.text()


async def test_progress_moves_the_story_on_after_each_check(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path
) -> None:
    """Each check's logout applies the next step; a lone login does not, and a restart keeps the progress."""
    scenario = tmp_path / "demo-catalog.yaml"
    scenario.write_text(STORY, encoding="utf-8")
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today

    async with PolarisClient(url, "1234", "0000") as polaris:
        await polaris.login()  # the config flow checks the card this way; the story must not move
    await _story_check(url, tracker, today)
    long_wait = next(r for r in tracker.requests.values() if r.title == "Long Wait")
    assert long_wait.queue_position == 3
    assert _state(tracker, today, "Halfway") is JourneyState.COPY_FOUND  # offset: two steps in already
    assert _state(tracker, today, "Late Arrival") is None

    assert EventType.RENEWED in await _story_check(url, tracker, today)
    assert long_wait.queue_position == 2
    assert _state(tracker, today, "Halfway") is JourneyState.IN_TRANSIT
    late = next(r for r in tracker.requests.values() if r.title == "Late Arrival")
    assert late.placed_date == today  # starts: placed mid-story, dated that day

    assert EventType.RETURNED in await _story_check(url, tracker, today)  # Kept Book
    assert _state(tracker, today, "Long Wait") is JourneyState.READY

    events = await _story_check(url, tracker, today)
    assert EventType.REQUEST_FULFILLED in events
    assert EventType.RETURN_REVERTED not in events  # Kept Book borrowed again: a new copy, not the same loan
    assert _state(tracker, today, "Long Wait") is JourneyState.CHECKED_OUT

    restarted = await _serve(demo_catalog, aiohttp_server, scenario)
    async with PolarisClient(restarted, "1234", "0000") as polaris:
        await polaris.login()
        account = await polaris.get_account()
    titles = {c.title for c in account.checkouts} | {h.title for h in account.holds}
    assert "Kept Book" in titles  # borrowed again
    assert "Long Wait" not in titles  # returned after its pickup
    assert "Late Arrival" in titles


async def test_a_finished_story_starts_again_with_loop(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path
) -> None:
    """With loop: true, a returned book is borrowed again and a picked-up request, once returned, is placed again."""
    scenario = tmp_path / "demo-catalog.yaml"
    scenario.write_text(STORY, encoding="utf-8")
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today

    for _ in range(5):
        await _story_check(url, tracker, today)
    assert _state(tracker, today, "Long Wait") is None  # returned
    assert _state(tracker, today, "Kept Book") is JourneyState.CHECKED_OUT  # borrowed again
    assert len([loan for loan in tracker.loans.values() if loan.title == "Kept Book"]) == 2

    await _story_check(url, tracker, today)
    assert _state(tracker, today, "Long Wait") is JourneyState.WAITING  # placed again
    assert len([r for r in tracker.requests.values() if r.title == "Long Wait"]) == 2


async def test_editing_the_scenario_picks_up_and_returns_books(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path
) -> None:
    """Moving a request to checked_out is a pickup linked to the request; removing a loan is a return."""
    scenario = tmp_path / "demo-catalog.yaml"
    scenario.write_text(STORY, encoding="utf-8")
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today
    await _check(url, tracker, today)

    data = yaml.safe_load(scenario.read_text(encoding="utf-8"))
    request = data["requests"].pop(0)
    data["checked_out"] = [{"title": request["title"], "author": request["author"], "checked_out": 1, "due": 22}]
    scenario.write_text(yaml.safe_dump(data), encoding="utf-8")
    events = await _check(url, tracker, today + timedelta(days=1))

    assert EventType.REQUEST_FULFILLED in events
    assert EventType.RETURNED in events
    picked_up = next(j for j in tracker.journeys(today + timedelta(days=1)) if j.title == request["title"])
    assert picked_up.request is not None
    assert picked_up.loan is not None
    assert next(j for j in tracker.journeys(today) if j.title == "Kept Book").state is JourneyState.RETURNED


async def test_a_wrong_pin_is_refused(demo_catalog: ModuleType, aiohttp_server: Any) -> None:
    """The login answers a wrong PIN the way a real catalog does."""
    url = await _serve(demo_catalog, aiohttp_server, SCENARIO)
    async with PolarisClient(url, "1234", "9999") as polaris:
        with pytest.raises(PolarisAuthError, match="incorrect"):
            await polaris.login()
