"""
A demo Polaris PowerPAC catalog on localhost, for the development instance.

It serves the pages aiopolaris-powerpac reads — the login form, Items Out, Requests, the details fragments, the title
search and per-copy availability — built from a YAML scenario of made-up books. The scenario is read again on every
request, so an edit shows at the integration's next check. Dates are days relative to today.

A book's `progress:` list moves it on one step per check (at each logout, which ends a check): its place in line, a copy found, shipped,
ready, picked up, renewed, returned. What has happened is kept in a state file beside the scenario, so a restart does
not undo it. Run it through `script/demo-catalog`; it is a development tool and never ships with the integration.
"""

import argparse
from dataclasses import dataclass, field
from datetime import date, timedelta
import hashlib
from html import escape
import json
import logging
from pathlib import Path
import secrets
from typing import Any

from aiohttp import web
import yaml

LOGGER = logging.getLogger("demo-catalog")
CTX = "7.1033.0.0.1"

# The scenario's status names are the integration's own; the page shows Polaris's standard label for each.
STATUS_LABELS = {
    "waiting": "Active",
    "copy_found": "Pending",
    "in_transit": "Shipped",
    "ready": "Held",
    "suspended": "Suspended",
    "cancelled": "Cancelled",
    "expired": "Expired",
    "unclaimed": "Unclaimed",
    "not_supplied": "Not supplied",
}
# Copy states in the scenario's `copies:` and the label the availability page shows for each copy.
COPY_LABELS = {
    "in": "In",
    "out": "Out",
    "held": "Held",
    "in_transit": "Transferred",
    "on_order": "On-Order",
    "processing": "In Processing",
    "missing": "Missing",
}


# Keys whose numbers are days relative to today; a progress step fixes them to the day it happens.
DATE_KEYS = ("checked_out", "due", "placed", "since", "pickup_by")


def _when(value: Any, today: date) -> date | None:
    """Return a scenario date: a number of days from today, or a date written as YYYY-MM-DD."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str) and "-" in value[1:]:
        return date.fromisoformat(value)
    return today + timedelta(days=int(value))


def _fixed(step: dict[str, Any], today: date) -> dict[str, Any]:
    """Return a step's fields with its relative dates fixed to today, as ISO dates."""
    out = dict(step)
    for key in DATE_KEYS:
        if key in out and (day := _when(out[key], today)) is not None:
            out[key] = day.isoformat()
    return out


def _apply(book: dict[str, Any], step: dict[str, Any], today: date) -> dict[str, Any]:
    """Apply one progress step to a book, its dates fixed to today; a status change also dates the change."""
    step = dict(step)
    if "status" in step and "since" not in step:
        step["since"] = 0
    if isinstance(step.get("picked_up"), dict):
        step["picked_up"] = _fixed({"checked_out": 0, **step["picked_up"]}, today)
    book["fields"].update(_fixed(step, today))
    book["done"] += 1
    return step


def _arrival(entry: dict[str, Any], arrival_key: str, today: date, loop_round: int = 0) -> dict[str, Any]:
    """
    Return a book's progress as it arrives today: a request placed, a book checked out, its dates from today.

    A book arriving mid-story keeps the dates the scenario gives it; one starting its story again arrives today.
    """
    dates = {arrival_key: 0, **{k: entry[k] for k in DATE_KEYS if k in entry}}
    if loop_round:
        dates[arrival_key] = 0
    return {"done": 0, "fields": {**_fixed(dates, today), "round": loop_round}}


