# Architecture Overview

This document describes the technical architecture of the Polaris PowerPAC Library custom component for Home Assistant.

## Directory Structure

```text
custom_components/polaris_powerpac/
├── __init__.py              # Setup and unload: one client session and one stored history per library card
├── config_flow.py           # Config flow entry point
├── const.py                 # Constants, check hours, storage version
├── data.py                  # The config entry's runtime data
├── diagnostics.py           # Diagnostics download (card, PIN, URL, title redacted)
├── logbook.py               # Logbook text for the integration's events
├── repairs.py               # Repair issues
├── icons.json, manifest.json, services.yaml
├── coordinator/
│   ├── base.py              # Fixed-time checks, saving, events on the bus, repair issues
│   ├── data.py              # LibraryData: what every entity reads
│   └── store.py             # PolarisPowerpacStore: the stored history and its migrations
├── tracking/                # The card's history; never imports homeassistant
│   ├── tracker.py           # Tracker, Journey, events, to_dict/from_dict (the stored format)
│   ├── projection.py        # Estimated ready dates
│   ├── metrics.py           # summary(): counts, averages, next dates; estimate_accuracy()
│   └── check.py             # run_check(): which catalog pages one check reads
├── config_flow_handler/     # Setup, reauth, reconfigure, options
│   ├── config_flow.py, options_flow.py
│   ├── schemas/             # config.py, options.py
│   └── validators/          # credentials.py (one login), sanitizers.py (status label meanings)
├── entity/base.py           # PolarisPowerpacEntity
├── entity_utils/registry.py # Keeps the count sensors' entity_id lists in step with the book sensors
├── utils/                   # blocking.py (checkouts blocked), titles.py (To-do and calendar titles), covers.py
│                            # (book covers served through Home Assistant: the address, the cache, the HTTP view)
├── sensor/                  # summary.py, book_status.py, last_check.py, checkouts_blocked.py, entity.py
├── binary_sensor/           # checkouts_blocked.py
├── calendar/                # books.py: the Books and Book stages calendars
├── todo/                    # books.py: the Checked out and Requested lists
├── service_actions/         # refresh_data.py (Check library now), get_copy_status.py
└── translations/en.json
```

