<!-- ha-marketplace:exclude-start -->

# Polaris PowerPAC Library

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

![Project Maintenance][maintenance-shield]
[![Checks][checks-shield]][checks]

<!-- ha-marketplace:exclude-end -->

## ✨ Features

Track your library checkouts, requests and due dates from a Polaris PowerPAC catalog — the online catalog many
public libraries run (web addresses like `…/polaris/…aspx`).

- **Checked out and Requested lists**: two To-do lists with one item per book, due on its due date, its pick-up-by
  date, or its estimated ready date.
- **Calendars**: every book's journey from request to return, as one entry per book (**Books**) or one entry per
  stage (**Book stages**).
- **A sensor per book** with its status (`⏳ Waiting`, `📬 Ready for pickup`, `📖 Checked out`, …), its dates (due
  date, renewals left, position in line, estimated ready date, pick-up-by date), its cover as its picture, and its
  whole journey with the catalog's dates.
- **Summary sensors**: books checked out, overdue, waiting and ready for pickup, the next due date and the next
  estimated ready date with the books they belong to, and how long requests usually take.
- **A books dashboard view** with one line of YAML: what needs you, every book on loan and on the way as rows, tiles
  or a shelf of covers, a book's cover and journey, and what is coming up, using only Home Assistant's own cards; each
  part is also a card of its own to place anywhere — see [the books view](docs/user/EXAMPLES.md#the-books-view).
- **Estimated ready dates** for requests, from how fast your place in line moves, and how accurate they turned out.
- **Checkouts blocked warning** for libraries that block a card once a book is overdue for a set number of days.
- **Events and logbook entries** for automations: a request became ready, a book was renewed, a book is due soon.
- **Gentle on the library's website**: three checks a day, one page at a time, never retried after a refused login.

<details>
<summary><strong>Setup and maintenance features</strong></summary>

- **One entry per library card**, named after you and the card's last digits; cards from different libraries get the
  library's name.
- **Repairs** tell you when checks fail for a day, when the catalog's pages can no longer be read, or when the catalog
  address lacks the library code.
- **Diagnostics** with the card number, PIN and your name removed.
- Works from its stored history when the catalog is down; nothing disappears over a failed check.

</details>

**This integration will set up the following platforms.**

| Platform        | Description                                                                                |
| --------------- | ------------------------------------------------------------------------------------------ |
| `todo`          | Checked out, Requested                                                                     |
| `calendar`      | Books (one entry per book), Book stages (one entry per stage)                              |
| `sensor`        | Summary sensors, one status sensor per book, last successful check, checkouts blocked from |
| `binary_sensor` | Checkouts blocked (only when your library blocks overdue cards)                            |

## 🚀 Quick Start

**Needs** Home Assistant 2026.12 or newer.

<!-- ha-marketplace:exclude-start -->

### Install the Integration

Home Assistant 2026.12 and newer have the Marketplace built in (**Settings** → **Marketplace**). In the Marketplace,
open this repository and select **Download**. It loads right away, without a restart.

Click the button below to open this repository in the Marketplace:

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=apaperclip&repository=polaris_powerpac_library&category=integration)

An installation made through HACS earlier carries over to the Marketplace on its own.

> [!NOTE]
> The My Home Assistant redirect will first take you to a landing page. Click the button there to open your Home Assistant instance.

<details>
<summary><strong>Manual Installation (Advanced)</strong></summary>

If you prefer not to use the Marketplace:

1. Download `polaris_powerpac.zip` from the [latest release][releases]
2. Unpack it into a new folder `custom_components/polaris_powerpac/` in your Home Assistant configuration directory; its files are at the root of the archive
3. Restart Home Assistant

</details>
<!-- ha-marketplace:exclude-end -->

### Add Your Library Card

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=polaris_powerpac)

Or go to **Settings** → **Devices & services** → **Add integration** and search for **Polaris PowerPAC Library**.

1. **Catalog address**: open your library's online catalog from the library's website and copy the address of any
   catalog page. It should contain `ctx=` — that part tells the catalog which library you belong to.
2. **Library card number** and **PIN**: the integration logs in once to check them.
3. **Name**: prefilled with your name and the card's last four digits; it starts the card's entity IDs.

> [!WARNING]
> The catalog locks a card for 5 minutes after 5 wrong PINs. The integration never retries a refused PIN by itself.

