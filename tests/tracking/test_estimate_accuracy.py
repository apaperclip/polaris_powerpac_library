"""The estimates log on each request, and how accurate the estimates turned out."""

from datetime import date, timedelta
import json

from aiopolaris_powerpac import Account, Hold, HoldStatus, TitleInfo

from custom_components.polaris_powerpac.tracking import Estimate, Tracker, estimate_accuracy
from custom_components.polaris_powerpac.tracking.tracker import Request

D0 = date(2027, 1, 1)
TITLE = {"9": TitleInfo(bib_id="9", copies_owned=4, copies_available=0, current_requests=12)}


def day(n: int) -> date:
    return D0 + timedelta(days=n)


def _hold(pos: int | None, status: HoldStatus = HoldStatus.ACTIVE, text: str = "Requested", as_of=None) -> Hold:
    h = Hold(
        title="Book",
        status=status,
        status_text=text,
        bib_id="9",
        hold_id="77",
        status_date=as_of,
        details_url="r",
        pickup_location="Branch B",
    )
    h.queue_position, h.queue_length = pos, 12 if pos else None
    return h


def _roundtrip(t: Tracker) -> Tracker:
    return Tracker.from_dict(json.loads(json.dumps(t.to_dict())))


def _check(t: Tracker, hold: Hold, n: int) -> Tracker:
    t.update(Account([], [hold]), day(n), titles=TITLE)
    return _roundtrip(t)


def test_the_log_records_each_changed_estimate_with_what_it_rested_on():
    t = Tracker()
    t = _check(t, _hold(8), 0)
    (req,) = t.requests.values()
    assert req.estimates == []  # watched for less than three days: no estimate yet
    assert "estimates" not in t.to_dict()["requests"][req.id]

    t = _check(t, _hold(8), 3)
    (req,) = t.requests.values()
    (first,) = req.estimates
    assert first.on == day(3)
    assert first.position == 8
    assert first.queue_length == 12
    assert first.copies_available == 0
    assert first.method in {"model", "observed_rate"}

    t = _check(t, _hold(8), 3)  # a second check the same day, nothing changed
    assert len(next(iter(t.requests.values())).estimates) == 1

    t = _check(t, _hold(5), 4)  # moved up the line: a new estimate
    req = next(iter(t.requests.values()))
    assert [e.on for e in req.estimates] == [day(3), day(4)]
    assert req.estimates[-1].position == 5

    t = _check(t, _hold(5, HoldStatus.PENDING, "Pending", as_of=day(6)), 6)  # the catalog still shows #5
    req = next(iter(t.requests.values()))
    assert req.estimates[-1].method == "pending"
    assert req.estimates[-1].position is None

    t = _check(t, _hold(None, HoldStatus.READY, "Held", as_of=day(9)), 9)
    req = next(iter(t.requests.values()))
    assert req.ready_on == day(9)
    assert req.estimates[-1].on == day(6)  # a ready book is not estimated any more


def test_on_one_day_only_the_last_changed_estimate_is_kept():
    t = Tracker()
    t = _check(t, _hold(8), 0)
    t = _check(t, _hold(8), 3)
    t = _check(t, _hold(6), 3)
    req = next(iter(t.requests.values()))
    assert len(req.estimates) == 1
    assert req.estimates[0].position == 6


def _request(ready_on: date | None, *estimates: Estimate) -> Request:
    return Request(id=f"r{len(estimates)}-{ready_on}", title="T", ready_on=ready_on, estimates=list(estimates))


def _estimate(on: int, estimated: int, earliest: int, latest: int, method: str = "model") -> Estimate:
    return Estimate(on=day(on), estimated=day(estimated), earliest=day(earliest), latest=day(latest), method=method)


def test_accuracy_measures_each_requests_first_estimate():
    t = Tracker()
    t.requests = {
        # first said day 20, ready day 23: 3 late, inside its range; a week before ready it said day 22
        "a": _request(day(23), _estimate(3, 20, 15, 25), _estimate(16, 22, 20, 24)),
        # first said day 30, ready day 29: 1 early, outside its range
        "b": _request(day(29), _estimate(10, 30, 30, 34, "pending")),
        # never ready: not measured
        "c": _request(None, _estimate(5, 40, 35, 45)),
        # estimated only after it was ready (cannot happen, but must not count)
        "d": _request(day(5), _estimate(6, 6, 6, 6)),
    }

    accuracy = estimate_accuracy(t, day(30))

    assert accuracy.measured == 2
    assert accuracy.error_days == 2.0  # (3 + 1) / 2
    assert accuracy.bias_days == 1.0  # (3 - 1) / 2: later than estimated on average
    assert accuracy.within_range_percent == 50.0
    assert accuracy.week_out_error_days == 1.0  # only "a" had an estimate a week before: day 22 vs 23
    assert accuracy.by_method["model"].error_days == 3.0
    assert accuracy.by_method["pending"].bias_days == -1.0
    assert accuracy.by_method["pending"].within_range_percent == 0.0


def test_accuracy_covers_the_last_180_days_and_is_empty_without_data():
    t = Tracker()
    assert estimate_accuracy(t, day(0)).error_days is None
    t.requests = {"old": _request(day(1), _estimate(0, 3, 2, 4))}
    assert estimate_accuracy(t, day(1 + 180)).measured == 1
    assert estimate_accuracy(t, day(1 + 181)).measured == 0
