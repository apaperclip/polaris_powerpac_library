"""checked_out() / requested() / recently_finished() views and Journey.as_row()."""

from datetime import date, timedelta
import json

from aiopolaris_powerpac import Account, Checkout, CopyCounts, Hold, HoldStatus, ItemDetails, RequestDetails, TitleInfo

from custom_components.polaris_powerpac.tracking import Tracker

D0 = date(2026, 12, 1)


def day(n):
    return D0 + timedelta(days=n)


def co(title, cn, due, renew=0, can=False):
    return Checkout(
        title=title, due_date=due, bib_id=cn, details_url=f"iteminfo?RecID={cn}", renewals_left=renew, can_renew=can
    )


def hold(title, cn, rid, status, text, pos=None, of=None, as_of=None, pickup_by=None):
    h = Hold(
        title=title,
        status=status,
        status_text=text,
        bib_id=cn,
        hold_id=rid,
        details_url=f"reqdetails?ReqID={rid}",
        status_date=as_of,
        pickup_location="Branch B",
    )
    h.queue_position, h.queue_length, h.pickup_by = pos, of, pickup_by
    return h


def build():
    t = Tracker()
    loans = [co("Late book", "1", day(-5)), co("Soon book", "2", day(20), 10, True), co("Later book", "3", day(25))]
    holds = [
        hold("Long wait", "10", "r10", HoldStatus.ACTIVE, "Requested (since 12/1/2026)", 56, 56, day(0)),
        hold("Found copy", "11", "r11", HoldStatus.PENDING, "Active (as of 12/1/2026)", 1, 1, day(0)),
        hold(
            "On shelf for me", "12", "r12", HoldStatus.READY, "Held (as of 12/1/2026)", as_of=day(0), pickup_by=day(7)
        ),
    ]
    details = {
        c.details_url: ItemDetails(checkout_date=day(-26), loaning_branch="Branch B", owning_library="Branch C")
        for c in loans
    }
    rdetails = {f"req:{h.hold_id}": RequestDetails(placed_date=day(-1)) for h in holds}
    titles = {
        "10": TitleInfo(
            bib_id="10",
            author="Writer, A",
            copies_owned=87,
            current_requests=56,
            copies=CopyCounts(total=87, checked_out=63, held=11, in_transit=7, on_order=6),
        )
    }
    t.update(Account(loans, holds), day(0), item_details=details, request_details=rdetails, titles=titles)
    t.update(Account(loans, holds), day(8), titles=titles)  # a week later: estimates exist
    return t


def test_checked_out_view_sorted_by_due():
    t = build()
    rows = [(j.title, j.state.value, j.key_date) for j in t.checked_out(day(8))]
    assert rows == [
        ("Late book", "overdue", day(-5)),
        ("Soon book", "checked_out", day(20)),
        ("Later book", "checked_out", day(25)),
    ]


def test_requested_view_ready_first_then_by_stage():
    t = build()
    rows = [(j.title, j.state.value, j.key_date) for j in t.requested(day(8))]
    assert [r[:2] for r in rows] == [
        ("On shelf for me", "ready"),
        ("Found copy", "copy_found"),
        ("Long wait", "waiting"),
    ]
    assert rows[0][2] == day(7)  # pick-up-by
    assert rows[2][2] is not None  # estimate after a week


def test_as_row_checked_out():
    t = build()
    late = t.checked_out(day(8))[0].as_row()
    assert late["state"] == "overdue" and late["due_date"] == "2026-11-26"
    assert late["days_overdue"] == 13 and late["days_until_due"] == -13
    assert late["checkout_date"] == "2026-11-05" and late["loaning_branch"] == "Branch B"
    assert late["owning_library"] == "Branch C"
    soon = t.checked_out(day(8))[1].as_row()
    assert soon["can_renew"] is True and soon["renewals_left"] == 10 and soon["days_overdue"] == 0
    assert soon["position"] is None and soon["estimated_ready"] is None
    json.dumps(late)  # JSON-safe


def test_as_row_requested():
    t = build()
    wait = next(j for j in t.requested(day(8)) if j.title == "Long wait").as_row()
    assert wait["state"] == "waiting" and wait["status_text"] == "Requested"
    assert (wait["position"], wait["queue_length"]) == (56, 56)
    assert wait["placed_date"] == "2026-11-30" and wait["author"] == "Writer, A"
    assert (wait["copies_on_shelf"], wait["copies_checked_out"], wait["current_requests"]) == (0, 63, 56)
    assert wait["estimate_method"] == "model" and wait["estimated_ready"] == wait["key_date"]
    assert wait["estimated_earliest"] <= wait["estimated_ready"] <= wait["estimated_latest"]
    ready = t.requested(day(8))[0].as_row()
    assert ready["pickup_by"] == "2026-12-08" and ready["key_date"] == "2026-12-08"
    assert ready["due_date"] is None
    json.dumps(wait)