Add each family member's card the same way; every card is its own entry.

### Adjust Settings (Optional)

Select **Configure** on the card's entry:

| Option                                    | Default | What it does                                                                                                                       |
| ----------------------------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Status label meanings                     | empty   | Only if your library uses a request status label differently, e.g. `Active=copy_found` — see [Request statuses](#request-statuses) |
| Due soon                                  | 2 days  | How many days before the due date a book counts as due soon                                                                        |
| Overdue days before checkouts are blocked | 0 (off) | If your library blocks checkouts once a book is this many days overdue, enter the number (for example 30)                          |

## When the catalog is checked

| Time (Home Assistant's time zone) | What is read                                                                  |
| --------------------------------- | ----------------------------------------------------------------------------- |
| 8:00                              | Everything: checked out books, requests, copy counts                          |
| 12:00 and 16:00                   | Only the requests page, for books that became ready; skipped with no requests |
| Just after midnight               | Nothing — dates, day counts and estimates move on to the new day              |

The first successful check of a day reads everything, so a failed 8:00 check is repeated in full at 12:00. Each check
logs in, reads its pages one at a time and logs out. To check at other times, turn off **Enable polling for changes**
in the entry's system options and call **Check library now** from an automation.

## Request statuses

The catalog's Requests page shows a status label for each request. The integration reads it as one of these:

| Shows in Home Assistant | Status name (for the option) | Standard Polaris name | Meaning                                      | Labels recognised automatically                                   |
| ----------------------- | ---------------------------- | --------------------- | -------------------------------------------- | ----------------------------------------------------------------- |
| ⏳ Waiting              | `waiting`                    | `active`              | Your request is in line                      | Requested, Active                                                 |
| 🔍 Copy found           | `copy_found`                 | `pending`             | A copy was found and is being pulled for you | Pending, Located                                                  |
| 🚚 In transit           | `in_transit`                 | `in_transit`          | On its way to your pickup location           | Shipped, In transit, In-transit, anything with "transit"          |
| 📬 Ready for pickup     | `ready`                      | `ready`               | Held for you to pick up                      | Held, Ready for pickup, anything with "ready", "held" or "pickup" |
| ⏸️ Suspended            | `suspended`                  | `inactive`            | You paused the request and keep your place   | Inactive, Suspended                                               |
| 📭 Not picked up        | `not_picked_up`              | `unclaimed`           | It was held but not collected in time        | Unclaimed                                                         |
| 🚫 Not supplied         | `not_supplied`               | `not_supplied`        | No copy could be found                       | Not supplied                                                      |
| ⌛ Expired              | `expired`                    | `expired`             | No copy was found before the request expired | Expired                                                           |
| ❌ Cancelled            | `cancelled`                  | `cancelled`           | The request was cancelled                    | Cancelled, Canceled                                               |

**When you need the option:** libraries can rename these labels. Most renames are still recognised — "Shipped" is in
transit, for example. But a library that uses a standard label for a _different_ status needs telling. A common case:
a library shows **Active** for "a copy was found" and **Requested** for "waiting in line", while standard Polaris uses
Active for waiting. The catalog's Requests page usually explains each label; if one of yours means something else than
the table says, add it to **Status label meanings** in the card's options:

```text
Active=copy_found
```

Use the status names from the table (`copy_found`, `suspended`, …) or the standard Polaris names (`pending`,
`inactive`, …). Several pairs are separated by commas. A label the library does not recognise at all counts as
waiting.

## Available Entities

Entity IDs start with the card's name, for example `sensor.jane_1234_requests_waiting`.

### To-do lists

- **Checked out**: books you have, soonest due first, titled like `Title · ⚠️ Overdue 3 days` or
  `Title · ⏰ Due tomorrow`. Returned books stay as completed items for 30 days.
- **Requested**: your requests, ready ones first, titled like `Title · 📬 Ready` or `Title · ⏳ Waiting #3 of 9`.

The lists are read-only: books change in the catalog, not in Home Assistant.

### Calendars

- **Books**: one entry per book from the day you requested it to the day it is due or returned, titled with where it
  is now: `Title · ⏳ Waiting #3 of 9, ready ~Dec 20`, `Title · 📖 Due Jan 2`, `Title · ✅ Returned Jan 5, 3 days late`.
- **Book stages**: one entry per status, so past stages show the book's history:
  `Title · ⏳ Waited 8 days` → `Title · 🚚 In transit` → `Title · 📬 Ready` → `Title · 📖 Due Jan 2`. A book returned
  late gets its overdue days as a stage of their own. Moving up in line updates the current entry; it does not start a
  new one.

The current entry's description shows the latest details: position in line, copies on the shelf and checked out, and
the estimated ready date. Both calendars are built from the stored history whenever they are shown, so renewals and
moving estimates need nothing to be edited. They are offered side by side while their styles are compared; one may be
removed before version 1.0.

### Sensors

| Sensor                    | Shows                                                                                                                                                                                           |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Checked out               | Books you have; **Books** lists their status sensors                                                                                                                                            |
| Overdue                   | Books past their due date                                                                                                                                                                       |
| Requests waiting          | Requests still in line, found, or on their way                                                                                                                                                  |
| Ready for pickup          | Requests waiting for you at the library                                                                                                                                                         |
| Next due date             | The earliest due date not yet passed (overdue books count under Overdue); **Books** lists the books due then, with the first one's title and renewals left                                      |
| Next estimated ready date | When the next request should be ready; **Books** lists the requests expected then, with the first one's estimate details                                                                        |
| Average wait              | How long your requests take to become ready                                                                                                                                                     |
| Average time kept         | How long you keep a book                                                                                                                                                                        |
| Returned on time          | Share of books returned by their due date                                                                                                                                                       |
| Estimate accuracy         | How many days the first estimated ready date was off, on average, over requests ready in the last 180 days; with the share ready within the estimated range and the figures per estimate method |
| Books returned            | Books returned so far                                                                                                                                                                           |
| Last successful check     | (Diagnostic) when the catalog last answered, and whether it was a full check                                                                                                                    |
| Checkouts blocked from    | The earliest day an overdue book blocks checkouts, and which book (only when enabled)                                                                                                           |

**One sensor per book**, named after its title, shows the book's status (see [Request statuses](#request-statuses),
plus `📖 Checked out`, `⚠️ Overdue` and `✅ Returned`) and carries its details as dates, never countdowns: author,
catalog record number, checked out on and at, the library that owns the copy, due date, renewals left and whether it
can be renewed, requested on,
position in line (while waiting or paused in line), people in line (the request's queue while in line, otherwise
everyone waiting for the title), pickup location, estimated ready date with earliest and latest, copies owned and on
the shelf, copies checked out (while waiting in line), ready since, pick up by, returned on, the day it blocks checkouts
(with the blocking option on), and its timeline: every step with the catalog's date (shown live, not kept in
history). When the catalog's lists show a cover, the sensor shows it as its picture: Home Assistant fetches it and
serves it itself, so your browser never contacts the cover service. It is removed the day after the book is returned
or the request ended.

