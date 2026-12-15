"""
Status titles with emoji, shared by the To-do lists and the calendars.

Titles put the book's title first and its status after it: `Project Hail Mary · 📬 Ready, pick up by Dec 17`. Day
counts and "due tomorrow" count from the data's `today`, so they change with the midnight rebuild.

The words are English only for now: Home Assistant offers no translation category for composed item and event
titles, and only `en.json` exists.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.const import CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS
from custom_components.polaris_powerpac.tracking import JourneyState

from .blocking import block_date, block_overdue_days

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from custom_components.polaris_powerpac.tracking import Journey

SEPARATOR = " · "

EMOJI = {
    JourneyState.WAITING: "⏳",
    JourneyState.COPY_FOUND: "🔍",
    JourneyState.IN_TRANSIT: "🚚",
    JourneyState.SUSPENDED: "⏸️",
    JourneyState.READY: "📬",
    JourneyState.CHECKED_OUT: "📖",
    JourneyState.OVERDUE: "⚠️",
    JourneyState.RETURNED: "✅",
    JourneyState.CANCELLED: "❌",
    JourneyState.EXPIRED: "⌛",
    JourneyState.UNCLAIMED: "📭",
    JourneyState.NOT_SUPPLIED: "🚫",
    JourneyState.REMOVED: "❔",
}
DUE_SOON = "⏰"
BLOCKED = "⛔"

LABEL = {
    JourneyState.WAITING: "Waiting",
    JourneyState.COPY_FOUND: "Copy found",
    JourneyState.IN_TRANSIT: "In transit",
    JourneyState.SUSPENDED: "Suspended",
    JourneyState.READY: "Ready",
    JourneyState.CHECKED_OUT: "Checked out",
    JourneyState.OVERDUE: "Overdue",
    JourneyState.RETURNED: "Returned",
    JourneyState.CANCELLED: "Cancelled",
    JourneyState.EXPIRED: "Expired",
    JourneyState.UNCLAIMED: "Not picked up",
    JourneyState.NOT_SUPPLIED: "Not supplied",
    JourneyState.REMOVED: "Removed",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class TitleRules:
    """What a title depends on besides the book: the day it is built for and the card's options."""

    today: date
    due_soon_days: int
    block_overdue_days: int

    @classmethod
    def for_card(cls, today: date, options: Mapping[str, Any]) -> TitleRules:
        """
        Build the rules from the day and the card's options.

        Returns:
            The rules.

        """
        return cls(
            today=today,
            due_soon_days=int(options.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS)),
            block_overdue_days=block_overdue_days(options),
        )


@dataclass(frozen=True, slots=True)
class Span:
    """One calendar entry's worth of a book's journey: inclusive dates, title and description."""

    start: date
    end: date
    summary: str
    description: str


def short_date(day: date) -> str:
    """
    Format a date the way titles show it.

    Returns:
        The month's abbreviation and the day, such as "Dec 17".

    """
    return f"{day:%b} {day.day}"


def _days(count: int) -> str:
    return f"{count} day" if count == 1 else f"{count} days"