def test_recently_finished_and_views_move():
    t = build()
    loans = [
        co("Soon book", "2", day(20), 10, True),
        co("Later book", "3", day(25)),
        co("On shelf for me", "12", day(31)),
    ]  # picked up the held book
    holds = [
        hold("Long wait", "10", "r10", HoldStatus.ACTIVE, "Requested (since 12/1/2026)", 40, 56, day(0)),
        hold("Found copy", "11", "r11", HoldStatus.CANCELLED, "Cancelled", as_of=day(9)),
    ]
    t.update(Account(loans, holds), day(10), item_details={"iteminfo?RecID=12": ItemDetails(checkout_date=day(10))})
    assert [j.title for j in t.checked_out(day(10))] == ["Soon book", "Later book", "On shelf for me"]
    req = [(j.title, j.state.value) for j in t.requested(day(10))]
    assert req == [("Long wait", "waiting"), ("Found copy", "cancelled")]  # still listed: last
    t.update(Account(loans, holds[:1]), day(24))
    finished = [(j.title, j.state.value) for j in t.recently_finished(day(24))]
    assert ("Late book", "returned") in finished and ("Found copy", "cancelled") in finished
    assert t.recently_finished(day(24), days=5) == [j for j in t.recently_finished(day(24)) if j.end >= day(19)]


def test_place_in_line_only_while_in_line():
    """The catalog keeps a request's old place in line once a copy is found; the row drops it."""
    t = Tracker()
    holds = [
        hold("Waiting", "20", "r20", HoldStatus.ACTIVE, "Requested", 10, 24),
        hold("Paused", "21", "r21", HoldStatus.INACTIVE, "Suspended", 4, 9),
        hold("Found", "22", "r22", HoldStatus.PENDING, "Active", 1, 1),
        hold("Shipped", "23", "r23", HoldStatus.IN_TRANSIT, "Transferred", 1, 1),
        hold("Ready", "24", "r24", HoldStatus.READY, "Held", 12, 30, pickup_by=day(7)),
    ]
    t.update(Account([], holds), day(0))
    rows = {j.title: j.as_row() for j in t.requested(day(0))}
    assert {k: (r["position"], r["queue_length"]) for k, r in rows.items()} == {
        "Waiting": (10, 24),
        "Paused": (4, 9),
        "Found": (None, None),
        "Shipped": (None, None),
        "Ready": (None, None),
    }


def test_counts_come_from_the_per_copy_list_while_waiting_and_the_title_search_after():
    """Waiting: the request's queue and the per-copy list. Afterwards: the title's counts; checked out is unknown."""
    t = Tracker()
    titles = {
        "30": TitleInfo(bib_id="30", copies_owned=5, copies_available=2, current_requests=0),
        "31": TitleInfo(
            bib_id="31",
            copies_owned=9,
            copies_available=1,
            current_requests=7,
            copies=CopyCounts(total=9, available=0, checked_out=8, held=1),
        ),
    }
    waiting = hold("Waiting", "31", "r31", HoldStatus.ACTIVE, "Requested", 3, 6)
    t.update(Account([co("Borrowed", "30", day(14))], [waiting]), day(0), titles=titles)
    keys = ("position", "queue_length", "copies_owned", "copies_on_shelf", "copies_checked_out")
    loan = t.checked_out(day(0))[0].as_row()
    assert tuple(loan[k] for k in keys) == (None, 0, 5, 2, None)
    request = t.requested(day(0))[0].as_row()
    assert tuple(request[k] for k in keys) == (3, 6, 9, 0, 8)

    found = hold("Waiting", "31", "r31", HoldStatus.PENDING, "Active", 1, 1)
    titles["31"] = TitleInfo(bib_id="31", copies_owned=9, copies_available=0, current_requests=6)
    t.update(Account([co("Borrowed", "30", day(14))], [found]), day(1), titles=titles)
    request = t.requested(day(1))[0].as_row()
    assert tuple(request[k] for k in keys) == (None, 6, 9, 0, None)

    paused = hold("Waiting", "31", "r31", HoldStatus.INACTIVE, "Suspended")
    t.update(Account([co("Borrowed", "30", day(14))], [paused]), day(2), titles=titles)
    assert tuple(t.requested(day(2))[0].as_row()[k] for k in keys) == (None, 6, 9, 0, None)
