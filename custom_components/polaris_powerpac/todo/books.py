"""The Checked out and Requested lists: one read-only item per book, due on the book's key date."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from custom_components.polaris_powerpac.entity import PolarisPowerpacEntity
from custom_components.polaris_powerpac.utils import titles
from custom_components.polaris_powerpac.utils.blocking import block_date, block_overdue_days
from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import callback
from homeassistant.helpers.entity import EntityDescription

if TYPE_CHECKING:
    from custom_components.polaris_powerpac.coordinator import LibraryData, PolarisPowerpacDataUpdateCoordinator
    from custom_components.polaris_powerpac.tracking import Journey

# How long finished books stay in the lists as completed items.
FINISHED_DAYS = 30


@dataclass(frozen=True, kw_only=True)
class BooksTodoListDescription(EntityDescription):
    """Describes one list: which open books it shows, and which finished ones."""

    open_fn: Callable[[LibraryData], tuple[Journey, ...]]
    finished_fn: Callable[[Journey], bool]


ENTITY_DESCRIPTIONS: tuple[BooksTodoListDescription, ...] = (
    BooksTodoListDescription(
        key="checked_out",
        translation_key="checked_out",
        open_fn=lambda data: data.checked_out,
        finished_fn=lambda journey: journey.loan is not None,
    ),
    BooksTodoListDescription(
        key="requested",
        translation_key="requested",
        open_fn=lambda data: data.requested,
        finished_fn=lambda journey: journey.loan is None,
    ),
)


class PolarisPowerpacBooksTodoList(TodoListEntity, PolarisPowerpacEntity):
    """A read-only list of the card's books; the catalog is the only place they change."""

    entity_description: BooksTodoListDescription
    _attr_supported_features = TodoListEntityFeature(0)

    def __init__(
        self,
        coordinator: PolarisPowerpacDataUpdateCoordinator,
        entity_description: BooksTodoListDescription,
    ) -> None:
        """Set up the list and fill it from the coordinator's current data."""
        super().__init__(coordinator, entity_description)
        self._attr_todo_items = self._items()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._attr_todo_items = self._items()
        super()._handle_coordinator_update()

    def _items(self) -> list[TodoItem]:
        data = self.coordinator.data
        options = self.coordinator.config_entry.options
        rules = titles.TitleRules.for_card(data.today, options)
        items = [
            TodoItem(
                uid=journey.id,
                summary=titles.title(titles.status(journey, rules, with_dates=False), journey),
                due=journey.key_date,
                description=_description(journey, block_overdue_days(options)),
                status=TodoItemStatus.NEEDS_ACTION,
            )
            for journey in self.entity_description.open_fn(data)
        ]
        finished = [
            journey
            for journey in data.recently_finished
            if (data.today - journey.end).days < FINISHED_DAYS and self.entity_description.finished_fn(journey)
        ]
        items += [
            TodoItem(
                uid=journey.id,
                summary=titles.title(titles.status(journey, rules, with_dates=False), journey),
                due=journey.end,
                description=journey.description(),
                status=TodoItemStatus.COMPLETED,
            )
            for journey in finished
        ]
        return items


def _description(journey: Journey, overdue_days: int) -> str:
    """Describe a book in a list: the loan's details for a book on loan, the request's story for a request."""
    if journey.loan is None:
        return journey.description()
    row = journey.as_row()
    parts = [f"by {row['author']}"] if row["author"] else []
    if row["checkout_date"]:
        checked_out = (
            f"Checked out {titles.short_date(journey.loan.checkout_date)}" if journey.loan.checkout_date else ""
        )
        parts.append(f"{checked_out} at {row['loaning_branch']}" if row["loaning_branch"] else checked_out)
    if row["renewals_left"] is not None:
        renewals = f"{row['renewals_left']} renewals left"
        parts.append(renewals if row["can_renew"] is not False else f"{renewals}, cannot be renewed now")
    if row["current_requests"]:
        parts.append(f"{row['current_requests']} people waiting for it")
    if blocks := block_date(journey, overdue_days):
        parts.append(f"blocks checkouts from {titles.short_date(blocks)}")
    return " · ".join(part for part in parts if part)
