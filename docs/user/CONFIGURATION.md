# Configuration Reference

Everything you can set for a library card, and how the card's data is kept current.

## Setup

| Field               | Required  | Description                                                                    |
| ------------------- | --------- | ------------------------------------------------------------------------------ |
| Catalog address     | Yes       | Any page of your library's Polaris PowerPAC catalog, or the library's homepage |
| Library card number | Yes       | The number on your card; spaces are ignored                                    |
| PIN                 | Yes       | Stored encrypted; never written to the log                                     |
| Name                | Yes       | Prefilled with your name and the card's last four digits                       |
| Library name        | Sometimes | Asked only when another card comes from a different catalog                    |

A card can be added once; adding it again ends with "already added".

## Options

Select **Configure** on the card's entry.

| Option                                    | Default | Description                                                                                   |
| ----------------------------------------- | ------- | --------------------------------------------------------------------------------------------- |
| Status label meanings                     | empty   | `Label=status` pairs for request statuses your library renamed                                |
| Due soon                                  | 2 days  | Days before the due date a book counts as due soon (`⏰` titles, the `due_soon` event)        |
| Overdue days before checkouts are blocked | 0       | Days overdue after which your library blocks checkouts; 0 means your library has no such rule |

### Status label meanings

Libraries can rename the request status labels Polaris shows. Most renames are recognised — "Shipped" means in
transit, for example — but a library that uses a standard label for a _different_ status needs telling. A common case
is **Active** for "a copy was found", where standard Polaris uses Active for "waiting in line":

```text
Active=copy_found
```

| Status name     | Standard Polaris name | Shows as            | Labels recognised automatically                                   |
| --------------- | --------------------- | ------------------- | ----------------------------------------------------------------- |
| `waiting`       | `active`              | ⏳ Waiting          | Requested, Active                                                 |
| `copy_found`    | `pending`             | 🔍 Copy found       | Pending, Located                                                  |
| `in_transit`    | `in_transit`          | 🚚 In transit       | Shipped, In transit, In-transit, anything with "transit"          |
| `ready`         | `ready`               | 📬 Ready for pickup | Held, Ready for pickup, anything with "ready", "held" or "pickup" |
| `suspended`     | `inactive`            | ⏸️ Suspended        | Inactive, Suspended                                               |
| `not_picked_up` | `unclaimed`           | 📭 Not picked up    | Unclaimed                                                         |
| `not_supplied`  | `not_supplied`        | 🚫 Not supplied     | Not supplied                                                      |
| `expired`       | `expired`             | ⌛ Expired          | Expired                                                           |
| `cancelled`     | `cancelled`           | ❌ Cancelled        | Cancelled, Canceled                                               |

Either name works in the option. Labels are matched whole and without regard to case; a date the catalog adds ("Active
(as of 12/11/2026)") is ignored. The change applies at the next check.

### Checkouts blocked

Set this when your library stops a card from checking out once a book is overdue by a number of days. The catalog does
not show the block, so the integration calculates it from the due dates. While it is set, the card gets a
**Checkouts blocked** problem sensor and a **Checkouts blocked from** date sensor, and each book sensor shows the day it
would block checkouts. Setting it back to 0 removes the two sensors.

## Reconfigure

**Reconfigure** in the card's ⋮ menu changes the catalog address, for example when the library moves its catalog. It
logs in once with the stored PIN. The card number cannot change: a different card is a new entry.

## A changed PIN

When the library refuses the stored PIN, the checks stop and Home Assistant shows **Authentication expired** for the
card. Select it and enter the new PIN.

## Checks

| Time                | Reads                                                        |
| ------------------- | ------------------------------------------------------------ |
| 8:00                | Everything                                                   |
| 12:00, 16:00        | The requests page only; skipped while no request is open     |
| Just after midnight | Nothing; dates, day counts and estimates move to the new day |

The times follow Home Assistant's time zone and cannot be changed. For other times, turn off **Enable polling for
changes** in the entry's system options and call `polaris_powerpac.refresh_data` from an automation.

A check that fails keeps everything as it was at the last successful check; the next scheduled check tries again.

## Actions

### `polaris_powerpac.refresh_data` (Check library now)

| Field             | Description      |
| ----------------- | ---------------- |
| `config_entry_id` | The library card |

Checks now with the same rule as the schedule. A call within 5 minutes of the last check does not contact the catalog.
Returns `checked` (whether the catalog was asked), `success`, `scope` (`full` or `requests`) and `last_success`.

### `polaris_powerpac.get_copy_status` (Get copy status)

| Field             | Description                                                   |
| ----------------- | ------------------------------------------------------------- |
| `config_entry_id` | The library card whose catalog to ask                         |
| `bib_id`          | The title's catalog record number, shown on the book's sensor |

Returns the title, author, ISBNs, copies owned and available, current requests, copy counts by status, a summary such
as `87 copies: 63 checked out, 11 held, 7 in transit, 6 on order`, and availability per branch.

## Diagnostics

**Download diagnostics** in the card's ⋮ menu shows the state of the checks and the card's stored history. The card
number, PIN, catalog address and your name are removed; the history still lists your books, so review it before
sharing.

## Removing a card

Deleting the entry deletes the card's stored history and its notices.
