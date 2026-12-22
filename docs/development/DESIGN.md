# Polaris PowerPAC Library: integration design

> Copied from the library repository's `docs/HA_INTEGRATION_GUIDE.md`
> ([apaperclip/aiopolaris_powerpac](https://github.com/apaperclip/aiopolaris_powerpac), commit 210ba27).
> From here on, **this file** is the integration's design record; update it here.
> Paths under `/workspace/` refer to the original agent workspace.
>
> **Decisions of 2026-12-12** (integration session) are folded in below; the three that are hard to reverse
> also have decision records in [`decisions/`](decisions/README.md). Where this guide's file layout and the
> blueprint's differ, the blueprint's package layout in [`ARCHITECTURE.md`](ARCHITECTURE.md) wins (§7.1).
>
> **Since 2026-12-14 the tracking lives in this repository.** The tracker, projection, metrics and `run_check`
> (§6.3–6.8) moved from the library into `custom_components/polaris_powerpac/tracking/` with the same API and the same
> stored format ([decision record](decisions/20261213-tracking-package.md)); import them from
> `custom_components.polaris_powerpac.tracking`. The library is a client only from 0.11.0 (§6.1, §6.2, §6.9 and its
> models). The stored history sits behind `PolarisPowerpacStore` (`coordinator/store.py`), version 1.2 (1.1 plus optional
> `cover_url` and `estimates`; 1.1 data loads unchanged). Where
> older text below says the library tracks, estimates or counts, read `tracking/`.

> **For the agent building the integration.** This document is the hand-off from
> the session that built the `aiopolaris-powerpac` Python library. It records every
> decision made with the user, the facts learned about their library's catalog,
> the library's API, and a recommended integration design. Read it fully before
> writing code. Items marked **UNDECIDED** need the user's input.

---

## 0. TL;DR

- Build a custom integration `custom_components/polaris_powerpac/` (domain
  **`polaris_powerpac`**, display name **"Polaris PowerPAC Library"**).
- Scraping and parsing live in the library `aiopolaris_powerpac` (PyPI `aiopolaris-powerpac` 0.11.1, repo
  [apaperclip/aiopolaris_powerpac](https://github.com/apaperclip/aiopolaris_powerpac), 100% branch coverage, mypy
  strict). Lifecycle tracking, estimates and metrics live in this integration's `tracking/` package (100% branch
  coverage). **The integration must not scrape or parse HTML itself.**
- One coordinator update = `await run_check(client, tracker, today, scope=…)` from `tracking/`, then
  `store.async_save(tracker.to_dict())`, then fire events. That's it.
- **Schedule (decided):** checks at **8:00, 12:00 and 16:00** local time. The first
  successful check of the day is a **full** check; the others are **requests-only**
  (`CheckScope.REQUESTS`, 1 page + login) for faster "ready for pickup". §7.4.
- **Organise by "Checked out" and "Requested"** using **two read-only To-do list
  entities** (agreed with the user): one item per book, the item's due date is the
  book's key date (due date / pick-up-by / estimated ready), the description holds
  status and other dates. Tracking: `tracker.checked_out()`, `tracker.requested()`,
  `journey.key_date`, `journey.description()`, `journey.as_row()`. See §7.5.
- Plus a few summary sensors + a calendar + **one status sensor per book** (decided).
  The user explicitly does **not** want "tens of entities per book".
  Count sensors (`checked_out`, `overdue`, `requests_waiting`, `requests_ready`)
  list the status sensors of exactly the books they count in an `entity_id`
  attribute, like a group; each book's details are on its own sensor (§7.5b).
- **One config entry = one library card**, titled `<HA user's name> ••<last 4>`;
  a library name is asked for only when cards come from different catalogs (§7.3).
- Never use the user's real credentials from the agent session. The catalog locks
  a card for 5 minutes after 5 failed logins.

---

## 1. Project status and where things are

| Item                                | Location / state                                                                                                                                                                                                       |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Library source                      | [apaperclip/aiopolaris_powerpac](https://github.com/apaperclip/aiopolaris_powerpac); in the dev container at `/workspaces/aiopolaris_powerpac` ([`LIBRARY_WORKSPACE.md`](LIBRARY_WORKSPACE.md))                        |
| Library tests                       | `script/library check` in the dev container, or `uv run pytest --cov` in the library                                                                                                                                   |
| Library version                     | `0.11.1`, a client only; published on PyPI from tag `v0.11.1` and pinned here (§11)                                                                                                                                    |
| Tracking                            | `custom_components/polaris_powerpac/tracking/`, tests in `tests/tracking/`; the stored-data compatibility test is `tests/test_storage_compat.py`                                                                       |
| Integration                         | This repository. `0.2.0` released; `0.3.0-beta.1` (pre-release) adds covers, the book timeline, owning library, Next due skipping overdue books, estimates after 3 days and the estimates log with its accuracy sensor |
| Trying it without a card            | `script/demo-catalog`, a fake catalog of made-up books for the development instance                                                                                                                                    |
| User run instructions               | the library's `RUN_LOCALLY.md` (CLI with a real card in a throwaway container)                                                                                                                                         |
| Real (scrubbed) dumps from the user | the library's git-ignored `fixtures/`; contains the user's reading list. **Do not copy into any repo.** Anonymised versions are in `tests/fixtures/` there and in `tests/tracking/fixtures/` here                      |

---

## 2. Working rules for the agent (from the user)

1. **Credentials stay with the user.** The agent can read the container's env,
   files and `/proc`, so the user runs anything needing their card/PIN in a
   **separate throwaway container** (see `RUN_LOCALLY.md`) and shares only output
   files they've reviewed. Never ask for, store or echo the card number or PIN.
2. **Don't log in to the real catalog from the agent.** Earlier sessions used a
   made-up card a few times; failed logins count toward a lockout (possibly per IP,
   which the agent shares with the user's network). Public catalog pages (search,
   title, availability) are fine, paced, sparingly.
3. **Multi-line pastes arrive split into separate messages** in the user's
   terminal UI. Ask the user to write output to a file under
   `/workspace/aiopolaris-powerpac/fixtures/` and tell you when it's safe to read.
4. **Fixtures:** anything committed must be anonymised (titles, authors, ISBNs,
   barcodes, branch names, request ids replaced). The library's `--dump` already
   scrubs personal data; still let the user review before reading.
5. The user prefers being asked before design changes; don't change behaviour
   they didn't ask for (e.g. an earlier unrequested change to the loan-period seed
   had to be reverted).
6. **Commit before renaming or bulk-editing** anything, and back up files outside
   git (`/workspace/START_HERE.md`, `/workspace/PRIVATE_LIBRARY_NOTES.md`) first.
   Check file sizes right after a bulk edit.

---

## 3. Decisions already made

| Topic                                         | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Domain                                        | `polaris_powerpac` (HA loads `custom_components.polaris_powerpac`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Library name                                  | **`aiopolaris-powerpac`** on PyPI, imported as **`aiopolaris_powerpac`** (renamed from `aiopolaris-powerpac` in 0.10.0, before any release; the `aio` prefix follows HA's convention for asyncio libraries). The CLI is `aiopolaris-powerpac`. The repo folder is `/workspace/aiopolaris-powerpac` (renamed too). The GitHub repo is **`apaperclip/aiopolaris_powerpac`** (underscore; public): <https://github.com/apaperclip/aiopolaris_powerpac>. The integration domain, events, actions and Store keys stay `polaris_powerpac`.                                                                                                                                           |
| Display name                                  | `Polaris PowerPAC Library`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Description                                   | Uses the word "library", e.g. "Track your library checkouts, holds and due dates from a Polaris PowerPAC catalog."                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Supported catalogs                            | Polaris **PowerPAC** only (URLs `/polaris/…aspx`). Not Vega, Aspen, BiblioCommons, Mobile PAC.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| No prefilled library                          | Do **not** prefill the user's library anywhere (library or integration). User enters a catalog URL.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Source of truth                               | The library catalog. A check that loads successfully is applied as-is (no "suspicion" logic). A check that fails to load is skipped entirely.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| History                                       | Change history lives in HA (events + entity state history). The library's records keep current values plus a per-book dated `timeline` (needed for the calendar).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Persistence                                   | Tracker state in HA `Store` → `.storage/polaris_powerpac.<config_entry_id>`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Organisation                                  | Two groups, **Checked out** and **Requested**, each listing books with status, dates and forecast dates — presented as **two read-only To-do lists** (§7.5).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Config entry                                  | **One config entry = one library card** (decided). A family adds the integration once per card; each entry has its own client, login, Store, device and entities.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Card naming                                   | Config entry title (= device name = entity ID prefix) prefilled as the **HA user's name + last 4 digits**, e.g. `Jane ••1234`; user can edit it. When the user already has a card from a **different catalog**, the flow **asks for a library name** and appends it, e.g. `Jane ••1234 Example Library`. No library change needed. Details §7.3 step 6.                                                                                                                                                                                                                                                                                                                        |
| Count sensors' book lists                     | **Revised 2026-12-12:** each count sensor (`checked_out`, `overdue`, `requests_waiting`, `requests_ready`) lists the **status sensors** of exactly the books it counts in an `entity_id` attribute, like a group (`expand()` works); state = number of entries. The book's dates and details are attributes of its **own status sensor**. Replaces the earlier `books` row lists ("option 1"), which made the count sensors carry ~35 fields per book. No separate `requested` sensor; the full Requested view is the To-do list. Ended-but-listed requests appear only there.                                                                                                 |
| Entities                                      | 2 To-do lists + few summary sensors + calendar + **one status sensor per book** (decided; the user was OK with 1–2 per book, never tens).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Calendar                                      | **Decided (trial): both** — calendar **A** (one entry per book, retitled as it moves) and calendar **B** (one entry per stage) as two calendar entities, so the user can compare them; one is dropped before 1.0. Titles and emoji §7.6.                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Waiting-book calendar text                    | Only what affects place in line + estimate (position, copies on shelf / checked out, estimated ready date).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| Ready-book calendar text                      | `Ready for pickup at <branch>` / `Pick up by <date>`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| Copy breakdown (87 copies = 63 out, 11 held…) | **Not** as entities. Available via an action returning data, sensor attributes, calendar text (summary only), diagnostics.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Estimated ready date                          | Status-based estimates (copy found / shipped / held) appear immediately. Queue-based estimates only after **3 days** of observing the request.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Loan-period seed                              | Learned internally from the user's own checkouts (median of first-due − checkout), default 21. **Not exposed** in HA.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| Lifecycle                                     | One "journey" per book; request linked to the loan it became.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| Check frequency                               | **Decided:** fixed times **8:00, 12:00, 16:00** (HA local time), **set in code, not an option** (decision record `20261212-scheduled-checks-persisted-history`). Custom timing: turn off "Enable polling for changes" and call the refresh action from an automation. Most data needs only a daily check, so the **first successful check of the day is full** (checked out + requests + title search); the later ones are **requests-only** (requests page only; loans untouched). If a request vanished, the library also reads the checked-out page so a pickup is linked to its loan. No checks at other times (and none on HA restart if today's full check already ran). |
| Retention of finished journeys                | **Decided: keep forever.** No retention option for now (`tracker.prune()` exists if ever needed).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Per-book entities                             | **Decided: one status sensor per book** (`SensorDeviceClass.ENUM`, options = `JourneyState` values) for its state history graph. No per-book estimate sensor. Removed once the book is finished (see §7.5b for timing).                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Status label meanings                         | **Decided: manual `status_overrides` for now**; auto-learning from the Requests page status key later (needs a sample of that HTML from the user).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Unique ID                                     | **Decided:** SHA-256 of the card number (whitespace removed), nothing else — no host, URL, `ctx` or library name. Treated as personal data (redacted in diagnostics). Decision record `20261212-unique-id-hashed-card-number`.                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Failed checks                                 | **Decided:** keep showing everything as of the last successful check (entities stay available); a **Last successful check** diagnostic sensor; a Repairs issue after a day without a successful check. A refused login still starts re-auth.                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| To-do item titles                             | **Decided:** the same status emoji as the calendar; **book title first, then the status** (revised 2026-12-12, was status first); no date (the item's due date shows it), e.g. `Project Hail Mary · 📬 Ready`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Checkouts blocked                             | **Decided 2026-12-12:** some libraries block checkouts once a book is overdue by N days (the user's: 30). The catalog shows no block message, so it is calculated. Option "Overdue days before checkouts are blocked", **0 = off (default)**. When on: a `checkouts_blocked` problem binary sensor (attributes: `entity_id` of the blocking book sensors, `blocked_since`), a `checkouts_blocked_from` date sensor (earliest block date of the books on loan, attribute `title`), and `blocks_checkouts_on` on each book sensor. Overdue calendar titles mention it (§7.6). Turning the option off removes the two entities.                                                   |
| Blueprints                                    | **Decided: not now.** Get the integration working first, then revisit; until then example automations in the docs only.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Library or own client                         | **Decided:** this library, no `api/` package in the integration. Decision record `20261212-use-aiopolaris-powerpac`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Optional extras                               | **Decided: all yes** — finished books shown as completed items in the To-do lists (30 days); a `refresh` action (requests-only if today's full check already ran); Repairs issues (missing `ctx`, repeated parse errors); logbook entries (§7.8); HACS distribution.                                                                                                                                                                                                                                                                                                                                                                                                           |

---

## 4. Undecided — ask the user

**All four questions from the library session were settled on 2026-12-12** (§3): both calendars as a
trial, the title format in §7.6, the same emoji in To-do items, and no blueprints for now.

Also decided on 2026-12-12:

- **Reconfigure step:** keep the blueprint's, to change the catalog URL without re-adding the card; the same card
  only. **A new PIN goes through reauth** (HA's rule: reconfigure is not for login changes), which starts when the
  catalog refuses the stored PIN (§7.3).
- **Estimates in the copy found / in transit titles** (`🚚 In transit, ready ~Dec 12`): yes (§7.6).

- **Refresh action:** ID `refresh_data` (the blueprint's; returns `success` / `refreshed_at`), shown as
  **"Check library now"**; checks the catalog with the scope rule of §7.4 (§7.7).

---

## 5. Background: Polaris PowerPAC and the user's library

### 5.1 System

- **Polaris** = the ILS (Clarivate, formerly Innovative). **PowerPAC** = its
  public web catalog / patron account site (ASP.NET WebForms). The user's catalog
  footer: `Version: 8.1.7065.1 © 2026 Clarivate`.
- No patron API; the library scrapes HTML. PAPI (official API) needs staff keys.

### 5.2 The user's library (do not hard-code any of this)

- The user's library is a member of a multi-library consortium sharing one
  PowerPAC catalog. **Its name, URLs and branch names are deliberately not in this
  public repo** — they're in `/workspace/PRIVATE_LIBRARY_NOTES.md` (outside the
  repo; read it in the agent workspace, never copy it into code, tests, docs or
  commits).
- The library's homepage links to the consortium catalog
  `https://<catalog-host>/polaris/…?ctx=<org>.1033.0.0.<n>`.
- `ctx` = `<org>.<lang>.x.x.x`; `<org>` selects the member library, 1033 = English.
- **The catalog URL must carry `ctx`**: without it, the search results show
  "System availability" and **omit "Current requests"** (`current_requests=None`).
  Homepage discovery finds the `ctx`. Config flow should warn if
  `client.ctx is None` after `verify_catalog()`.

### 5.3 Login and lockout

- Login: `logon.aspx` form (ViewState) with card number + PIN.
- Failed login message: "…card number or PIN you entered is incorrect… Login
  attempt N of 5; after 5 unsuccessful attempts, you will be unable to log in for
  5 minutes." Tracking key unknown (card number and/or IP).
- ⇒ **Never retry a failed login automatically.** On `PolarisAuthError` raise
  `ConfigEntryAuthFailed` and start re-auth.

### 5.4 Hold status labels at this library (renamed from Polaris defaults)

| Catalog label | Description on the site                                                   | Library `HoldStatus`                                 |
| ------------- | ------------------------------------------------------------------------- | ---------------------------------------------------- |
| Requested     | "Your reserve request has been received and you are on the waiting list." | `active` (waiting)                                   |
| **Active**    | "An item has been found to fill your request."                            | default `active` ⚠️ — **needs override → `pending`** |
| Shipped       | "Your item is in transit to your pickup location."                        | `in_transit`                                         |
| Held          | "Your item is currently available for pick up."                           | `ready`                                              |
| Suspended     | "You have postponed the item and remain on the waiting list…"             | `inactive`                                           |
| Cancelled     | "…you will be removed from the waiting list after 14 days."               | `cancelled`                                          |
| Unclaimed     | "…held for more than 7 days and is no longer available for pick up."      | `unclaimed`                                          |
| Expired       | "No items were found to fill your request in the specified time period."  | `expired`                                            |
| Not supplied  | "No items were found to fill your request."                               | `not_supplied`                                       |

Standard Polaris uses "Active" = waiting, "Pending" = found. So the config/options
flow should offer `status_overrides`, and for this user the needed value is
`{"Active": "pending"}`. Without it a found copy is treated as still waiting.
Matching is case-insensitive and ignores trailing "(as of …)"/"[date]".

Status cells look like `Requested (since 12/11/2026)` or `Active (as of 12/11/2026)`
— both parsed into `status_date`.

### 5.5 Stable identifiers (confirmed from real link shapes)

| Thing                | Link                                                                         | Library field                                        |
| -------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------- |
| Physical copy (loan) | `patronaccount/components/ajaxiteminfo.aspx?RecID=N&VendorObjID=&VendorID=N` | `Checkout.details_url`, `Checkout.item_id` (= RecID) |
| Request              | `patronaccount/components/ajaxrequestdetails.aspx?ReqID=N&ReqTypID=N`        | `Hold.details_url`, `Hold.hold_id` (= ReqID)         |
| Title (bib record)   | `search/title.aspx?…&cn=N`                                                   | `bib_id`                                             |

No row positions or session values ⇒ safe identities across checks.

### 5.6 Page facts

- Items Out columns: Title, Due date, Renewals available, Call number, Owning
  library, Format (empty), Item Details link. **No author column.**
- Renewable rows have a checkbox ⇒ `can_renew`. Non-renewable rows had
  "reserved by another patron" as the block reason.
- Requests columns: Title (+ "by Author"), Status (+ date), Position ("56 of 56"),
  Pickup library, Format, information link. No request-date column; **Date Placed**
  is on the request details page.
- Item Details page: Title, Author, Publisher, Format, Item Barcode, Item call
  number, Owning library, Loaning Branch, Date of Checkout, Due date, Renewals
  Permitted (+ "Renewals denied because: …"). No requested date.
- Request details page: Title, Author, ISBN/ISSN, Format, Series, Status
  (`Active [12/11/2026]`), Date Placed, Activation date, Expiration Date, Pickup
  library, Process ("First available copy.").
- Public search (`ajaxResults.aspx`) per title: "Available copies: X (of Y)",
  "Current requests: N", author, format, year, series, ISBN. A Boolean search
  `CN=a OR CN=b …` returns many titles in one page (any `hpp` works; verified 23/23).
- Public availability (`ajaxavailability.aspx`) lists every copy with a status:
  `In`, `Out`, `Held`, `Transferred`, `On-Order`, `Shelving Cart`, …
  ("Available copies … of 87" **includes on-order copies**.)
- Loan period at this library: 21 days.
- Lists are assumed unpaginated; the parser **refuses** pages showing
  "Page X of N" with N > 1 (raises `PolarisParseError`) to avoid false returns.

---

## 6. Library and tracking API reference

§6.1, §6.2 and §6.9 are the library: import them from `aiopolaris_powerpac` (0.11.1; Python ≥ 3.12; dependencies
`aiohttp>=3.9`, `beautifulsoup4>=4.12`; ships `py.typed`; mypy strict). §6.3–6.8 are this integration's
`tracking/` package: import them from `custom_components.polaris_powerpac.tracking`; it never imports Home Assistant.

### 6.1 Client

```python
PolarisClient(catalog_url: str, barcode: str, pin: str, *,
              ctx: str | None = None,
              status_overrides: dict[str, HoldStatus | str] | None = None,
              session: aiohttp.ClientSession | None = None,
              timeout: float = 30,
              parse_in_thread: bool = True,
              request_interval: float | None = None)   # default 1.0 s between requests
```

| Method                                              | Requests                                         | Notes                                                                                                                                     |
| --------------------------------------------------- | ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `await verify_catalog() -> str`                     | 1–3                                              | No login. Follows a homepage link to the catalog if needed. Returns base URL. Raises `PolarisNotCatalogError` / `PolarisConnectionError`. |
| `client.ctx`, `client.base_url`                     | –                                                | After `verify_catalog()`; warn if `ctx is None`.                                                                                          |
| `await login()`                                     | 2                                                | Raises `PolarisAuthError` with the catalog's message. Use in config flow to validate.                                                     |
| `await logout()`                                    | 1                                                | Optional, e.g. on unload.                                                                                                                 |
| `await close()`                                     | –                                                | Closes only a session the client created itself.                                                                                          |
| `await get_account() -> Account`                    | 2 (+2 login if session expired)                  | `Account.checkouts`, `Account.holds`                                                                                                      |
| `await get_item_details(checkout)`                  | 1                                                | Re-logs in once on session expiry.                                                                                                        |
| `await get_request_details(hold)`                   | 1                                                | Same.                                                                                                                                     |
| `await get_titles(bib_ids, *, copy_details_for=())` | 2 per 50 titles, +1 per id in `copy_details_for` | Public.                                                                                                                                   |
| `await get_copy_status(bib_id) -> TitleInfo`        | 2                                                | Public, any title: `.copies` (CopyCounts), `.branches`, author, ISBN, requests. For an HA action.                                         |
| `normalize_catalog_url(url) -> (URL, ctx)`          | –                                                | Raises `ValueError` on typos (no TLD, spaces, `https:/x`). Use in config flow.                                                            |

Politeness built in: ≥1 s between requests, never parallel, no auto-retries,
gzip, 30 s timeout, honest UA `aiopolaris-powerpac/<ver> (personal library account
sync; Home Assistant)`, parsing in a worker thread.

**Session:** pass `async_create_clientsession(hass)` (own cookie jar). Do **not**
pass `async_get_clientsession(hass)` (shared jar).

### 6.2 Exceptions → HA mapping

| Exception                                                | Meaning                                         | In coordinator                                         | In config flow       |
| -------------------------------------------------------- | ----------------------------------------------- | ------------------------------------------------------ | -------------------- |
| `PolarisAuthError`                                       | Bad card/PIN or session couldn't be established | `ConfigEntryAuthFailed` (starts re-auth; stop polling) | error `invalid_auth` |
| `PolarisConnectionError` (`.status` = HTTP code or None) | Network/HTTP                                    | `UpdateFailed`                                         | `cannot_connect`     |
| `PolarisParseError`                                      | Unexpected page (layout change, paginated list) | `UpdateFailed`                                         | `unknown`            |
| `PolarisNotCatalogError`                                 | URL isn't / doesn't link to a PowerPAC catalog  | –                                                      | `not_catalog`        |
| `ValueError` (from `normalize_catalog_url`/client ctor)  | Malformed URL                                   | –                                                      | `invalid_url`        |

All inherit `PolarisError` except `ValueError`.

### 6.3 One check: `run_check`

```python
result: CheckResult = await run_check(client, tracker, today, *,
                                      scope=CheckScope.FULL,      # or CheckScope.REQUESTS / "requests"
                                      fetch_titles=None,          # default: True for full, False for requests
                                      max_details_per_check=20)
# CheckResult(account, events: list[Event], titles: dict[str, TitleInfo],
#             details_fetched: int, details_pending: int, warnings: list[str],
#             scope: CheckScope)   # what was actually applied
```

Scopes:

| Scope                                               | Pages                                               | Updates                                                                                                                           |
| --------------------------------------------------- | --------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `CheckScope.FULL`                                   | checked out + requests + new details + title search | everything                                                                                                                        |
| `CheckScope.REQUESTS`                               | requests page + new requests' details               | requests only; **loans untouched**; `result.account.checkouts == []` (read loans from the tracker)                                |
| `REQUESTS`, but a known request is no longer listed | + checked-out page (no title search)                | full account update so a pickup becomes a loan linked to its request (`request_fulfilled`), not "removed"; `result.scope == FULL` |

Policy (implemented in the library):

| Step                                                                   | On failure                             |
| ---------------------------------------------------------------------- | -------------------------------------- |
| Account pages                                                          | raise; **tracker untouched**           |
| Details pages — only for loans/requests never fetched, max 20/check    | skip item, warning, retried next check |
| Batched title search (+ per-copy list for holds still waiting in line) | continue without titles, warning       |
| `PolarisAuthError` anywhere                                            | always raised                          |

Typical request count: full ~5 (+1 per waiting hold, +1 per new item once);
requests-only 1 (+2 if a login is needed, +1 per new request once, +1 if a
request vanished). With the decided schedule: about 3 logins and ~10 pages a day.

### 6.4 Tracker

```python
Tracker(*, due_soon_days=2, turnaround_days=5, min_observation_days=3,
        default_loan_period_days=21)
Tracker.from_dict(data | None) -> Tracker      # {} or None → empty tracker
tracker.to_dict() -> dict                       # JSON-safe; has "version": 1
tracker.update(account, today, *, item_details, request_details, titles,
               include_loans=True) -> list[Event]  # run_check calls this; include_loans=False
                                                  # raises ValueError if a request vanished
tracker.requests_gone(holds) -> list[Request]  # open requests no longer listed
tracker.last_update / tracker.last_loans_update # date of last check / last full (loans) check
tracker.journeys(today) -> list[Journey]       # newest first, one per book lifecycle
tracker.checked_out(today) -> list[Journey]    # books you have: soonest due first (overdue first)
tracker.requested(today) -> list[Journey]      # requests still listed: ready, in transit, copy found,
                                               #   waiting, suspended, then ended-but-listed (cancelled ~14 d)
tracker.recently_finished(today, days=30)      # returned / ended in the window, newest first
tracker.project(request, today) -> Projection | None
tracker.typical_loan_period_days() -> int      # internal seed
tracker.prune(before: date) -> int             # drops whole finished journeys
tracker.loans / tracker.requests / open_loans / open_requests
```

`today` must be the **HA-local date**: `dt_util.now().date()`.

### 6.5 Journey (one book: request → loan → return)

| Field                                  | Type                       | Use                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| -------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `id`                                   | str                        | Stable per journey (request record id if requested, else loan id). Use for per-book entity `unique_id`, To-do item `uid` and calendar `uid`.                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `key_date`                             | date / None                | The one date a list shows: checked out → due date; ready → pick-up-by; waiting / copy found / in transit → estimated ready (None in the first week); finished → end. → To-do `due`.                                                                                                                                                                                                                                                                                                                                                                                |
| `as_row()`                             | dict                       | Flat, JSON-safe row (dates ISO): id, title, author, isbn, bib_id, state, is_open, key_date, start, end, checkout_date, due_date, days_until_due, days_overdue, renewals_left, can_renew, renewals_used, loaning_branch, returned_on, placed_date, status_text, status_date, position, queue_length, pickup_location, pickup_by, ready_on, expiration_date, outcome, estimated_ready, estimated_earliest, estimated_latest, estimate_method, copies_on_shelf, copies_checked_out, current_requests. → sensor `books` attributes, action responses, Markdown tables. |
| `as_of`                                | date                       | The `today` the view was built for.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `title`, `author`, `isbn`, `bib_id`    | str / None                 |                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `summary` (property)                   | str                        | `"Title / Author"` → calendar summary                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `state`                                | `JourneyState`             | enum sensor state                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `start`, `end`                         | date (**inclusive**)       | Calendar: all-day, `end` must be `journey.end + 1 day` (HA end is exclusive)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `is_open`                              | bool                       | still on the account                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `description()`                        | str                        | calendar description (see §3 rules)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `stages()`                             | `list[Stage]`              | per-stage spans for calendar option B                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `timeline`                             | `list[Step]`               | dated steps (`on`, `kind: StepKind`, `text`, `status`) for option C                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `projection`                           | `Projection \| None`       | estimated ready date (waiting requests)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `request`, `loan`                      | `Request` / `Loan` records | attributes: position, copy_counts, due_date, renewals_left, checkout_date, …                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `wait_days`, `shelf_days`, `kept_days` | int / None                 | metrics                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |

`Stage(state, start, end (inclusive), text, is_current)`.

`JourneyState`: `waiting, copy_found, in_transit, suspended, ready, checked_out,
overdue, returned, cancelled, expired, unclaimed, not_supplied, removed`.
A request the catalog still lists after it ended (cancelled requests stay ~14 days)
has the ended state (e.g. `cancelled`) while `is_open` is still True; it leaves the
`requested()` view when the catalog stops listing it.
`WAITING_STATES` (importable from `custom_components.polaris_powerpac.tracking`) =
`{waiting, copy_found, in_transit, suspended}`.

### 6.6 Projection (estimated ready date)

`Projection(estimated_date: date, days_until: int, earliest: date, latest: date,
method: ProjectionMethod)`; methods: `actual, in_transit, pending,
available_now, observed_rate, model`.

- Held → actual date. Shipped → +2 d (1–4). Copy found → +4 d (2–7). Immediately.
- Waiting in line → `None` for the first 3 days; then:
  - enough copies on shelf → `available_now`;
  - position has moved → `observed_rate` (positions/day since first seen);
  - else `model`: `(position − on shelf) ÷ checked-out copies × loan period + 5`,
    anchored to the date position last changed; slides later if passed.
- Recomputed on every `journeys()` call from persisted inputs ⇒ restarts don't
  reset it; the 3-day window counts calendar days.
- **Estimates log:** at the end of each `update()`, every open request's estimate
  (not `actual`) is appended to `Request.estimates` when its date, range or method
  changed — at most one record per day, the day's last. Each `Estimate` keeps
  `on, estimated, earliest, latest, method, position, queue_length, copies_out,
copies_available`; stored only when the list is not empty (format 1.2).

### 6.7 Metrics

`summary(tracker, today, since=None) -> Metrics` — all `int`/`float`/`date`/None:
`checked_out, overdue, requests_waiting, requests_ready, books_returned,
requests_fulfilled, requests_ended_unfilled, avg_wait_days, median_wait_days,
avg_shelf_days, avg_kept_days, median_kept_days, on_time_percent,
renewals_per_book, next_due_date, next_ready_estimate`.

`estimate_accuracy(tracker, today, window_days=180) -> EstimateAccuracy`: over
requests that became ready in the window, each one's **first** estimate made
before it was ready: `measured`, `error_days` (mean absolute), `bias_days` (mean
signed, positive = later than estimated), `within_range_percent`,
`week_out_error_days` (the estimate made ≥ 7 days before ready) and the same per
method. The _Estimate accuracy_ sensor shows `error_days`. Learning from this log
to correct the estimates is planned (phase 2).

### 6.8 Events

`Event(type: EventType, on: date, record_id: str, title: str, data: dict)`; `data`
is JSON-safe (dates as ISO strings). Types:
`checked_out, renewed, due_date_changed, due_soon, became_overdue, returned,
return_reverted, request_placed, request_status_changed, request_ready,
request_fulfilled, request_cancelled, request_expired, request_unclaimed,
request_not_supplied, request_removed`.

### 6.9 Copy breakdown

`CopyCounts(total, available, checked_out, held, in_transit, on_order,
in_processing, missing, other, labels)`, `.circulating`, `.as_dict()`,
`.summary()` → `"87 copies: 63 checked out, 11 held, 7 in transit, 6 on order"`.
Stored per waiting request as `request.copy_counts` (dict). `CopyStatus` enum:
`available, checked_out, held, in_transit, on_order, in_processing, missing, other`
("Shelving Cart" counts as available).

---

## 7. Recommended integration design

### 7.1 File layout

The blueprint's package layout applies (`docs/development/ARCHITECTURE.md`, `AGENTS.md` › Integration Structure);
this design maps onto it as follows. No `api/` package: the library is the client.

```text
custom_components/polaris_powerpac/
  __init__.py              # setup/unload/remove entry, PLATFORMS; actions registered in async_setup
  const.py, data.py        # DOMAIN, defaults, option keys; runtime data (client, coordinator, store)
  config_flow.py           # discovery shim only
  config_flow_handler/     # user, reauth, reconfigure, options; schemas/, validators/
  coordinator/             # run_check + Store + events + schedule (§7.4)
  entity/                  # base entity with device_info
  sensor/                  # summary sensors, last successful check, per-book status sensors
  todo/                    # "Checked out" and "Requested" read-only To-do lists
  calendar/                # calendar A (per book) and calendar B (per stage), trial
  service_actions/         # refresh, get_copy_status
  diagnostics.py           # redacted dump
  repairs.py               # missing ctx, repeated parse errors, a day without a successful check
  logbook.py               # describes the non-status events (§7.8)
  services.yaml, icons.json, translations/en.json, manifest.json
hacs.json                  # repository root; Marketplace/HACS distribution
```

The blueprint's example platforms (binary_sensor, button, fan, number, select, switch) and their tests are deleted.

### 7.2 manifest.json

```json
{
  "domain": "polaris_powerpac",
  "name": "Polaris PowerPAC Library",
  "codeowners": ["@apaperclip"],
  "config_flow": true,
  "documentation": "<repo url>",
  "integration_type": "service",
  "iot_class": "cloud_polling",
  "issue_tracker": "<repo url>/issues",
  "requirements": ["aiopolaris-powerpac==0.11.1"],
  "version": "0.1.0"
}
```

`version` is mandatory for custom integrations. Pin the library exactly.

### 7.3 Config flow

**User step** fields: catalog URL (any page of the catalog, or the library
homepage), library card number, PIN (`password` selector).

1. `normalize_catalog_url(url)` → `ValueError` → `invalid_url`.
2. `client = PolarisClient(url, card, pin, session=async_create_clientsession(hass))`
3. `await client.verify_catalog()` → `not_catalog` / `cannot_connect`.
4. If `client.ctx is None`: show error/warning `missing_library_code`
   ("Use a link copied from your library's catalog so it includes `ctx=`"); or
   allow continue with a description that "current requests" won't be available.
5. `await client.login()` → `invalid_auth` (show the catalog's message via
   description placeholder; it includes "attempt N of 5").
6. Store `data = {url: client.base_url + ctx, card, pin}`. The entry represents
   **one library card**; its title names the card and becomes the device name and
   entity ID prefix. Suggested title: `<name> ••<last 4 of card>`; add the library
   name when the user already has an entry for a different catalog host. Show it as
   an editable field (prefilled) so the user decides.
   - Name (**decided**): the name of the HA user running the config flow, e.g.
     `user = await self.hass.auth.async_get_user(self.context["user_id"])`
     → `user.name`. If there's no user id or name, fall back to
     `Library card ••1234`. For a family member's card the user edits the
     prefilled title. No library change needed; nothing is scraped.
   - Library name (**decided**): asked from the user. Only when another entry
     of this integration has a different catalog host (compare
     `URL(entry.data[url]).host`): show a "Library name" text field (empty,
     required in that case) and append it to the suggested title. With a
     single catalog the field isn't shown and the title stays `<name> ••<last 4>`.
     Nothing is scraped; the library doesn't need a `catalog_name`.
   - Renaming existing cards (**decided**): in that same step, also show one
     text field per existing entry from a _different_ catalog host, prefilled
     with its current title, so the user can add that card's library name
     (e.g. `Jane ••1234` → `Jane ••1234 Other Library`). On submit, for each
     changed one: `hass.config_entries.async_update_entry(other, title=new)`
     and update its device name via the device registry
     (`async_update_device(device.id, name=new)`; leave `name_by_user` alone).
     Existing entity IDs are **not** changed (automations keep working); say so
     in the field description. HA's own "Rename" on the integration page also
     works at any time; make the device name follow the entry title on setup
     (`DeviceInfo(name=entry.title)`) so a reload picks it up.
7. `unique_id` (**decided**): `sha256` hex of the card number with whitespace removed — no host or name
   (decision record `20261212-unique-id-hashed-card-number`); `_abort_if_unique_id_configured()`.

**Re-auth** (`async_step_reauth` / `reauth_confirm`): ask for PIN (and card),
validate with `login()`, refuse a different card (`wrong_account`), `async_update_reload_and_abort`.

**Reconfigure** (decided, `async_step_reconfigure`): change the catalog URL at any time, validated by one login
with the stored PIN; a different card number is refused (`wrong_account`). The PIN is not a reconfigure field
(HA's rule); a changed PIN is entered in the reauth flow once the catalog refuses the old one.

**Options flow:**

- `status_overrides` — UI as label → state pairs; offer `HoldStatus` values
  (`active, pending, in_transit, ready, inactive, …`). For this user:
  `Active → pending`. **As built:** one text field `Active=copy_found, …`; it takes the names the integration shows
  (`waiting`, `copy_found`, `in_transit`, `ready`, `suspended`, `not_picked_up`, `not_supplied`, `expired`,
  `cancelled`) or the standard Polaris names, stores the standard ones, and shows the friendly ones when reopened.
- due-soon days (default 2) → `Tracker(due_soon_days=…)`.
- overdue days before checkouts are blocked (default 0 = the library has no such rule; §3).

### 7.4 Setup, coordinator, storage

```python
# __init__.py (sketch)
async def async_setup_entry(hass, entry):
    session = async_create_clientsession(hass)
    client = PolarisClient(entry.data[CONF_URL], entry.data[CONF_CARD], entry.data[CONF_PIN],
                           session=session, status_overrides=entry.options.get("status_overrides"))
    store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    coordinator = PolarisCoordinator(hass, entry, client, store)
    await coordinator.async_load()                 # Tracker.from_dict(await store.async_load())
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_on_options_change))
    return True

async def async_unload_entry(hass, entry):
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.client.logout()   # optional, polite
    return ok

async def async_remove_entry(hass, entry):
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
```

```python
# coordinator.py (sketch) -- update_interval=None; checks run at fixed times
def schedule(self):   # call in async_setup_entry; entry.async_on_unload(the returned unsub)
    return async_track_time_change(self.hass, self._scheduled, hour=self.check_hours,
                                   minute=0, second=0)          # default [8, 12, 16]

async def _scheduled(self, _now):
    await self.async_refresh()

def _scope(self, today):
    # first successful check of the day is full; later ones only read requests
    if self.tracker.last_loans_update != today:
        return CheckScope.FULL
    return CheckScope.REQUESTS

async def _async_update_data(self):
    today = dt_util.now().date()
    scope = self._scope(today)
    if scope is CheckScope.REQUESTS and not self.tracker.open_requests:
        return self._build_data(today, None)   # nothing to watch; no requests to the catalog
    try:
        result = await run_check(self.client, self.tracker, today, scope=scope)
    except PolarisAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except PolarisError as err:
        self._record_failure(err)              # last-success sensor, Repairs after a day
        return self._build_data(today, None)  # keep serving the stored history (decided)
    await self.store.async_save(self._stored())   # right after the check (decided: a delayed save lost in a crash would re-fire events)
    for ev in result.events:
        self.hass.bus.async_fire(f"{DOMAIN}_{ev.type}", {
            "config_entry_id": self.config_entry.entry_id,
            "record_id": ev.record_id, "title": ev.title, "on": ev.on.isoformat(), **ev.data})
    return self._build_data(today, result)

def _build_data(self, today, result):
    return PolarisData(journeys=self.tracker.journeys(today),
                       checked_out=self.tracker.checked_out(today),
                       requested=self.tracker.requested(today),
                       recently_finished=self.tracker.recently_finished(today, days=30),
                       metrics=summary(self.tracker, today), result=result)
```

- Store: `PolarisPowerpacStore(hass, 1, f"{DOMAIN}.{entry_id}", minor_version=1)` (`coordinator/store.py`); the
  tracker's own `to_dict()["version"]` is 1 too. A format change raises the version and adds a step to its
  `_async_migrate_func`, behind `tests/test_storage_compat.py`.
- First refresh failing with auth → `ConfigEntryAuthFailed` triggers re-auth.
  A connection or parse failure serves the stored tracker when there is one; only a
  first setup with nothing stored raises `ConfigEntryNotReady`.
- **Failed checks (decided):** entities stay available with the last good data; the
  **Last successful check** sensor (§7.5b) shows its age; a Repairs issue appears after
  a day without a successful check and clears on the next success.
- **Schedule (decided):** `update_interval=None`; `async_track_time_change` at fixed
  times in code (8:00, 12:00, 16:00, HA local time; not an option). Honour
  `entry.pref_disable_polling`. A failed full
  check is retried at the next slot (still full, because `last_loans_update` isn't
  today). Due-soon / overdue are date-based, so the daily full check suffices.
- **On startup / reload:** if today's full check already ran (stored tracker's
  `last_loans_update == today`), don't hit the catalog: build data from the stored
  tracker (`async_config_entry_first_refresh` can call a path that skips
  `run_check`). Otherwise run the full check. Avoids a login per HA restart.
- The `refresh` action (decided) respects the same scope rule: requests-only if
  today's full check already ran.
- Journeys' dates and estimates depend on `today`: also rebuild data (no catalog
  request) just after midnight, e.g. `async_track_time_change(hour=0, minute=1)`
  → `async_set_updated_data(self._build_data(today, None))`.
- Keep one `PolarisClient` per entry for the entry's lifetime.
- **Log out after every catalog check** (decided 2026-12-12), whether it succeeded
  or failed: checks are hours apart, so the catalog session would have expired
  anyway; after `logout()` the client logs in straight away instead of being
  bounced to the login page first, and no session stays open on the library's
  server. Typical requests-only check: login (2) + requests page + logout = 4.

### 7.5 Checked out / Requested lists — two To-do list entities (RECOMMENDED, agreed)

The user wants the integration organised by **Checked out** and **Requested**,
each listing the books with status, dates and forecast dates, without many
entities. HA's `todo` platform fits: list UI, due dates, sorting, built in.

| Entity                                     | Items from                   | Item `due`                                                                                   | Item `summary`                                                                                                 | Item `description`                                                                                                                                                                     |
| ------------------------------------------ | ---------------------------- | -------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `todo.<entry>_checked_out` ("Checked out") | `tracker.checked_out(today)` | `journey.key_date` (due date)                                                                | title-first with the calendar emoji, no date (**decided**), e.g. `… · 📖 Checked out`, `… · ⚠️ Overdue 3 days` | e.g. "Checked out Dec 2 at Main Library · 10 renewals left · 1 waiting" built from `as_row()` (checkout_date, loaning_branch, renewals_left/can_renew, current_requests, days_overdue) |
| `todo.<entry>_requested` ("Requested")     | `tracker.requested(today)`   | `journey.key_date` (pick-up-by when ready, else estimated ready; None during the first week) | title-first with the calendar emoji, no date (**decided**), e.g. `… · ⏳ Waiting #3 of 9`, `… · 📬 Ready`      | `journey.description()` (already the simplified waiting / ready text)                                                                                                                  |

- `uid = journey.id`; `status = TodoItemStatus.NEEDS_ACTION` for open items.
- **Decided:** show `tracker.recently_finished(today, days=30)` as
  `TodoItemStatus.COMPLETED` items (returned books in Checked out; cancelled /
  expired / fulfilled requests in Requested) — a free "recently finished" section.
- **Read-only**: `_attr_supported_features = TodoListEntityFeature(0)` (no create /
  update / delete), so users can't edit or tick items. (Check current HA
  `TodoListEntityFeature` flags; `SET_DUE_DATE_ON_ITEM` / `SET_DESCRIPTION_ON_ITEM`
  only matter for editing.)
- `todo_items` is a property recomputed from coordinator data on each update.
- Due dates are `date` objects (all-day).

Sketch:

```python
class BooksTodoList(PolarisEntity, TodoListEntity):
    _attr_supported_features = TodoListEntityFeature(0)

    def __init__(self, coordinator, kind: str):   # "checked_out" | "requested"
        super().__init__(coordinator)
        self._kind = kind
        self._attr_translation_key = kind
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{kind}"

    @property
    def todo_items(self) -> list[TodoItem]:
        data = self.coordinator.data
        journeys = data.checked_out if self._kind == "checked_out" else data.requested
        items = [TodoItem(uid=j.id, summary=_summary(j), due=j.key_date,
                          description=_description(j, self._kind),
                          status=TodoItemStatus.NEEDS_ACTION) for j in journeys]
        items += [TodoItem(uid=j.id, summary=j.summary, due=j.end, description=...,
                           status=TodoItemStatus.COMPLETED)
                  for j in data.recently_finished if _belongs(j, self._kind)]
        return items
```

where the coordinator's data includes
`checked_out=tracker.checked_out(today)`, `requested=tracker.requested(today)`,
`recently_finished=tracker.recently_finished(today, days=N)`.

**Complement — tables in Markdown cards (revised):** each count sensor lists the
status sensors of the books it counts in an `entity_id` attribute, so its number
always equals the length of that list, and each book sensor carries the book's
details (§7.5b). There is **no** separate `requested` sensor; the full Requested
view is the To-do list. Dashboard:

```jinja
| Book | Status | Estimated ready |
|---|---|---|
{% for b in expand(state_attr('sensor.<entry>_requests_waiting', 'entity_id')) -%}
| {{ b.name }} | {{ states(b.entity_id) }} | {{ b.attributes.estimated_ready or 'estimating…' }} |
{% endfor %}
```

### 7.5b Other entities

**`<entry>` in entity IDs** = the slug of the config entry's title, i.e. the
library card. With `has_entity_name=True` HA builds `<platform>.<device name>_<entity name>`,
and the device is named after the entry, so a card titled "Jane's card" gives
`sensor.jane_s_card_requests_waiting`, `todo.jane_s_card_checked_out`. Users can rename
entity IDs; `unique_id` uses the hidden `entry_id` and never changes.

Use `has_entity_name=True`, `translation_key`, `unique_id=f"{entry_id}_{key}"`,
one device per config entry (= per library card):
`DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=<entry title>,
manufacturer="Clarivate", model="Polaris PowerPAC", entry_type=DeviceEntryType.SERVICE,
configuration_url=<catalog base url>)`.

**Summary sensors (recommended)** from `summary()`:

| Key                     | Value                                                                                                                               | Device class / unit / state class                                                                    |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `checked_out`           | int; `entity_id` = status sensors of `checked_out(today)` (incl. overdue)                                                           | – / – / measurement                                                                                  |
| `overdue`               | int; `entity_id` = status sensors of those with `state == overdue`                                                                  | measurement                                                                                          |
| `requests_waiting`      | int; `entity_id` = status sensors of `requested(today)` with `state in WAITING_STATES` (waiting, copy found, in transit, suspended) | measurement                                                                                          |
| `requests_ready`        | int; `entity_id` = status sensors of `requested(today)` with `state == ready`                                                       | measurement                                                                                          |
| `next_due_date`         | date: earliest due date **not yet passed** (overdue books are under `overdue`); `entity_id` = the books due then                    | `date` (attributes: title, can_renew, renewals_left of the first)                                    |
| `next_ready_estimate`   | date; `entity_id` = the waiting requests expected then                                                                              | `date` (attributes: title, position, method, earliest, latest, copy counts)                          |
| `avg_wait_days`         | float                                                                                                                               | `duration`, `d`, measurement                                                                         |
| `avg_kept_days`         | float                                                                                                                               | `duration`, `d`, measurement                                                                         |
| `on_time_percent`       | float                                                                                                                               | `%`, measurement                                                                                     |
| `estimate_error_days`   | float: mean absolute error of each request's first estimate, requests ready in the last 180 days (`estimate_accuracy()`, §6.7)      | `duration`, `d`, measurement (attributes: measured, bias, within range %, week-out error, by method) |
| `books_returned`        | int                                                                                                                                 | `total_increasing` (careful if prune lowers it → prefer `measurement`)                               |
| `last_successful_check` | datetime of the last check that loaded (**decided**); attributes: `scope` (full / requests), `last_full_check`                      | `timestamp`, `EntityCategory.DIAGNOSTIC`                                                             |

Rule for the four `entity_id` lists: **the sensor's state must equal their
length** (tested). They keep the order of `checked_out()` / `requested()`, and
are rewritten when a book sensor is added to or removed from the entity registry.
Every counted book is active, so it always has a status sensor. Ended-but-still-listed
requests (e.g. cancelled, kept ~14 days) are in no count sensor; they appear only
in the Requested To-do list.

**Checkouts blocked (decided, only while the option is above 0):** `binary_sensor.<entry>_checkouts_blocked`
(`problem`; on while a book on loan is overdue by the limit or more; `entity_id` = the blocking books' status
sensors, `blocked_since`) and `sensor.<entry>_checkouts_blocked_from` (`date`; the earliest due date + limit of
the books on loan; `title`). Shared calculation in `utils/blocking.py`; crossing the limit is date-based, so the
midnight rebuild turns the sensor on without a check.

**Per-book entities (decided: one status sensor per book, no estimate sensor):**

- Status: `SensorDeviceClass.ENUM`, `options=[s.value for s in JourneyState]`,
  state `journey.state`, `unique_id=f"{entry_id}_{journey.id}_status"`.
  Its state changes give the per-book history graph and the logbook's status
  entries (§7.8). Name = book title; the translated states carry the status emoji.
- Attributes (revised): the book's facts as dates, never countdowns, always all
  present (None when not applicable): author, checkout_date, due_date,
  renewals_left, can_renew, loaning_branch, placed_date, position, queue_length,
  pickup_location, estimated_ready /_earliest / _latest, copies_on_shelf,
  copies_checked_out, ready_on, pickup_by, returned_on, `owning_library`, and `blocks_checkouts_on`
  (due date + the blocking limit; None when the option is off or the book is not on loan). Plus, left out of the
  recorder: `timeline` (every step: on, kind, status, text) and `estimate_history` (the request's logged estimates).
- Picture: the catalog's cover, served through Home Assistant at `/api/polaris_powerpac/cover/<entry>/<book>` with a
  per-setup token (`utils/covers.py`): fetched once, the 64 most recent kept in memory, Syndetics in its large size,
  a blank stand-in or 404 means no picture.
- No estimated-ready sensor (decided); the estimate is in the To-do list,
  calendar and the book's own status sensor.
- Create for open journeys; when a journey finishes, remove the entity from the
  registry at the **next day's** check (decided), so the final change
  ("Returned", "Cancelled", ...) is recorded first. History graph only covers
  recorder retention (10 days default); the calendar keeps the full timeline.
- Use `async_add_entities` dynamically from a coordinator listener when new
  journeys appear.

Keep attributes small (recorder skips attributes > 16 KB). Never put whole
timelines or all journeys into one entity's attributes.

### 7.6 Calendar

**Decided (trial): two `CalendarEntity`s per card**, "Books" (A) and "Book stages" (B), so the user
can compare them; one is dropped before 1.0. Implement `event` (current/next) and
`async_get_events(hass, start, end)` from `coordinator.data.journeys` (served from
the Store-backed tracker, so not limited by recorder retention).

- **A:** one `CalendarEvent` per journey:
  `start=j.start`, `end=j.end + timedelta(days=1)`, `summary=j.summary`,
  `description=j.description()`, `uid=j.id`, `location=pickup/loaning branch`.
- **B:** one per `j.stages()` item, summary from the title rules below, `description=stage.text`, `uid=f"{j.id}_{i}"`.
- **C:** A plus one-day events from `j.timeline` (`step.text`). Not chosen.

**Titles (decided):** **book title first, then the status** (revised 2026-12-12, was status first), emoji per
status, dates included, no author (author stays in the description). Day counts and "due tomorrow" count from today, so they change daily (midnight rebuild):

| State                                   | Emoji | Example                                                                                                                                                              |
| --------------------------------------- | ----- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| waiting                                 | ⏳    | `Project Hail Mary · ⏳ Waiting #3 of 9, ready ~Dec 20` (no estimate in the first 3 days)                                                                            |
| copy_found                              | 🔍    | `… · 🔍 Copy found, ready ~Dec 14`                                                                                                                                   |
| in_transit                              | 🚚    | `… · 🚚 In transit, ready ~Dec 12`                                                                                                                                   |
| suspended                               | ⏸️    | `… · ⏸️ Suspended`                                                                                                                                                   |
| ready                                   | 📬    | `… · 📬 Ready, pick up by Dec 2`                                                                                                                                     |
| checked_out                             | 📖    | `… · 📖 Due Dec 20`                                                                                                                                                  |
| checked_out, due within `due_soon_days` | ⏰    | `… · ⏰ Due tomorrow`                                                                                                                                                |
| overdue                                 | ⚠️    | `… · ⚠️ Overdue 3 days`; with the blocking option on: `… · ⚠️ Overdue 25 days, blocks checkouts Jan 30`, then `… · ⛔ Overdue 31 days, checkouts blocked` (proposed) |
| returned                                | ✅    | `… · ✅ Returned Dec 18`                                                                                                                                             |
| unclaimed                               | 📭    | `… · 📭 Not picked up`                                                                                                                                               |
| expired                                 | ⌛    | `… · ⌛ Expired`                                                                                                                                                     |
| cancelled                               | ❌    | `… · ❌ Cancelled`                                                                                                                                                   |
| not_supplied                            | 🚫    | `… · 🚫 Not supplied`                                                                                                                                                |
| removed                                 | ❔    | `… · ❔ Removed`                                                                                                                                                     |

- Build titles in the integration from translation strings (library gives state,
  position, pickup_by, due_date, days_overdue, estimated_ready). The To-do items use
  the same emoji, title first, without the date (decided, §7.5).
- With **B**, each past stage keeps its own emoji (⏳ → 🚚 → 📬 → 📖), so the
  calendar reads as a colour-coded history; the current stage runs to the key date
  and gets the current details; a finished loan's last stage can read
  `✅ Returned Dec 18`. Due soon isn't a stage: the current 📖 stage switches to ⏰.
  A past waiting stage is summarised as `… · ⏳ Waited 9 days` (decided); a past
  overdue stage keeps its final count.
- The calendar is computed on every request from the stored tracker, not stored as
  events, so changed due dates and moving estimates need no edits. Copying entries to a
  Local or Google calendar by automation can only create (never edit or delete), so
  only one-off facts are worth copying, never estimates.
- HA has **no per-event colours** (colour is per calendar entity). Per-status
  calendars (one entity per status group) were discussed as a later option;
  emoji were preferred.

All-day events: `date` objects; HA end date is **exclusive**.

**As built (2026-12-12):** `calendar/books.py`, titles in `utils/titles.py` (shared with the To-do lists).
Calendar A titles a whole journey with `headline()`: the current status, or the outcome once finished
(`✅ Returned Jan 5, 3 days late`). Calendar B uses `stages()`: the library's stages, a past checked-out stage
split at the due date so overdue days get their own `⚠️ Overdue N days` entry, a past waiting stage as
`⏳ Waited N days`, and the last stage of a finished journey carrying the outcome. Titles are English only (no HA
translation category fits composed titles). HA 2026.12 lets a calendar set an initial colour
(`CalendarEntityDescription.initial_color`); both calendars leave it to the user.

### 7.7 Actions (services)

Register in `async_setup` (not per entry), with `SupportsResponse.ONLY`:

- `polaris_powerpac.get_copy_status` — fields: `config_entry_id`, `bib_id`
  (or pick a book on the account). Returns
  `{"title", "author", "isbn", "copies": CopyCounts.as_dict(), "labels", "branches": [...],
"current_requests"}` via `client.get_copy_status(bib_id)`. Public; 2 requests.
- `polaris_powerpac.refresh_data` (decided), shown as "Check library now": request a
  check now (requests-only if today's full check already ran; rate-limit). Also the
  way to check at custom times (fixed schedule, §7.4).

Not implemented in the library (don't add without asking): renew, cancel hold,
place hold.

### 7.8 Events (bus)

`polaris_powerpac_<EventType>` with `config_entry_id`, `record_id`, `title`,
`on`, plus `Event.data`. Document them for automations
("notify when `polaris_powerpac_request_ready`").

- **Automations use the bus events**; the logbook is only readable history and
  triggers nothing. The integration must **not** send notifications itself (HA
  rule). **Blueprints: not now (decided)** — get the integration working, then revisit
  ("notify when a library book is ready", "…is due in 2 days", "…overdue"). Until then,
  example automations in `docs/user/EXAMPLES.md`.

**Logbook (decided).** The per-book status sensor already logs every status change
(copy found, in transit, ready, checked out, overdue, returned, cancelled,
expired, not picked up). To avoid duplicates, `logbook.py`
(`async_describe_events`) describes **only events that aren't status changes**:

| Event              | Logbook text (example)                                                                        |
| ------------------ | --------------------------------------------------------------------------------------------- |
| `request_placed`   | 📚 "Project Hail Mary was requested (position 12 of 40)" (the sensor's creation isn't logged) |
| `renewed`          | 🔁 "…renewed, now due Jan 10"                                                                 |
| `due_date_changed` | 📅 "…due date changed to Jan 3"                                                               |
| `due_soon`         | ⏰ "…due in 2 days (Dec 20)" (fired once per loan by the daily full check)                    |
| `return_reverted`  | ↩️ "…shows as checked out again"                                                              |

- Not logged: queue position changes (daily noise; visible in calendar, To-do
  and sensor).
- Remove a finished book's status sensor at the **next day's** check, not at once,
  so its final change ("changed to Returned") is recorded first.

### 7.9 Diagnostics

`async_get_config_entry_diagnostics`: entry data/options redacted
(`async_redact_data` on card, PIN, URL), `tracker.to_dict()` (titles are the
user's reading list — acceptable for diagnostics but mention it), last
`CheckResult` warnings, library version.

### 7.10 Repairs (decided)

Issue when `client.ctx is None` ("Current requests unavailable — use a catalog
link with ctx"). Issue when repeated `PolarisParseError` (layout change).

---

## 8. HA best-practice checklist

- [ ] All I/O async; library parses in a thread already; no blocking calls in
      the loop (`Store`, not raw file I/O).
- [ ] `entry.runtime_data` for per-entry objects (not `hass.data`).
- [ ] `async_create_clientsession(hass)` per entry.
- [ ] `DataUpdateCoordinator`; entities are `CoordinatorEntity`; no per-entity polling.
- [ ] `ConfigEntryAuthFailed` → re-auth flow; never loop on bad credentials.
- [ ] `has_entity_name`, `translation_key`, `unique_id`, device per entry.
- [ ] Enum sensors declare `options`; date sensors return `date`; durations
      `UnitOfTime.DAYS`.
- [ ] Credentials only in `entry.data`; redacted in diagnostics and never logged.
- [ ] Store: versioned, keyed by entry id, removed in `async_remove_entry`.
- [ ] Actions registered in `async_setup`, with schemas and `services.yaml`/translations.
- [ ] `strings.json` for config/options/reauth/errors/entities/services.
- [ ] Unload cleans up (platforms, listeners, optional `logout()`).
- [ ] Tests with `pytest-homeassistant-custom-component`.

---

## 9. Testing the integration

### 9.0 Library quality gates (already in place; keep them green)

`uv run pytest` (95% coverage gate, currently 100% incl. branches, random test order),
`uv run mypy` (strict, run **inside the project env** so bs4 types are real; `uvx mypy`
treats bs4 as `Any` and hides errors), `uv run ruff check src tests`.
HA quality-scale rules that concern the library and how they are tested:

| Rule                                | Where                                                                                                                                            |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| async-dependency (no blocking I/O)  | `tests/test_quality.py` (AST scan, coroutine checks), `test_e2e.py::test_parsing_runs_in_a_worker_thread_by_default`                             |
| inject-websession                   | `test_e2e.py::test_injected_session_is_used_and_never_closed`                                                                                    |
| strict-typing                       | `py.typed`, `mypy` strict config in `pyproject.toml`                                                                                             |
| dependency-transparency             | public repo + CI-built releases to PyPI via trusted publishing (`.github/workflows/publish.yml`); done once the first release is published (§11) |
| stable errors for flows/coordinator | `test_quality.py::test_error_types_are_distinct_so_ha_can_map_them`                                                                              |
| no secrets in logs/state            | `test_e2e.py::test_secrets_never_appear_in_logs_or_errors`, `test_quality.py`                                                                    |
| state compatibility across versions | `tests/test_tracker_edges.py` (unknown/missing fields)                                                                                           |

`tests/fake_catalog.py` is a reusable fake PowerPAC site (aiohttp) if the integration
wants end-to-end tests against the real `PolarisClient`; for unit tests prefer
mocking `PolarisClient` / `run_check`.

### 9.1 Integration tests

- Mock `PolarisClient` (or patch `run_check`) — don't hit the network in tests.
  Reuse the anonymised pages and fake catalog in `tests/tracking/` (`fake_catalog.py`, `fixtures/`)
  or build `Account`/`Checkout`/`Hold`/`TitleInfo` objects directly
  (see `tests/tracking/test_check.py` `StubClient`, `tests/tracking/test_tracker.py`).
- Config flow tests: success, invalid_url, not_catalog, cannot_connect,
  invalid_auth (no retry), missing ctx, duplicate unique_id, reauth; title
  prefill from the HA user (and fallback with no user); second catalog asks for
  a library name and renames existing entries + devices without changing
  entity IDs; same catalog doesn't ask.
- Coordinator: auth error → re-auth; connection/parse error → UpdateFailed and
  tracker unchanged; events fired; Store saved.
- Schedule: first check of the day full, later ones `CheckScope.REQUESTS`; failed
  full check → next slot is full again; no catalog request when there are no open
  requests or when today's full check already ran before a restart; midnight
  rebuild without requests. Use `freezer`/`async_fire_time_changed`.
- Calendar: inclusive→exclusive end conversion; option B stages.
- To-do lists: items/order/due dates from `checked_out()` / `requested()`;
  read-only (no supported features); completed items from `recently_finished()`.
- Real-account testing is done **by the user** in a throwaway HA or container;
  the agent never uses the credentials.

---

## 9b. Future considerations (revisit with real data)

### "Expected available soon" logbook entry / event (parked by the user)

Idea: a one-time entry when a request still **waiting in line** is projected to be
ready within ~3 days. Parked until there's experience of how the projections
compare with when books actually become ready. Notes from the discussion:

- Queue-based estimates include ~5 days library handling (`turnaround_days`), so
  a book still in line is rarely estimated within 3 days: copies on the shelf
  → today + ~5; observed rate → ≥ 6 days; the model e.g. position 2, 10 copies
  out, 21-day loans → ~9 days. The last days are covered by the **copy found**
  (≈ +4 d) and **in transit** (≈ +2 d) status changes, which are logged already.
- Options considered: (A) threshold 7 days; (B) **"next in line"** when the
  position becomes 1 (a fact, not an estimate); (C) both, each once per
  request; (D) keep 3 days (would rarely fire).
- If added: a library event `ready_soon` (once per request, only while the status
  is waiting in line, `Tracker(ready_soon_days=…)`, a stored `ready_soon_on` so it
  never repeats, also from requests-only checks) plus a logbook description.
  A draft existed and was reverted, not released.
- To evaluate: compare what was estimated with the actual `ready_on`. The
  tracker stores `ready_on` and the estimate's _inputs_ (positions and dates,
  copy counts) but **not past estimates** — they are recalculated on every call.
  So record snapshots first: e.g. the integration appends `(date, request id,
estimated_ready, method, position)` once a day for waiting requests (small;
  a Store or the diagnostics download), or the library gains an estimate history
  per request. After a few months, compare error per method and days-ahead.

## 10. Known limitations / risks

- Only tested against one library's catalog (Polaris 8.1). Parsers use
  header names and labels; other PowerPAC sites may need tweaks.
- Long lists might paginate (untested); parser refuses paged pages (check fails
  rather than recording false returns).
- "Returned" date is accurate to the check interval; returned vs. lost vs.
  claimed-returned isn't distinguishable.
- Status changes between checks are collapsed (e.g. found→shipped→held in a day).
- Estimates are estimates; `copy_counts` only fetched for holds still in line.
- E-content (OverDrive/Libby) not supported.

---

## 11. Releasing a new library version

Done for 0.10.0 and 0.11.0. For later versions:

1. Publish `aiopolaris-powerpac` to PyPI: bump `version` in `pyproject.toml` first (the
   publish workflow refuses a tag that doesn't match), then a GitHub release `v<version>` triggers
   `.github/workflows/publish.yml` (CI, tag/version check, build, PyPI trusted
   publishing). Steps in the README's "Releasing". Package name
   `aiopolaris-powerpac`, import `aiopolaris_powerpac`.
2. Pin `requirements: ["aiopolaris-powerpac==<version>"]` in `manifest.json` **and**
   `requirements.txt` (kept in sync; `blueprint-tooling`).
3. Before publishing, try it in the dev container: the library working copy is installed editable into Home
   Assistant's environment ([`LIBRARY_WORKSPACE.md`](LIBRARY_WORKSPACE.md)), so the integration runs it as is. CI
   keeps testing the pinned release.

---

## 12. Glossary

| Term            | Meaning                                                      |
| --------------- | ------------------------------------------------------------ |
| PowerPAC        | Polaris's public catalog / patron website                    |
| ctx             | catalog context `org.lang.x.x.x`; selects the member library |
| bib / cn        | title record number (`cn=` in links)                         |
| RecID / item_id | a physical copy's record id                                  |
| ReqID / hold_id | a request's id                                               |
| Journey         | one book's lifecycle: request → loan → return                |
| Stage           | a span of a journey in one state                             |
| Step            | a dated event in a journey's timeline                        |
| Projection      | estimated ready date for a request                           |
| Check           | one poll of the account (`run_check`)                        |
