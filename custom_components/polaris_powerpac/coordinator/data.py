"""The data the coordinator hands to every entity."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import date, datetime

    from custom_components.polaris_powerpac.tracking import CheckScope, EstimateAccuracy, Journey, Metrics


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryData:
    """One library card's books and check status, built from the stored tracker for one day."""

    today: date
    journeys: tuple[Journey, ...]
    checked_out: tuple[Journey, ...]
    requested: tuple[Journey, ...]
    recently_finished: tuple[Journey, ...]
    metrics: Metrics
    accuracy: EstimateAccuracy
    last_success: datetime | None
    last_full_check: datetime | None
    last_scope: CheckScope | None
    last_error: str | None
    failing_since: datetime | None

    def journey(self, journey_id: str) -> Journey | None:
        """
        Find one book's journey.

        Returns:
            The journey, or None once it is no longer in the data.

        """
        return next((journey for journey in self.journeys if journey.id == journey_id), None)

    def journey_for_record(self, record_id: str) -> Journey | None:
        """
        Find the book a library event is about.

        Events name the loan or request record; a loan that came from a request belongs to the request's journey.

        Returns:
            The journey, or None once it is no longer in the data.

        """
        return next(
            (
                journey
                for journey in self.journeys
                if record_id
                in {
                    journey.id,
                    journey.loan.id if journey.loan else None,
                    journey.request.id if journey.request else None,
                }
            ),
            None,
        )