The catalog is read and parsed only by the [aiopolaris-powerpac](https://github.com/apaperclip/aiopolaris_powerpac)
library, so there is no `api/` package: the coordinator calls `tracking.run_check()`, which uses the library's
client. Why the tracking lives here rather than in the library:
[`decisions/20261213-tracking-package.md`](decisions/20261213-tracking-package.md).

## Core Components

### Data Update Coordinator

**Directory:** `coordinator/`

The coordinator — the one place that reads the catalog, so every entity shows the same data — checks at fixed times
rather than on an interval: 08:00 a full check, 12:00 and 16:00 the requests page only (skipped while nothing is
requested), and rebuilds its data just after midnight without asking the catalog. "Check library now" runs the same
rule on demand.

**Core functionality:**

- One check is `tracking.run_check()` through the library's client; the coordinator logs out after every check
- The history is loaded from `PolarisPowerpacStore` before the first refresh and saved right after each check
- Each tracking event is fired on the bus as `polaris_powerpac_<event>`
- `PolarisAuthError` becomes `ConfigEntryAuthFailed` (reauth); any other `PolarisError` keeps serving the stored
  history, recorded for the "Last successful check" sensor and the repair issues (catalog changed, checks failing)

**Key classes:** `PolarisPowerpacDataUpdateCoordinator`, `LibraryData`, `PolarisPowerpacStore` (exported from
`coordinator/__init__.py`). The rules: `.agents/instructions/polaris_powerpac.coordinator.instructions.md`.

### Tracking

**Directory:** `tracking/`

Turns what each check read into each book's journey — request, copy found, ready, loan, renewals, return — with
estimated ready dates, metrics and events. Each check also logs every open request's estimate when it changes, so
`estimate_accuracy()` can measure them once the book is ready. Plain Python with no Home Assistant imports, tested in
`tests/tracking/`; `Tracker.to_dict()` is the stored format (1.2), pinned by `tests/test_storage_compat.py`.

### Book covers

`utils/covers.py` registers one HTTP view in `async_setup()`. A book sensor's picture is an address on Home Assistant
itself carrying the card's per-setup token; the view fetches the cover from the address the catalog's list gave, keeps
the most recently used ones in memory and serves only a loaded card's own books, so the browser never contacts the
cover service and covers load on any port, a phone and remote access.

### The library

The catalog has no API: [aiopolaris-powerpac](https://github.com/apaperclip/aiopolaris_powerpac) logs in, reads and
parses the PowerPAC pages and returns models (`Account`, `Checkout`, `Hold`, `TitleInfo`, …). The integration never
parses HTML; a page the library cannot read is a library release first.

### Config Flow

**Directory:** `config_flow_handler/`

Implements the configuration UI for adding and configuring the integration. The package
is organized modularly to support complex flows without becoming monolithic.

**Structure:**

- `config_flow.py`: Main flow (user setup, reauth, reconfigure)
- `options_flow.py`: Options flow for post-setup configuration
- `schemas/`: probatio schemas for all forms
- `validators/`: Validation logic separated from flow logic

**Supported flows:**

- Initial user setup with validation
- Options flow: status label meanings, due-soon days, overdue days before checkouts are blocked
- Reauthentication flow for a changed PIN
- Reconfiguration of the catalog address

A subentry flow goes in `config_flow_handler/subentry_flow.py` when the integration grows to
need one; see `haci-config-flow`.

**Key classes:**

- `PolarisPowerpacConfigFlowHandler` (main flow)
- `PolarisPowerpacOptionsFlow` (options)

### Base Entity

**Package:** `entity/`

Provides common functionality for all entities in the integration:

- Device information
- Unique ID generation
- Coordinator integration
- Availability tracking

**Key class:** `PolarisPowerpacEntity` (in `entity/base.py`)

## Platform Organization

Each platform (sensor, binary_sensor, switch, etc.) follows this pattern:

```text
<platform>/
├── __init__.py              # Platform setup: async_setup_entry()
└── <entity_name>.py         # Individual entity implementation
```

Platform entities inherit from both:

1. Home Assistant platform base (e.g., `SensorEntity`)
2. `PolarisPowerpacEntity` for common functionality

## Data Flow

```text
┌─────────────────┐
│  Config Entry   │ ← Created by config flow
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Coordinator   │ ← Fetches data from API every 5 min
└────────┬────────┘
         │
         ▼
    ┌────┴────┐
    │  Data   │ ← Stored in coordinator.data
    └────┬────┘
         │
    ┌────┴────────────────┐
    │                     │
    ▼                     ▼
┌─────────┐         ┌─────────┐
│ Sensor  │         │ Switch  │ ← Entities read from coordinator
└─────────┘         └─────────┘
```

## AI Agent Context

Agent-facing content is layered so each piece is loaded only when it is relevant:

| Layer                             | Loaded                      | Contains                                          |
| --------------------------------- | --------------------------- | ------------------------------------------------- |
| `AGENTS.md`                       | always                      | project identity, workflow rules, validation loop |
| `.agents/instructions/*.md`       | per touched file            | passive style rules for one file type             |
| `.agents/skills/*/SKILL.md`       | when a task matches         | active procedures for a specific kind of work     |
| `docs/development/`, `docs/user/` | when a human or agent reads | explanations, decisions, guides — this document   |

Style rules belong in `.agents/instructions/`, procedures belong in a skill, explanations belong in `docs/`.

One copy of each instruction file serves two agents: GitHub Copilot and VS Code match its `applyTo` glob string,
Claude Code matches the same patterns via `paths` (a YAML list, one pattern per item) and reaches the same files
through the `.claude/rules/instructions` symlink. Codex and OpenCode have no comparable file-triggered mechanism —
their nested `AGENTS.md` support keys off the working directory or the files read, not on file-type patterns — so
they rely on the root `AGENTS.md` plus the pointers each skill carries.

The skill catalogue, the symlink layout that makes one directory work for every agent vendor, and the rules for writing
a new skill are documented in [`.agents/skills/README.md`](../../.agents/skills/README.md).

For working with AI coding agents in this repository, see [`AI_AGENTS.md`](./AI_AGENTS.md).

## Key Design Decisions

Architectural and design decisions made during development are records in [decisions/](decisions/README.md).

## Extension Points

To add new functionality:

### Adding a New Platform

1. Create directory: `custom_components/polaris_powerpac/<platform>/`
2. Implement `__init__.py` with `async_setup_entry()`
3. Create entity classes inheriting from platform base + `PolarisPowerpacEntity`
4. Add platform to `PLATFORMS` in `__init__.py`

### Adding a New Service Action

1. Create service action handler in `service_actions/<service_name>.py`
2. Define service action in `services.yaml` (legacy filename) with schema
3. Register service action in `__init__.py:async_setup()` (NOT `async_setup_entry`)

### Modifying Data Structure

1. Change what `tracking/` produces, or `LibraryData` in `coordinator/data.py`
2. Update the entities that read it
3. A change to `Tracker.to_dict()` changes the stored format: raise `STORAGE_VERSION` or `STORAGE_MINOR_VERSION` and
   add a step to `PolarisPowerpacStore._async_migrate_func`

## Testing Strategy

- **Tracking tests:** `tests/tracking/`, plain pytest, including end-to-end checks against a fake catalog on localhost
- **Integration tests:** setup, coordinator, entities and actions with the check patched (`tests/conftest.py`'s
  `FakeCatalog`)
- **Stored data:** `tests/test_storage_compat.py` loads a history written by 0.10.0 and saves it back unchanged
- **By hand:** `script/demo-catalog` serves made-up books to the development instance

## Dependencies

Core dependencies (see `manifest.json`):

- `aiopolaris-powerpac` — reads the catalog (pinned in `manifest.json` and `requirements.txt`)
- Home Assistant 2026.12.0+ (`hacs.json`)

Development dependencies (see `requirements_dev.txt`, `requirements_test.txt`).
