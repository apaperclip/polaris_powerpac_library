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

from custom_components.polaris_powerpac.tracking import EventType, JourneyState, Tracker, run_check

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


async def test_the_default_scenario_shows_every_state(demo_catalog: ModuleType, aiohttp_server: Any) -> None:
    """The scenario shipped as the default gives a dashboard every state, with details and copy counts."""
    url = await _serve(demo_catalog, aiohttp_server, SCENARIO)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today

    await _check(url, tracker, today)

    states = {journey.state for journey in tracker.journeys(today)}
    assert states >= {
        JourneyState.CHECKED_OUT,
        JourneyState.OVERDUE,
        JourneyState.WAITING,
        JourneyState.COPY_FOUND,
        JourneyState.IN_TRANSIT,
        JourneyState.READY,
        JourneyState.SUSPENDED,
        JourneyState.CANCELLED,
    }
    night_train = next(r for r in tracker.requests.values() if r.title == "Notes from the Night Train")
    assert night_train.queue_position == 3
    assert night_train.copy_counts is not None
    assert night_train.copy_counts["checked_out"] == 5
    assert all(loan.checkout_date for loan in tracker.loans.values())


async def test_editing_the_scenario_picks_up_and_returns_books(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path
) -> None:
    """Moving a request to checked_out is a pickup linked to the request; removing a loan is a return."""
    scenario = tmp_path / "demo-catalog.yaml"
    shutil.copy(SCENARIO, scenario)
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today
    await _check(url, tracker, today)

    data = yaml.safe_load(scenario.read_text(encoding="utf-8"))
    ready = next(b for b in data["requests"] if b["status"] == "ready")
    data["requests"].remove(ready)
    data["checked_out"].append({"title": ready["title"], "author": ready["author"], "checked_out": 1, "due": 22})
    returned = data["checked_out"].pop(0)
    scenario.write_text(yaml.safe_dump(data), encoding="utf-8")
    events = await _check(url, tracker, today + timedelta(days=1))

    assert EventType.REQUEST_FULFILLED in events
    assert EventType.RETURNED in events
    picked_up = next(j for j in tracker.journeys(today + timedelta(days=1)) if j.title == ready["title"])
    assert picked_up.request is not None
    assert picked_up.loan is not None
    assert next(j for j in tracker.journeys(today) if j.title == returned["title"]).state is JourneyState.RETURNED


async def test_a_wrong_pin_is_refused(demo_catalog: ModuleType, aiohttp_server: Any) -> None:
    """The login answers a wrong PIN the way a real catalog does."""
    url = await _serve(demo_catalog, aiohttp_server, SCENARIO)
    async with PolarisClient(url, "1234", "9999") as polaris:
        with pytest.raises(PolarisAuthError, match="incorrect"):
            await polaris.login()


async def test_progress_moves_the_story_on_after_each_check(
    demo_catalog: ModuleType, aiohttp_server: Any, tmp_path: Path
) -> None:
    """Each check's logout applies the next step; a lone login does not, and a restart keeps the progress."""
    scenario = tmp_path / "demo-catalog.yaml"
    shutil.copy(SCENARIO, scenario)
    url = await _serve(demo_catalog, aiohttp_server, scenario)
    tracker = Tracker()
    today = date.today()  # noqa: DTZ011 - the demo serves dates relative to the machine's today

    async def check() -> list[EventType]:
        async with PolarisClient(url, "1234", "0000") as polaris:
            result = await run_check(polaris, tracker, today)
            await polaris.logout()
        assert result.warnings == []
        return [event.type for event in result.events]

    def state(title: str) -> JourneyState:
        return next(j for j in tracker.journeys(today) if j.title == title).state

    async with PolarisClient(url, "1234", "0000") as polaris:
        await polaris.login()  # the config flow checks the card this way; the story must not move
    await check()
    night_train = next(r for r in tracker.requests.values() if r.title == "Notes from the Night Train")
    assert night_train.queue_position == 3

    assert "The Borrowed Hour" not in {r.title for r in tracker.requests.values()}

    assert EventType.RENEWED in await check()
    assert night_train.queue_position == 2
    borrowed_hour = next(r for r in tracker.requests.values() if r.title == "The Borrowed Hour")
    assert borrowed_hour.placed_date == today
    assert state("Small Hours") is JourneyState.READY

    events = await check()
    assert EventType.REQUEST_FULFILLED in events
    assert EventType.RETURNED in events
    assert state("A Field Guide to Clouds") is JourneyState.RETURNED

    restarted = await _serve(demo_catalog, aiohttp_server, scenario)
    async with PolarisClient(restarted, "1234", "0000") as polaris:
        await polaris.login()
        account = await polaris.get_account()
    assert "A Field Guide to Clouds" not in {c.title for c in account.checkouts}
