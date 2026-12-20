"""Summary metrics over the tracker's journeys.

Every value is a Home Assistant friendly type: ``int`` counts, ``float``
day averages (unit: d), ``float`` percentage, or ``None`` when there's no
data yet (shown as "Unknown").
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean, median

from .tracker import WAITING_STATES, Estimate, JourneyState, Request, Tracker


@dataclass(frozen=True)
class Metrics:
    """Counts, averages and the next dates across a card's books, for the summary sensors."""

    # current counts
    checked_out: int
    overdue: int
    requests_waiting: int  # waiting, copy found, in transit or suspended
    requests_ready: int
    # history (finished journeys in the window)
    books_returned: int
    requests_fulfilled: int
    requests_ended_unfilled: int  # cancelled / expired / unclaimed / not supplied / removed
    avg_wait_days: float | None  # requested -> ready
    median_wait_days: float | None
    avg_shelf_days: float | None  # ready -> checked out
    avg_kept_days: float | None  # checked out -> returned
    median_kept_days: float | None
    on_time_percent: float | None  # returned without ever being overdue
    renewals_per_book: float | None
    # next things coming up
    next_due_date: date | None
    next_ready_estimate: date | None


def _avg(xs: list[int]) -> float | None:
    return round(mean(xs), 1) if xs else None


def _med(xs: list[int]) -> float | None:
    return float(median(xs)) if xs else None


def summary(tracker: Tracker, today: date, *, since: date | None = None) -> Metrics:
    """Metrics for current state plus journeys that ended on/after ``since``."""
    js = tracker.journeys(today)
    in_window = [j for j in js if not j.is_open and (since is None or j.end >= since)]

    waits = [j.wait_days for j in in_window if j.wait_days is not None]
    shelf = [j.shelf_days for j in in_window if j.shelf_days is not None]
    returned = [j for j in in_window if j.state is JourneyState.RETURNED]
    kept = [j.kept_days for j in returned if j.kept_days is not None]
    loans_done = [j.loan for j in returned if j.loan]
    unfilled = {
        JourneyState.CANCELLED,
        JourneyState.EXPIRED,
        JourneyState.UNCLAIMED,
        JourneyState.NOT_SUPPLIED,
        JourneyState.REMOVED,
    }

    open_loans = [j for j in js if j.is_open and j.loan]
    estimates = [j.projection.estimated_date for j in js if j.is_open and j.state in WAITING_STATES and j.projection]

    return Metrics(
        checked_out=len(open_loans),
        overdue=sum(j.state is JourneyState.OVERDUE for j in open_loans),
        requests_waiting=sum(j.state in WAITING_STATES for j in js),
        requests_ready=sum(j.state is JourneyState.READY for j in js),
        books_returned=len(returned),
        requests_fulfilled=sum(1 for j in in_window if j.request and j.loan),
        requests_ended_unfilled=sum(j.state in unfilled for j in in_window),
        avg_wait_days=_avg(waits),
        median_wait_days=_med(waits),
        avg_shelf_days=_avg(shelf),
        avg_kept_days=_avg(kept),
        median_kept_days=_med(kept),
        on_time_percent=(
            round(100 * sum(x.max_days_overdue == 0 for x in loans_done) / len(loans_done), 1) if loans_done else None
        ),
        renewals_per_book=(round(mean(x.renewals_used for x in loans_done), 2) if loans_done else None),
        next_due_date=min(
            (j.loan.due_date for j in open_loans if j.loan and j.loan.due_date and j.state is not JourneyState.OVERDUE),
            default=None,
        ),
        next_ready_estimate=min(estimates, default=None),
    )


ACCURACY_WINDOW_DAYS = 180
WEEK_OUT_DAYS = 7


@dataclass(frozen=True)
class MethodAccuracy:
    """How one estimating method's first estimates turned out."""

    measured: int
    error_days: float  # mean absolute error
    bias_days: float  # mean signed error: positive = ready later than estimated
    within_range_percent: float


@dataclass(frozen=True)
class EstimateAccuracy:
    """
    How the estimated ready dates turned out, over requests that became ready in the window.

    The headline is each request's first estimate; the estimate made about a week before ready is kept beside it.
    """

    measured: int = 0
    error_days: float | None = None
    bias_days: float | None = None
    within_range_percent: float | None = None
    week_out_error_days: float | None = None
    by_method: dict[str, MethodAccuracy] = field(default_factory=dict)


def _error(estimate: Estimate, ready_on: date) -> int:
    return (ready_on - estimate.estimated).days


def _measured(req: Request) -> Estimate | None:
    """Return the request's first estimate made before it was ready, if it became ready."""
    if req.ready_on is None:
        return None
    return next((e for e in req.estimates if e.on <= req.ready_on), None)


def estimate_accuracy(tracker: Tracker, today: date, *, window_days: int = ACCURACY_WINDOW_DAYS) -> EstimateAccuracy:
    """Measure the estimates of requests that became ready within the last ``window_days``."""
    since = today - timedelta(days=window_days)
    firsts: list[tuple[Estimate, date]] = []
    week_out: list[int] = []
    for req in tracker.requests.values():
        first = _measured(req)
        if first is None or req.ready_on is None or req.ready_on < since:
            continue
        firsts.append((first, req.ready_on))
        cutoff = req.ready_on - timedelta(days=WEEK_OUT_DAYS)
        made_by_then = [e for e in req.estimates if e.on <= cutoff]
        if made_by_then:
            week_out.append(abs(_error(made_by_then[-1], req.ready_on)))
    if not firsts:
        return EstimateAccuracy()

    def figures(pairs: list[tuple[Estimate, date]]) -> tuple[float, float, float]:
        errors = [_error(e, ready) for e, ready in pairs]
        inside = sum(e.earliest <= ready <= e.latest for e, ready in pairs)
        return (
            round(mean(abs(x) for x in errors), 1),
            round(mean(errors), 1),
            round(100 * inside / len(pairs), 1),
        )

    error, bias, within = figures(firsts)
    by_method: dict[str, MethodAccuracy] = {}
    for method in sorted({e.method for e, _ in firsts}):
        pairs = [(e, ready) for e, ready in firsts if e.method == method]
        m_error, m_bias, m_within = figures(pairs)
        by_method[method] = MethodAccuracy(len(pairs), m_error, m_bias, m_within)
    return EstimateAccuracy(
        measured=len(firsts),
        error_days=error,
        bias_days=bias,
        within_range_percent=within,
        week_out_error_days=round(mean(week_out), 1) if week_out else None,
        by_method=by_method,
    )