### Binary sensor

- **Checkouts blocked** (only when **Overdue days before checkouts are blocked** is set): on while a book is overdue by
  that many days or more; **Books** lists the books causing it.

## Actions

### `polaris_powerpac.refresh_data` — Check library now

Checks the card's catalog now: everything if today's 8:00 check has not succeeded yet, otherwise only the requests, and
nothing while no request is open. A call within 5 minutes of the last check is answered from the stored data. The
response says whether the catalog was asked (`checked`), whether it worked (`success`), what was read (`scope`) and when
the data last came from the catalog (`last_success`).

```yaml
action: polaris_powerpac.refresh_data
data:
  config_entry_id: 01JG3T2Q6Z9K4V8P0N5R7X2M1A # pick the card in the action editor
```

### `polaris_powerpac.get_copy_status` — Get copy status

Looks up any title's copies by status (`87 copies: 63 checked out, 11 held, 7 in transit, 6 on order`) and by branch,
and how many requests are on it. Uses the catalog's public pages, without logging in.

```yaml
action: polaris_powerpac.get_copy_status
data:
  config_entry_id: 01JG3T2Q6Z9K4V8P0N5R7X2M1A
  bib_id: "1234567" # Catalog record number, shown on the book's sensor
response_variable: copies
```

## Events

