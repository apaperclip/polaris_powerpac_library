# Polaris PowerPAC Library

<!-- ha-marketplace:exclude-start -->

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

![Project Maintenance][maintenance-shield]
[![Checks][checks-shield]][checks]

<!-- ha-marketplace:exclude-end -->

<!--
Uncomment and customize these badges if you want to use them:

[![BuyMeCoffee][buymecoffeebadge]][buymecoffee]
[![Discord][discord-shield]][discord]
-->

<!-- ha-marketplace:exclude-start -->

**✨ Develop in the cloud:** Want to contribute or customize this integration? Open it directly in GitHub Codespaces - no local setup required!

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/apaperclip/polaris_powerpac_library?quickstart=1)

<!-- ha-marketplace:exclude-end -->

## ✨ Features

Track your library checkouts, requests and due dates from a Polaris PowerPAC catalog — the online catalog many
public libraries run (web addresses like `…/polaris/…aspx`).

- **Checked out and Requested lists**: two To-do lists with one item per book, due on its due date, its pick-up-by
  date, or its estimated ready date.
- **Calendars**: every book's journey from request to return, as one entry per book (**Books**) or one entry per
  stage (**Book stages**).
- **A sensor per book** with its status (`⏳ Waiting`, `📬 Ready for pickup`, `📖 Checked out`, …) and its dates:
  due date, renewals left, position in line, estimated ready date, pick-up-by date.
- **Summary sensors**: books checked out, overdue, waiting and ready for pickup, the next due date and the next
  estimated ready date, and how long requests usually take.
- **Estimated ready dates** for requests, learned from how fast your place in line moves.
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

### Step 1: Install the Integration

**Prerequisites:** Home Assistant 2026.12 or newer, which has the Marketplace built in (**Settings** → **Marketplace**).

In the Marketplace, open this repository and select **Download**. It loads right away, without a restart.

<!-- ha-marketplace:exclude-start -->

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

### Step 2: Add Your Library Card

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=polaris_powerpac)

Or go to **Settings** → **Devices & services** → **Add integration** and search for **Polaris PowerPAC Library**.

1. **Catalog address**: open your library's online catalog from the library's website and copy the address of any
   catalog page. It should contain `ctx=` — that part tells the catalog which library you belong to.
2. **Library card number** and **PIN**: the integration logs in once to check them.
3. **Name**: prefilled with your name and the card's last four digits; it starts the card's entity IDs.

> [!WARNING]
> The catalog locks a card for 5 minutes after 5 wrong PINs. The integration never retries a refused PIN by itself.

Add each family member's card the same way; every card is its own entry.

### Step 3: Adjust Settings (Optional)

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

| Sensor                    | Shows                                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------- |
| Checked out               | Books you have; **Books** lists their status sensors                                  |
| Overdue                   | Books past their due date                                                             |
| Requests waiting          | Requests still in line, found, or on their way                                        |
| Ready for pickup          | Requests waiting for you at the library                                               |
| Next due date             | The earliest due date, with the book's title and renewals left                        |
| Next estimated ready date | When the next request should be ready, with the book and how the estimate was made    |
| Average wait              | How long your requests take to become ready                                           |
| Average time kept         | How long you keep a book                                                              |
| Returned on time          | Share of books returned by their due date                                             |
| Books returned            | Books returned so far                                                                 |
| Last successful check     | (Diagnostic) when the catalog last answered, and whether it was a full check          |
| Checkouts blocked from    | The earliest day an overdue book blocks checkouts, and which book (only when enabled) |

**One sensor per book**, named after its title, shows the book's status (see [Request statuses](#request-statuses),
plus `📖 Checked out`, `⚠️ Overdue` and `✅ Returned`) and carries its details as dates, never countdowns: author,
catalog record number, checked out on and at, due date, renewals left and whether it can be renewed, requested on,
position in line and people in line, pickup location, estimated ready date with earliest and latest, copies on the
shelf and checked out (while waiting in line), ready since, pick up by, returned on, and — with the blocking option on
— the day it blocks checkouts. It is removed the day after the book is returned or the request ended.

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

Contributions are welcome! Please open an issue or pull request if you have suggestions or improvements.

You have three options to set up a development environment — expand below for full details.

