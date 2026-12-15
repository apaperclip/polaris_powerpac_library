"""
When overdue books block new checkouts.

Some libraries stop a card from checking out once a book is overdue by a set number of days. The catalog does not
show the block, so it is calculated from the due dates and the card's option; 0 days means the library has no such
rule.
"""

from datetime import date, timedelta
from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.const import CONF_BLOCK_OVERDUE_DAYS
from custom_components.polaris_powerpac.tracking import JourneyState

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from typing import Any

    from custom_components.polaris_powerpac.tracking import Journey

ON_LOAN = frozenset({JourneyState.CHECKED_OUT, JourneyState.OVERDUE})


def block_overdue_days(options: Mapping[str, Any]) -> int:
    """
    Read the card's limit.

    Returns:
        The days overdue after which checkouts are blocked; 0 when the library has no such rule.

    """
    return int(options.get(CONF_BLOCK_OVERDUE_DAYS, 0))


def block_date(journey: Journey, overdue_days: int) -> date | None:
    """
    Return the day a book on loan starts blocking checkouts.

    Returns:
        Its due date plus the limit, or None when the rule is off or the book is not on loan.

    """
    if overdue_days <= 0 or journey.state not in ON_LOAN or journey.loan is None or journey.loan.due_date is None:
        return None
    return journey.loan.due_date + timedelta(days=overdue_days)


def blocking_books(journeys: Iterable[Journey], overdue_days: int, today: date) -> list[Journey]:
    """
    Return the books blocking checkouts today, the earliest block first.

    Returns:
        The books overdue by the limit or more.

    """
    dated = [(day, journey) for journey in journeys if (day := block_date(journey, overdue_days)) and day <= today]
    return [journey for _, journey in sorted(dated, key=lambda pair: pair[0])]


def next_block(journeys: Iterable[Journey], overdue_days: int) -> tuple[date, Journey] | None:
    """
    Return the earliest day any book on loan blocks, or blocked, checkouts.

    Returns:
        That day and the book, or None when no book can block.

    """
    dated = [(day, journey) for journey in journeys if (day := block_date(journey, overdue_days))]
    return min(dated, key=lambda pair: pair[0]) if dated else None
