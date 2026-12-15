"""
The books calendars, built from the stored history on every request rather than stored as events.

"Books" has one entry per book, from request to return, titled with where the book is now. "Book stages" has one
entry per stage, each titled as that stage ended, so past stages read as the book's history. Both are offered while
the two styles are compared; one goes before 1.0.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.utils import titles
from homeassistant.components.calendar import CalendarEntity, CalendarEntityDescription, CalendarEvent
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.tracking import Journey
    from homeassistant.core import HomeAssistant


def _location(journey: Journey) -> str | None:
    row = journey.as_row()
    return row["pickup_location"] if journey.loan is None else row["loaning_branch"]


def _per_book(journey: Journey, rules: titles.TitleRules) -> list[CalendarEvent]:
    return [
        CalendarEvent(
            start=journey.start,
            end=journey.end + timedelta(days=1),
            summary=titles.headline(journey, rules),
            description=journey.description(),
            location=_location(journey),
            uid=journey.id,
        ),
    ]


def _per_stage(journey: Journey, rules: titles.TitleRules) -> list[CalendarEvent]:
    return [
        CalendarEvent(
            start=span.start,
            end=span.end + timedelta(days=1),
            summary=span.summary,
            description=span.description,
            location=_location(journey),
            uid=f"{journey.id}_{index}",
        )
        for index, span in enumerate(titles.stages(journey, rules))
    ]


@dataclass(frozen=True, kw_only=True)
class BooksCalendarDescription(CalendarEntityDescription):
    """Describes a calendar by how it turns one book's journey into entries."""

    events_fn: Callable[[Journey, titles.TitleRules], list[CalendarEvent]]


ENTITY_DESCRIPTIONS: tuple[BooksCalendarDescription, ...] = (
    BooksCalendarDescription(key="books", translation_key="books", events_fn=_per_book),
    BooksCalendarDescription(key="book_stages", translation_key="book_stages", events_fn=_per_stage),
)


class PolarisPowerpacBooksCalendar(CalendarEntity, PolarisPowerpacEntity):
    """A read-only calendar of the card's books, computed from the stored history."""

    entity_description: BooksCalendarDescription

    def _events(self) -> list[CalendarEvent]:
        data = self.coordinator.data
        rules = titles.TitleRules.for_card(data.today, self.coordinator.config_entry.options)
        events = [event for journey in data.journeys for event in self.entity_description.events_fn(journey, rules)]
        return sorted(events, key=lambda event: (event.start, event.end))

    @property
    def event(self) -> CalendarEvent | None:
        """Return the entry going on today that started first, or else the next one."""
        today = self.coordinator.data.today
        upcoming = [event for event in self._events() if _day(event.end) > today]
        return upcoming[0] if upcoming else None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """
        Return the entries that overlap the requested range.

        Returns:
            The entries, oldest first.

        """
        start, end = dt_util.as_local(start_date).date(), dt_util.as_local(end_date).date()
        return [event for event in self._events() if _day(event.start) <= end and _day(event.end) > start]


def _day(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value