def _parse(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def status(journey: Journey, rules: TitleRules, *, with_dates: bool = True) -> str:
    """
    Describe where a book is now, emoji first.

    Args:
        journey: The book.
        rules: The day and the card's options.
        with_dates: False for To-do items, whose due column already shows the key date.

    Returns:
        The status part of a title, such as "⏳ Waiting #3 of 9, ready ~Dec 20".

    """
    state = journey.state
    row = journey.as_row()
    emoji = EMOJI[state]
    estimate = _parse(row["estimated_ready"])

    match state:
        case JourneyState.WAITING:
            text = f"{emoji} Waiting"
            if row["position"] and row["queue_length"]:
                text += f" #{row['position']} of {row['queue_length']}"
            elif row["position"]:
                text += f" #{row['position']}"
            if with_dates and estimate:
                text += f", ready ~{short_date(estimate)}"
            return text
        case JourneyState.COPY_FOUND | JourneyState.IN_TRANSIT:
            text = f"{emoji} {LABEL[state]}"
            return f"{text}, ready ~{short_date(estimate)}" if with_dates and estimate else text
        case JourneyState.READY:
            pickup_by = _parse(row["pickup_by"])
            return (
                f"{emoji} Ready, pick up by {short_date(pickup_by)}" if with_dates and pickup_by else f"{emoji} Ready"
            )
        case JourneyState.CHECKED_OUT:
            return _checked_out(row, rules, with_dates=with_dates)
        case JourneyState.OVERDUE:
            return _overdue(journey, row["days_overdue"] or 0, rules)
        case JourneyState.RETURNED:
            returned = _parse(row["returned_on"]) or journey.end
            return f"{emoji} Returned {short_date(returned)}" if with_dates else f"{emoji} Returned"
        case _:
            return f"{emoji} {LABEL[state]}"


def _checked_out(row: dict[str, object], rules: TitleRules, *, with_dates: bool) -> str:
    until_due = row["days_until_due"]
    if isinstance(until_due, int) and 0 <= until_due <= rules.due_soon_days:
        when = {0: "today", 1: "tomorrow"}.get(until_due, f"in {_days(until_due)}")
        return f"{DUE_SOON} Due {when}"
    due = _parse(row["due_date"] if isinstance(row["due_date"], str) else None)
    if with_dates and due:
        return f"{EMOJI[JourneyState.CHECKED_OUT]} Due {short_date(due)}"
    return f"{EMOJI[JourneyState.CHECKED_OUT]} Checked out"


def _overdue(journey: Journey, days_overdue: int, rules: TitleRules) -> str:
    text = f"Overdue {_days(days_overdue)}"
    blocks = block_date(journey, rules.block_overdue_days)
    if blocks is None:
        return f"{EMOJI[JourneyState.OVERDUE]} {text}"
    if blocks <= rules.today:
        return f"{BLOCKED} {text}, checkouts blocked"
    return f"{EMOJI[JourneyState.OVERDUE]} {text}, blocks checkouts {short_date(blocks)}"


def title(status_text: str, journey: Journey) -> str:
    """
    Put the book's title and its status together, title first.

    Returns:
        The full title.

    """
    return f"{journey.title}{SEPARATOR}{status_text}"


def headline(journey: Journey, rules: TitleRules) -> str:
    """
    Title a whole journey: where the book is now, or how its journey ended.

    Returns:
        The full title.

    """
    return title(status(journey, rules) if journey.is_open else _outcome(journey), journey)


def stages(journey: Journey, rules: TitleRules) -> list[Span]:
    """
    Split a book's journey into one span per stage, each titled as it ended.

    Past stages keep their own emoji, so the calendar reads as the book's history: a waiting stage says how long it
    waited, a loan returned late shows its overdue days separately, and a finished journey's last stage carries its
    outcome.

    Returns:
        The spans, oldest first.

    """
    spans: list[Span] = []
    for stage in journey.stages():
        if stage.is_current:
            spans.append(Span(stage.start, stage.end, title(status(journey, rules), journey), stage.text))
            continue
        spans.extend(_past_stage(journey, stage.state, stage.start, stage.end, stage.text))

    if not journey.is_open and spans:
        last = spans[-1]
        spans[-1] = Span(last.start, last.end, title(_outcome(journey), journey), last.description)
    return spans


def _past_stage(journey: Journey, state: JourneyState, start: date, end: date, text: str) -> list[Span]:
    if state is JourneyState.WAITING:
        return [Span(start, end, title(f"{EMOJI[state]} Waited {_days((end - start).days + 1)}", journey), text)]
    due = journey.loan.due_date if journey.loan else None
    if state in {JourneyState.CHECKED_OUT, JourneyState.OVERDUE} and due and start <= due < end:
        overdue_start = due + timedelta(days=1)
        overdue = f"{EMOJI[JourneyState.OVERDUE]} Overdue {_days((end - due).days)}"
        return [
            Span(start, due, title(f"{EMOJI[JourneyState.CHECKED_OUT]} Checked out", journey), text),
            Span(overdue_start, end, title(overdue, journey), text),
        ]
    return [Span(start, end, title(f"{EMOJI[state]} {LABEL[state]}", journey), text)]


def _outcome(journey: Journey) -> str:
    row = journey.as_row()
    if journey.state is not JourneyState.RETURNED:
        return f"{EMOJI[journey.state]} {LABEL[journey.state]}"
    returned = _parse(row["returned_on"]) or journey.end
    due = journey.loan.due_date if journey.loan else None
    text = f"{EMOJI[JourneyState.RETURNED]} Returned {short_date(returned)}"
    return f"{text}, {_days((returned - due).days)} late" if due and returned > due else text