Every change the catalog shows is fired as an event for automations, named `polaris_powerpac_<event>`: `checked_out`,
`renewed`, `due_date_changed`, `due_soon`, `became_overdue`, `returned`, `return_reverted`, `request_placed`,
`request_status_changed`, `request_ready`, `request_fulfilled`, `request_cancelled`, `request_expired`,
`request_unclaimed`, `request_not_supplied` and `request_removed`. Each carries `config_entry_id`, `record_id`,
`title`, `on` and the event's details. See [docs/user/EXAMPLES.md](docs/user/EXAMPLES.md).

The **logbook** shows new requests, renewals, changed due dates, books due soon and reverted returns on the book's
sensor; status changes appear there through the sensor itself.

## Troubleshooting

### The PIN was refused

When your library changes your PIN, the next check is refused and Home Assistant shows **Authentication expired**
for the card. Select it and enter the new PIN. The integration does not try again by itself, so the card is not locked.

### A found copy still shows as waiting

Your library probably uses a different label for "copy found" — see [Request statuses](#request-statuses). After
changing the option, the next check (or **Check library now**) applies it.

### The catalog moved

Select **Reconfigure** in the card's ⋮ menu and enter the new catalog address. The card and its history stay.

### Data looks old

The **Last successful check** sensor shows when the catalog last answered. When checks fail, everything keeps showing
as of that check; after a day of failures a notice appears under **Settings** → **Repairs**.

### Enable debug logging

```yaml
logger:
  default: info
  logs:
    custom_components.polaris_powerpac: debug
    aiopolaris_powerpac: debug
```

To share what happens, use **Download diagnostics** in the card's ⋮ menu: card number, PIN, catalog address and your
name are removed, but it contains your books.

<!-- ha-marketplace:exclude-start -->

## 🤝 Contributing

Bug reports and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). The repository comes with a dev
container that runs Home Assistant with the integration loaded; setting it up, with or without the container, is
described in [docs/development/](docs/development/). The catalog itself is reached only through the
[aiopolaris-powerpac](https://github.com/apaperclip/aiopolaris_powerpac) library; changes to how pages are read belong
there.

<!-- ha-marketplace:exclude-end -->

---

## 🤖 AI-Assisted Development

> [!NOTE]
> **Transparency Notice:** This integration was developed with assistance from AI coding agents. AI assistance by
> itself neither guarantees nor rules out software quality. To make an informed installation decision, review the
> project's maturity, known limitations, automated test coverage, real-world testing, and the extent of human review
> below. The project's [AI policy](AI_POLICY.md) describes how AI is used here.
>
> - **AI assistance:** predominant — the integration and the [aiopolaris-powerpac](https://github.com/apaperclip/aiopolaris_powerpac) library it uses were written with an AI coding agent
> - **Human review:** spot-checked
> - **Automated tests:** the integration's test suite runs against a fake catalog (no network); the library has its own suite against anonymised pages from a real catalog
> - **Real-device or service testing:** tested with one library card
> - **Work behind it:** validated against one library and real borrowing habits
> - **Maturity and known limitations:** pre-release (0.x). Built against one library's Polaris PowerPAC catalog (version 8.1); other PowerPAC catalogs may differ. Only printed books and other physical items; e-books from OverDrive/Libby are not included.
>
> If you encounter unexpected behavior, please [open an issue](../../issues) on GitHub.

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

<!-- ha-marketplace:exclude-start -->

---

**Made with ❤️ by [@apaperclip][user_profile]**

<!-- ha-marketplace:exclude-end -->

---

[checks]: https://github.com/apaperclip/polaris_powerpac_library/actions/workflows/lint.yml
[checks-shield]: https://img.shields.io/github/actions/workflow/status/apaperclip/polaris_powerpac_library/lint.yml?branch=main&label=checks&style=for-the-badge
[commits-shield]: https://img.shields.io/github/commit-activity/y/apaperclip/polaris_powerpac_library.svg?style=for-the-badge
[commits]: https://github.com/apaperclip/polaris_powerpac_library/commits/main
[license-shield]: https://img.shields.io/github/license/apaperclip/polaris_powerpac_library.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-%40apaperclip-blue.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/apaperclip/polaris_powerpac_library.svg?style=for-the-badge
[releases]: https://github.com/apaperclip/polaris_powerpac_library/releases
[user_profile]: https://github.com/apaperclip
