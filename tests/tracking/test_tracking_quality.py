"""
Properties the tracking package keeps from the library it came from.

It runs inside Home Assistant's event loop, so it must not block; its enums end up in states and events, so they are
strings; and what it stores must never hold the card number or PIN.
"""

import ast
from datetime import date
import enum
import inspect
import json
from pathlib import Path

from aiopolaris_powerpac import PolarisClient

from custom_components.polaris_powerpac import tracking
from custom_components.polaris_powerpac.tracking import Tracker, run_check

TRACKING_MODULES = sorted(Path(tracking.__file__).parent.glob("*.py"))


def test_run_check_is_a_coroutine() -> None:
    assert inspect.iscoroutinefunction(run_check)


def test_tracking_code_does_no_blocking_io() -> None:
    banned_modules = {
        "requests",
        "urllib3",
        "httpx",
        "urllib.request",
        "http.client",
        "socket",
        "subprocess",
        "smtplib",
        "ftplib",
        "sqlite3",
    }
    banned_calls = {"open", "print", "input", "exec", "eval"}
    problems = []
    for path in TRACKING_MODULES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                problems += [f"{path.name}: import {a.name}" for a in node.names if a.name in banned_modules]
            elif isinstance(node, ast.ImportFrom) and node.module in banned_modules:
                problems.append(f"{path.name}: from {node.module}")
            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in banned_calls:
                    problems.append(f"{path.name}:{node.lineno}: {func.id}()")
                if (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and (func.value.id, func.attr) == ("time", "sleep")
                ):
                    problems.append(f"{path.name}:{node.lineno}: time.sleep()")
    assert problems == []


def test_tracking_never_imports_home_assistant() -> None:
    imports = [
        f"{path.name}: {name}"
        for path in TRACKING_MODULES
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        for name in (
            [a.name for a in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
        if name == "homeassistant" or name.startswith("homeassistant.")
    ]
    assert imports == []


def test_public_enums_are_strenums() -> None:
    enums = {name: obj for name, obj in vars(tracking).items() if isinstance(obj, type) and issubclass(obj, enum.Enum)}
    for name, kind in enums.items():
        assert issubclass(kind, enum.StrEnum), name
    assert set(enums) >= {"JourneyState", "EventType", "RequestOutcome", "ProjectionMethod", "StepKind", "CheckScope"}


async def test_credentials_are_not_in_saved_state(catalog_factory) -> None:
    card, pin = "29999000111222", "73914"
    _, url, _ = await catalog_factory(good=(card, pin))
    client = PolarisClient(url, card, pin)
    tracker = Tracker()
    async with client:
        await run_check(client, tracker, date(2026, 12, 11))
    text = json.dumps(tracker.to_dict())
    assert card not in text
    assert pin not in text
    for journey in tracker.journeys(date(2026, 12, 11)):
        row = json.dumps(journey.as_row())
        assert card not in row
        assert pin not in row
