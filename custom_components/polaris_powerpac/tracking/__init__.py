"""
A library card's history, built from what the catalog shows at each check; never imports Home Assistant.

`aiopolaris_powerpac` reads and parses the catalog's pages. This package turns those readings into each book's
journey — request, copy found, ready, loan, renewals, return — with estimated ready dates, metrics and the events a
check produces. `Tracker.to_dict()` is the format of the card's `Store`.
"""

from .check import CheckResult, CheckScope, run_check
from .metrics import EstimateAccuracy, MethodAccuracy, Metrics, estimate_accuracy, summary
from .projection import Projection, ProjectionMethod, project_availability
from .tracker import (
    STATE_VERSION,
    WAITING_STATES,
    Estimate,
    Event,
    EventType,
    Journey,
    JourneyState,
    Loan,
    Request,
    RequestOutcome,
    Stage,
    Step,
    StepKind,
    Tracker,
    item_key,
    request_key,
)

__all__ = [
    "STATE_VERSION",
    "WAITING_STATES",
    "CheckResult",
    "CheckScope",
    "Estimate",
    "EstimateAccuracy",
    "Event",
    "EventType",
    "Journey",
    "JourneyState",
    "Loan",
    "MethodAccuracy",
    "Metrics",
    "Projection",
    "ProjectionMethod",
    "Request",
    "RequestOutcome",
    "Stage",
    "Step",
    "StepKind",
    "Tracker",
    "estimate_accuracy",
    "item_key",
    "project_availability",
    "request_key",
    "run_check",
    "summary",
]