<details>
<summary><strong>Development Setup</strong></summary>

Options 1 and 2 provide the same fully-configured dev container with Home Assistant, Python 3.14, Node.js LTS, and all necessary tools; they differ only in where it runs. Option 3 sets up the checkout without a container.

### Option 1: GitHub Codespaces (Recommended) ☁️

Develop directly in your browser without installing anything locally!

1. Click the green **"Code"** button in this repository
2. Switch to the **"Codespaces"** tab
3. Click **"Create codespace on main"**
4. **Wait for setup** (2-3 minutes first time) — everything installs automatically
5. **Create a branch** before you change anything, because the codespace starts on `main`: `git switch -c fix/short-description`

> [!TIP]
> Codespaces gives you **60 hours/month free** for personal accounts. When you start Home Assistant (`script/develop`), port 8123 forwards automatically.

### Option 2: Local Development with VS Code 💻

#### Prerequisites

You'll need these installed locally:

- **A Docker-compatible container engine** — see options by platform:

  | Option                                                                                                                   | 🍎 macOS | 🐧 Linux | 🪟 Windows | Notes                                                                                                                                                                                                                                     |
  | ------------------------------------------------------------------------------------------------------------------------ | :------: | :------: | :--------: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | [Docker Desktop](https://www.docker.com/products/docker-desktop/)                                                        |    ✅    |    ✅    |     ✅     | **Easiest starting point for all platforms.** GUI-based, well-documented, one installer. Uses WSL2 as default backend on Windows (Hyper-V also available). Installation requires admin rights; daily use does not. Free for personal use. |
  | [OrbStack](https://orbstack.dev/) ⭐                                                                                     |    ✅    |    —     |     —      | **Recommended for macOS** once Docker Desktop feels slow. Starts in ~2s, much lighter on RAM/CPU, full Docker API compatibility. Free for personal use.                                                                                   |
  | [Docker CE](https://docs.docker.com/engine/install/) (native) ⭐                                                         |    —     |    ✅    |     —      | **Recommended for Linux.** Install directly via your package manager — no VM, no GUI, no overhead. Free.                                                                                                                                  |
  | [WSL2](https://learn.microsoft.com/windows/wsl/install) + [Docker CE](https://docs.docker.com/engine/install/ubuntu/) ⭐ |    —     |    —     |     ✅     | **Recommended for Windows** once you're comfortable with WSL2. Docker runs natively inside WSL2 — no GUI overhead. Requires one-time WSL2 setup. Free.                                                                                    |
  | [Rancher Desktop](https://rancherdesktop.io/)                                                                            |    ✅    |    ✅    |     ✅     | Open source by SUSE. GUI-based, uses WSL2 on Windows. Good alternative to Docker Desktop. Free.                                                                                                                                           |
  | [Colima](https://github.com/abiosoft/colima)                                                                             |    ✅    |    ✅    |     —      | CLI-only, very lightweight. Good for terminal-focused workflows. Free.                                                                                                                                                                    |

- **VS Code** with the [Dev Containers extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
- **Git** — macOS and Linux usually have it already; see below if not, or to get a newer version:
  - **🍎 macOS:** The system Git (`xcode-select --install`) works fine. Recommended: `brew install git` ([Homebrew](https://brew.sh/)) for a current version.
  - **🐧 Linux:** Usually pre-installed. If not: `sudo apt install git` (or your distro's equivalent).
  - **🪟 Windows + WSL2 ⭐:** Install Git _inside WSL2_ with `sudo apt install git`. Git on Windows itself is not needed — VS Code clones and operates entirely within WSL2.
  - **🪟 Windows + Docker Desktop:** Install via `winget install Git.Git` or download [Git for Windows](https://git-scm.com/download/win).
- **Hardware** — the devcontainer runs a full Home Assistant instance including Python tooling:

  |          | Minimum    | Recommended                           |
  | -------- | ---------- | ------------------------------------- |
  | **RAM**  | 8 GB       | 16 GB or more                         |
  | **CPU**  | 4 cores    | 8 cores or more                       |
  | **Disk** | 10 GB free | 20 GB free (SSD strongly recommended) |

> [!TIP]
> **Not sure which Docker option to pick?** Start with [Docker Desktop](https://www.docker.com/products/docker-desktop/) — it works on all platforms, has a GUI, and needs no extra setup. The ⭐ options are faster alternatives once you're comfortable. macOS and Linux offer the best devcontainer experience — containers run with no extra VM layer and file I/O is fast. Windows works well too; this integration uses named container volumes (files live inside WSL2, not on the Windows drive) to keep performance acceptable.

> [!NOTE]
> **New to Dev Containers?** See the [VS Code Dev Containers documentation](https://code.visualstudio.com/docs/devcontainers/containers#_system-requirements) for system requirements and how to install the extension. **Once the extension is installed, you're done** — this repository already ships a complete devcontainer configuration. You don't need to follow the rest of the VS Code guide; the setup steps below are all that's needed.

#### Setup Steps

1. **Clone in a Dev Container:**

   **🍎 macOS / 🐧 Linux:** Clone the repository and open the folder in VS Code → click **"Reopen in Container"** when prompted (or `F1` → **"Dev Containers: Reopen in Container"**).

   **🪟 Windows:** In VS Code, press `F1` → **"Dev Containers: Clone Repository in Named Container Volume..."** and enter the repository URL. This keeps files inside WSL2 for best I/O performance.

2. Wait for the container to build (2-3 minutes first time)

3. **Create a branch** for your change: `git switch -c fix/short-description`

4. **Start developing**:

   ```bash
   script/develop  # Home Assistant runs at http://localhost:8123
   ```

### Option 3: Without a Dev Container 🧑‍💻

Claude Code, Codex, OpenCode or GitHub Copilot can work on the repository directly — on your machine or in their
cloud environments. When a session starts, the agent's hook prepares the checkout: in a Claude Code cloud session it
installs everything by itself, and Codex cloud picks up the install command from `AGENTS.md`. Nothing has to be
configured in the cloud environment.

On your own machine, the scripts need bash 4.4 or newer (on macOS: `brew install bash`). Install
[mise](https://mise.jdx.dev/getting-started.html), which provides [uv](https://docs.astral.sh/uv/) and the other tools in
their pinned versions; without mise you have to install them yourself, and the setup stops when uv is missing. Then run:

```bash
script/setup/bootstrap  # Python, the tools from mise.toml, Home Assistant and the test dependencies
script/develop          # Home Assistant runs at http://localhost:8123
```

</details>
<!-- ha-marketplace:exclude-end -->

---

## 🤖 AI-Assisted Development

> [!NOTE]
> **Transparency Notice:** This integration was developed with assistance from AI coding agents (GitHub Copilot,
> Claude, and others). AI assistance by itself neither guarantees nor rules out software quality. To make an informed
> installation decision, review the project's stated maturity, known limitations, automated test coverage, real-device
> testing, and the extent of human review. The maintainer should replace the fields below with accurate project-specific
> details rather than implying checks that were not performed. See the blueprint's [`AI_POLICY.md`](AI_POLICY.md) for
> guidance.
>
> - **AI assistance:** predominant — the integration and the [aiopolaris-powerpac](https://github.com/apaperclip/aiopolaris_powerpac) library it uses were written with an AI coding agent
> - **Human review:** [maintainer: complete / partial / spot-checked / not performed]
> - **Automated tests:** the integration's test suite runs against a fake catalog (no network); the library has its own suite against anonymised pages from a real catalog
> - **Real-device or service testing:** [maintainer: describe, or state "not performed"]
> - **Work behind it:** [maintainer: describe, or state "not stated"]
> - **Maturity and known limitations:** pre-release (0.x). Built against one library's Polaris PowerPAC catalog (version 8.1); other PowerPAC catalogs may differ. Only printed books and other physical items; e-books from OverDrive/Libby are not included.
>
> If you encounter unexpected behavior, please [open an issue](../../issues) on GitHub.
>
> _This section can be removed or modified if AI assistance was not used in your integration's development._

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

**Made with ❤️ by [@apaperclip][user_profile]**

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

<!-- Optional badge definitions - uncomment if needed:
[buymecoffee]: https://www.buymeacoffee.com/jpawlowski
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=for-the-badge
[discord]: https://discord.gg/Qa5fW2R
[discord-shield]: https://img.shields.io/discord/330944238910963714.svg?style=for-the-badge
-->