def _entries(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Return every book of the scenario with the date that marks its arrival: checked out, or placed."""
    return [("checked_out", e) for e in data.get("checked_out") or []] + [
        ("placed", e) for e in data.get("requests") or []
    ]


def _us(day: date | None) -> str:
    return f"{day.month}/{day.day}/{day.year}" if day else ""


def _number(title: str, base: int) -> int:
    return base + int(hashlib.sha256(title.encode()).hexdigest(), 16) % 900_000


@dataclass
class Book:
    """One made-up book from the scenario, with the identifiers the catalog would give it."""

    entry: dict[str, Any]
    today: date
    bib_id: str = field(init=False)
    item_id: str = field(init=False)
    hold_id: str = field(init=False)

    def __post_init__(self) -> None:
        """
        Derive stable identifiers from the title, so a book keeps them across edits.

        Each round of a looping story is a new copy and a new request of the same title.
        """
        bib = _number(self.title, 100_000)
        loop_round = int(self.entry.get("round", 0))
        self.bib_id = str(bib)
        self.item_id = str(bib * 10 + 1 + loop_round * 10_000_000)
        self.hold_id = str(bib * 10 + 2 + loop_round * 10_000_000)

    @property
    def title(self) -> str:
        """Return the book's title."""
        return str(self.entry["title"])

    @property
    def author(self) -> str:
        """Return the author, as the catalog writes it."""
        return str(self.entry.get("author") or "Author, Sample")

    @property
    def isbn(self) -> str:
        """Return a made-up ISBN-13 for the cover link."""
        return f"9780000{int(self.bib_id) % 1_000_000:06d}"

    def day(self, key: str) -> date | None:
        """Return one of the entry's dates."""
        return _when(self.entry.get(key), self.today)

    def copies(self, default: dict[str, int]) -> dict[str, int]:
        """Return how many copies are in each state, from the scenario or the default."""
        return {k: int(v) for k, v in (self.entry.get("copies") or default).items() if int(v) > 0}


@dataclass
class Scenario:
    """The scenario file, read again for every page, and the progress its books have made so far."""

    path: Path
    state_path: Path | None = None

    def __post_init__(self) -> None:
        """Keep the progress beside the scenario unless told otherwise."""
        if self.state_path is None:
            self.state_path = self.path.with_suffix(".state.json")

    def load(self) -> dict[str, Any]:
        """Return the scenario as a dictionary."""
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        return data if isinstance(data, dict) else {}

    def _state(self) -> dict[str, Any]:
        assert self.state_path is not None
        if self.state_path.is_file():
            state: dict[str, Any] = json.loads(self.state_path.read_text(encoding="utf-8"))
            return state
        return {"checks": 0, "books": {}}

    def _book(self, state: dict[str, Any], entry: dict[str, Any], today: date) -> tuple[dict[str, Any], bool]:
        """Return a book's progress, creating it on first sight; `offset: N` starts it N steps into its story."""
        title = str(entry["title"])
        if title in state["books"]:
            return state["books"][title], False
        book: dict[str, Any] = {"done": 0, "fields": {}}
        for step in (entry.get("progress") or [])[: int(entry.get("offset", 0))]:
            _apply(book, step, today)
        state["books"][title] = book
        return book, True

    def advance(self, today: date) -> list[str]:
        """
        Move every book with steps left on by one step, as one check of the catalog.

        A book with `starts: N` stays hidden until N checks have passed, and appears with its dates fixed to that
        day: a request placed then, a book checked out then. With `loop: true`, a book whose steps have run out
        starts its story again the same way.

        Returns:
            What changed, one line per book, for the log.

        """
        data, state = self.load(), self._state()
        before = int(state.get("checks", 0))
        state["checks"] = before + 1
        loop = bool(data.get("loop"))
        changes = []
        for arrival_key, entry in _entries(data):
            title = str(entry["title"])
            book, _ = self._book(state, entry, today)
            starts = int(entry.get("starts", 0))
            if before < starts:
                if before + 1 == starts:
                    state["books"][title] = _arrival(entry, arrival_key, today)
                    changes.append(f"{title}: appears")
                continue
            steps = entry.get("progress") or []
            if book["done"] >= len(steps):
                if loop and steps:
                    state["books"][title] = _arrival(entry, arrival_key, today, book["fields"].get("round", 0) + 1)
                    changes.append(f"{title}: starts again")
                continue
            step = _apply(book, steps[book["done"]], today)
            if what := ", ".join(f"{k} {v}" for k, v in step.items() if k != "since"):
                changes.append(f"{title}: {what}")
        self._save(state)
        return changes

    def _save(self, state: dict[str, Any]) -> None:
        assert self.state_path is not None
        self.state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def books(self, today: date) -> tuple[list[Book], list[Book], list[str]]:
        """Return the checked-out books, the requests and the branch names, as far as they have progressed."""
        data, full_state = self.load(), self._state()
        created = [self._book(full_state, entry, today)[1] for _, entry in _entries(data)]
        if any(created):
            self._save(full_state)
        state, checks = full_state["books"], int(full_state.get("checks", 0))
        branches = [str(b) for b in data.get("branches") or ["Example Branch", "Sample Branch"]]
        loans: list[Book] = []
        requests: list[Book] = []
        for entry in data.get("checked_out") or []:
            fields = {**entry, **state.get(str(entry["title"]), {}).get("fields", {})}
            if checks >= int(entry.get("starts", 0)) and not fields.get("returned"):
                loans.append(Book(fields, today))
        for entry in data.get("requests") or []:
            fields = {**entry, **state.get(str(entry["title"]), {}).get("fields", {})}
            if checks < int(entry.get("starts", 0)):
                continue
            if isinstance(picked_up := fields.get("picked_up"), dict):
                if fields.get("returned"):
                    continue
                loans.append(
                    Book(
                        {"title": entry["title"], "author": entry.get("author"), "round": fields.get("round", 0)}
                        | picked_up,
                        today,
                    )
                )
            elif not fields.get("removed"):
                requests.append(Book(fields, today))
        return loans, requests, branches

    def credentials(self) -> tuple[str, str]:
        """Return the card number and PIN the login accepts."""
        data = self.load()
        return str(data.get("card", "1234")), str(data.get("pin", "0000"))


def _page(body: str) -> web.Response:
    return web.Response(text=f"<!DOCTYPE html><html><body>{body}</body></html>", content_type="text/html")


def _logon(message: str = "") -> str:
    panel = f'<div class="message-panel">{escape(message)}</div>' if message else ""
    return f"""{panel}<form method="post" action="./logon.aspx?ctx={CTX}" id="formMain">
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="ZGVtby12aWV3c3RhdGU=" />
<input type="hidden" name="__VIEWSTATEGENERATOR" id="__VIEWSTATEGENERATOR" value="ADF38500" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="ZGVtby1ldmVudHZhbGlkYXRpb24=" />
<label for="textboxBarcodeUsername">Library card number:</label>
<input name="ctl00$BodyMainContent$textboxBarcodeUsername" type="text" id="textboxBarcodeUsername" />
<label for="textboxPassword">PIN:</label>
<input name="ctl00$BodyMainContent$textboxPassword" type="password" id="textboxPassword" />
<input type="submit" name="ctl00$BodyMainContent$buttonSubmit" value="Login" id="buttonSubmit" />
</form>"""


def _items_out(loans: list[Book], branches: list[str], origin: str) -> str:
    if not loans:
        return "<p>You have no items out.</p>"
    rows = []
    for book in loans:
        left = int(book.entry.get("renewals_left", 2))
        checkbox = '<span><input type="checkbox"/></span>' if left > 0 else ""
        rows.append(f"""<tr><td>{checkbox}</td>
<td><img alt="{escape(book.title)}" src="{origin}/covers/jacket.svg?isbn={book.isbn}"/></td>
<td><span><a href="title.aspx?cn={book.bib_id}">{escape(book.title)}</a></span></td>
<td>Due date <span>{_us(book.day("due"))}</span></td>
<td>Renewals available <span>{left}</span></td>
<td>Call number <span>FIC {escape(book.author.split(",")[0].upper())}</span></td>
<td>Owning library <span>{escape(str(book.entry.get("branch", branches[0])))}</span></td>
<td></td>
<td><a href="{origin}/polaris/patronaccount/components/ajaxiteminfo.aspx?RecID={book.item_id}&amp;VendorObjID=&amp;VendorID=1"><i></i> Item Details</a></td></tr>""")
    return f"""<table><tr><th>Select All Items Out</th><th>Cover Images</th><th>Title</th><th>Due date</th>
<th>Renewals available</th><th>Call number</th><th>Owning library</th><th>Format</th>
<th>Information links for Items Out</th></tr>{"".join(rows)}</table>"""


def _status_cell(book: Book) -> str:
    status = str(book.entry.get("status", "waiting"))
    label = str(book.entry.get("label") or STATUS_LABELS.get(status, status))
    parts = [f"Status <span>{escape(label)}</span>"]
    if status == "waiting":
        parts.append(f"<br/><span>(since {_us(book.day('placed'))})</span>")
    elif since := book.day("since"):
        parts.append(f"<br/><span>(as of {_us(since)})</span>")
    if status == "ready" and (pickup_by := book.day("pickup_by")):
        parts.append(f"<br/><span>Pick up by {_us(pickup_by)}</span>")
    return "".join(parts)


def _requests(requests: list[Book], branches: list[str], origin: str) -> str:
    if not requests:
        return "<p>You have no requests.</p>"
    rows = []
    for book in requests:
        waiting = str(book.entry.get("status", "waiting")) == "waiting"
        position = book.entry.get("position") if waiting else None
        line = book.entry.get("of") or position
        where = f"{position} of {line}" if position else ""
        rows.append(f"""<tr><td><span><input type="checkbox"/></span> Requests checkbox</td>
<td><img alt="{escape(book.title)}" src="{origin}/covers/jacket.svg?isbn={book.isbn}"/></td>
<td><span><a href="title.aspx?cn={book.bib_id}">{escape(book.title)}</a><br/><span>by {escape(book.author)}</span></span></td>
<td>{_status_cell(book)}</td>
<td>Position <span>{where}</span></td>
<td>Pickup library <span>{escape(str(book.entry.get("pickup", branches[0])))}</span></td>
<td></td>
<td><a href="{origin}/polaris/patronaccount/components/ajaxrequestdetails.aspx?ReqID={book.hold_id}&amp;ReqTypID=2"><i></i> Information link for this title {book.hold_id}</a></td></tr>""")
    return f"""<table><tr><th>Select All Requests</th><th>Cover Images</th><th>Title</th><th>Status</th>
<th>Position</th><th>Pickup library</th><th>Format</th><th>Information links for Requests</th></tr>
{"".join(rows)}</table>"""


def _rows(fields: list[tuple[str, str]]) -> str:
    cells = "".join(f"<tr><td>{escape(k)}</td><td>    </td><td>{escape(v)}</td></tr>" for k, v in fields)
    return f"<table>{cells}</table>"


def _item_details(book: Book, branches: list[str]) -> str:
    left = int(book.entry.get("renewals_left", 2))
    renewals = (
        f"{left}"
        if left
        else "0<br/><br/><font>Renewals denied because:<ul><li>The item has been reserved by another patron.</li></ul></font>"
    )
    table = _rows(
        [
            ("Title", book.title),
            ("Author", book.author),
            ("Format", "Book"),
            ("Item Barcode", f"3{int(book.item_id):013d}"),
            ("Item call number", f"FIC {book.author.split(',')[0].upper()}"),
            ("Owning library", str(book.entry.get("branch", branches[0]))),
            ("Loaning Branch", str(book.entry.get("loaned_at", branches[-1]))),
            ("Date of Checkout", _us(book.day("checked_out"))),
            ("Due date", _us(book.day("due"))),
        ]
    )
    return table.replace("</table>", f"<tr><td>Renewals Permitted</td><td>    </td><td>{renewals}</td></tr></table>")


def _request_details(book: Book, branches: list[str]) -> str:
    status = str(book.entry.get("status", "waiting"))
    label = str(book.entry.get("label") or STATUS_LABELS.get(status, status))
    placed = book.day("placed")
    since = book.day("since") or placed
    return _rows(
        [
            ("Title", book.title),
            ("Author", book.author),
            ("ISBN/ISSN", book.isbn),
            ("Format", "Book"),
            ("Status", f"{label} [{_us(since)}]"),
            ("Date Placed", _us(placed)),
            ("Activation date", _us(placed)),
            ("Expiration Date", _us(placed + timedelta(days=365) if placed else None)),
            ("Pickup library", str(book.entry.get("pickup", branches[0]))),
            ("Process", "First available copy."),
        ]
    )


LOAN_COPIES = {"in": 1, "out": 3}
REQUEST_COPIES = {"out": 5, "held": 2, "in_transit": 1, "on_order": 1}


def _all_titles(loans: list[Book], requests: list[Book]) -> list[tuple[Book, dict[str, int]]]:
    seen: dict[str, tuple[Book, dict[str, int]]] = {}
    for book in requests:
        seen.setdefault(book.bib_id, (book, book.copies(REQUEST_COPIES)))
    for book in loans:
        seen.setdefault(book.bib_id, (book, book.copies(LOAN_COPIES)))
    return list(seen.values())


def _search_results(titles: list[tuple[Book, dict[str, int]]], origin: str) -> str:
    blocks = []
    for pos, (book, copies) in enumerate(titles, start=1):
        total = sum(copies.values())
        available = copies.get("in", 0)
        requests = int(book.entry.get("requests_on_title", copies.get("held", 0) + 3))
        blocks.append(f"""<div class="result"><div class="nsm-brief-primary-title-group">
<a class="nsm-brief-action-link" href="{origin}/polaris/search/title.aspx?ctx={CTX}&amp;pos={pos}&amp;cn={book.bib_id}">{escape(book.title)}</a></div>
<div class="nsm-brief-primary-author-group"> by <span>{escape(book.author)}</span></div>
<img src="https://secure.syndetics.com/index.aspx?isbn={book.isbn}/sc.gif"/>
<div><span class="nsm-brief-label">Format: </span><span>Book</span></div>
<div><span class="nsm-brief-label">Available copies: </span><span>{available} (of {total})</span></div>
<div><span class="nsm-brief-label">Current requests: </span><span>{requests}</span></div></div>""")
    return "".join(blocks)


_COVER_COLOURS = ("#2f4858", "#33658a", "#86bbd8", "#758e4f", "#f6ae2d", "#f26419", "#9b2335", "#5b4b8a", "#2a7f62")


def _wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines[:5]


def _cover_svg(book: Book | None) -> str:
    """Draw a plain cover: a coloured board with the title and the author's surname."""
    title = book.title if book else "Demo book"
    surname = book.author.split(",")[0] if book else ""
    colour = _COVER_COLOURS[int(hashlib.sha256(title.encode()).hexdigest(), 16) % len(_COVER_COLOURS)]
    lines = "".join(
        f'<tspan x="100" dy="{0 if i == 0 else 26}">{escape(line)}</tspan>' for i, line in enumerate(_wrap(title, 12))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="300" viewBox="0 0 200 300">'
        f'<rect width="200" height="300" fill="{colour}"/><rect x="0" y="0" width="12" height="300" fill="#000" '
        'opacity="0.18"/><rect x="24" y="24" width="152" height="252" fill="none" stroke="#fff" stroke-opacity="0.6"/>'
        '<text y="110" font-family="Georgia, serif" font-size="22" fill="#fff" text-anchor="middle">'
        f'{lines}</text><text x="100" y="252" font-family="Helvetica, Arial, sans-serif" font-size="14" fill="#fff" '
        f'text-anchor="middle" letter-spacing="2">{escape(surname.upper())}</text></svg>'
    )


def _availability(copies: dict[str, int], branches: list[str]) -> str:
    pieces: list[list[str]] = [[] for _ in branches]
    n = 0
    for state, count in copies.items():
        for _ in range(count):
            pieces[n % len(branches)].append(COPY_LABELS.get(state, state))
            n += 1
    rows = [
        (
            '<table class="table availability__table"><tr><th>Call number</th><th>Local information</th>'
            "<th>Status</th><th>Type</th></tr>"
        )
    ]
    for branch, labels in zip(branches, pieces, strict=True):
        if not labels:
            continue
        available = sum(1 for label in labels if label == "In")
        rows.append(
            f'<tr class="location"><td class="location" colspan="4"><a class="group">{escape(branch)}</a>'
            f'<div class="resultsdate">({available} of {len(labels)} available)</div></td></tr>'
        )
        rows.extend(
            f'<tr class="piece"><td class="piecefront">FIC</td><td class="piece"></td>'
            f'<td class="piece">{escape(label)}</td><td class="piece">Book</td></tr>'
            for label in labels
        )
    return "".join(rows) + "</table>"


def build_app(scenario: Scenario) -> web.Application:  # noqa: C901 - one router for the whole demo site
    """Return the demo catalog as an aiohttp application."""
    sessions: set[str] = set()

    def today() -> date:
        return date.today()  # noqa: DTZ011 - the demo follows the machine's calendar, like a real catalog

    def need_session(request: web.Request) -> None:
        if request.cookies.get("auth") not in sessions:
            raise web.HTTPFound("/polaris/logon.aspx")

    def origin(request: web.Request) -> str:
        return str(request.url.origin())

    @web.middleware
    async def log_requests(request: web.Request, handler: Any) -> web.StreamResponse:
        LOGGER.info("%s %s", request.method, request.path_qs)
        return await handler(request)

    async def home(_: web.Request) -> web.Response:
        return _page(f'<a href="/polaris/default.aspx?ctx={CTX}">Search the catalog</a>')

    async def catalog_home(_: web.Request) -> web.Response:
        return _page("Demo catalog")

    async def logon_get(request: web.Request) -> web.Response:
        if request.query.get("logoff") == "1" and request.cookies.get("auth") in sessions:
            # The integration logs out at the end of every check, so the story moves on between checks.
            sessions.discard(request.cookies.get("auth", ""))
            for change in scenario.advance(today()):
                LOGGER.info("  progress: %s", change)
        return _page(_logon())

    async def logon_post(request: web.Request) -> web.Response:
        form = await request.post()
        card, pin = scenario.credentials()
        if (
            form.get("ctl00$BodyMainContent$textboxBarcodeUsername"),
            form.get("ctl00$BodyMainContent$textboxPassword"),
        ) != (card, pin):
            return _page(_logon("Card number or PIN is incorrect. Login attempt 1 of 5."))
        token = secrets.token_hex(8)
        sessions.add(token)
        response = web.HTTPFound("/polaris/patronaccount/default.aspx")
        response.set_cookie("auth", token)
        raise response

    async def welcome(request: web.Request) -> web.Response:
        need_session(request)
        return _page("Welcome")

    async def items_out(request: web.Request) -> web.Response:
        need_session(request)
        loans, _, branches = scenario.books(today())
        return _page(_items_out(loans, branches, origin(request)))

    async def requests_page(request: web.Request) -> web.Response:
        need_session(request)
        _, requests, branches = scenario.books(today())
        return _page(_requests(requests, branches, origin(request)))

    async def item_info(request: web.Request) -> web.Response:
        need_session(request)
        loans, _, branches = scenario.books(today())
        book = next((b for b in loans if b.item_id == request.query.get("RecID")), None)
        if book is None:
            raise web.HTTPNotFound
        return web.Response(text=_item_details(book, branches), content_type="text/html")

    async def request_info(request: web.Request) -> web.Response:
        need_session(request)
        _, requests, branches = scenario.books(today())
        book = next((b for b in requests if b.hold_id == request.query.get("ReqID")), None)
        if book is None:
            raise web.HTTPNotFound
        return web.Response(text=_request_details(book, branches), content_type="text/html")

    async def search(_: web.Request) -> web.Response:
        return _page("results")

    async def results(request: web.Request) -> web.Response:
        loans, requests, _ = scenario.books(today())
        return web.Response(
            text=_search_results(_all_titles(loans, requests), origin(request)), content_type="text/html"
        )

    def _title(request: web.Request, key: str) -> tuple[Book, dict[str, int], list[str]]:
        loans, requests, branches = scenario.books(today())
        for book, copies in _all_titles(loans, requests):
            if book.bib_id == request.query.get(key):
                return book, copies, branches
        raise web.HTTPNotFound

    async def title(request: web.Request) -> web.Response:
        book, copies, _ = _title(request, "cn")
        avail = (
            f"{origin(request)}/polaris/search/components/ajaxavailability.aspx?fp=0&level=local&morelink=0"
            f"&pos=1&bibid={book.bib_id}&displayAeonOnly=0"
        )
        fields = [
            ("Title:", book.title),
            ("Author:", book.author),
            ("Format:", "Book"),
            ("ISBN:", book.isbn),
            ("Copies owned:", str(sum(copies.values()))),
            ("Current requests:", "3"),
        ]
        rows = "".join(f"<tr><td>{escape(k)}</td><td>{escape(v)}</td></tr>" for k, v in fields)
        return _page(f"<table>{rows}</table><script>var availabilityUrl = '{avail}';</script>")

    async def availability(request: web.Request) -> web.Response:
        _, copies, branches = _title(request, "bibid")
        return web.Response(text=_availability(copies, branches), content_type="text/html")

    async def cover(request: web.Request) -> web.Response:
        loans, requests, _ = scenario.books(today())
        book = next((b for b in [*loans, *requests] if b.isbn == request.query.get("isbn")), None)
        return web.Response(
            text=_cover_svg(book), content_type="image/svg+xml", headers={"Cache-Control": "max-age=3600"}
        )

    app = web.Application(middlewares=[log_requests])
    app.router.add_get("/", home)
    app.router.add_get("/polaris/default.aspx", catalog_home)
    app.router.add_get("/polaris/logon.aspx", logon_get)
    app.router.add_post("/polaris/logon.aspx", logon_post)
    app.router.add_get("/polaris/patronaccount/default.aspx", welcome)
    app.router.add_get("/polaris/patronaccount/itemsout.aspx", items_out)
    app.router.add_get("/polaris/patronaccount/requests.aspx", requests_page)
    app.router.add_get("/polaris/patronaccount/components/ajaxiteminfo.aspx", item_info)
    app.router.add_get("/polaris/patronaccount/components/ajaxrequestdetails.aspx", request_info)
    app.router.add_get("/polaris/search/searchresults.aspx", search)
    app.router.add_get("/polaris/search/components/ajaxResults.aspx", results)
    app.router.add_get("/polaris/search/title.aspx", title)
    app.router.add_get("/polaris/search/components/ajaxavailability.aspx", availability)
    app.router.add_get("/covers/jacket.svg", cover)
    return app


def main() -> None:
    """Serve the demo catalog until interrupted."""
    parser = argparse.ArgumentParser(description="Serve a demo Polaris PowerPAC catalog from a scenario file.")
    parser.add_argument("--scenario", type=Path, required=True, help="the YAML scenario to serve")
    parser.add_argument("--port", type=int, default=8765, help="the port on 127.0.0.1 (default 8765)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    web.run_app(build_app(Scenario(args.scenario)), host="127.0.0.1", port=args.port, print=None, access_log=None)


if __name__ == "__main__":
    main()
