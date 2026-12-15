---
name: "Polaris PowerPAC coordinator"
description: "The aiopolaris-powerpac library as the catalog source, the tracking package, the check schedule, and the persisted tracker"
applyTo: "custom_components/**/coordinator/**/*.py, custom_components/**/tracking/**/*.py, custom_components/polaris_powerpac/__init__.py"
paths:
  - "custom_components/**/coordinator/**/*.py"
  - "custom_components/**/tracking/**/*.py"
  - "custom_components/polaris_powerpac/__init__.py"
---

# Polaris PowerPAC coordinator

Adds to `blueprint.coordinator` and `haci.coordinator`. The design and the library's API are in
`docs/development/DESIGN.md` §6 and §7.4.

## The library fetches and parses; `tracking/` interprets

- **Request and parse catalog pages only through `aiopolaris_powerpac`** (client, parsers, models, exceptions);
  never scrape or parse HTML here, and never add an `api/` package. A missing catalog capability is a library release
  first.
- **The tracker, projection, metrics and `run_check` belong to `tracking/`,** a package that never imports
  `homeassistant`, so its tests stay plain pytest. Until they move in from the library (0.10.0), new tracking code
  goes there and the rest imports them from the library; afterwards nothing imports them from the library.
- **`Tracker.to_dict()` is the `Store` format.** Changing its structure means raising `STORAGE_VERSION` or
  `STORAGE_MINOR_VERSION` with a step in `PolarisPowerpacStore._async_migrate_func` (`coordinator/store.py`), behind
  the stored-data compatibility test (`tests/test_storage_compat.py`).
- **Give each config entry its own session: `async_create_clientsession(hass)`,** never the shared
  `async_get_clientsession(hass)` the blueprint uses — the login lives in the session's cookies.
- **Map the library's exceptions here and only here:** `PolarisAuthError` → `ConfigEntryAuthFailed`, other
  `PolarisError` → the failed-check path below. Never retry a login; five failures lock the card.
- **`today` is `dt_util.now().date()`,** the Home Assistant local date, everywhere the library takes one.

Source: docs/development/decisions/20261213-tracking-package.md

## Schedule and persistence

- **`update_interval=None`; checks run from `async_track_time_change` at fixed times in code** — 08:00 full, 12:00 and
  16:00 requests-only, skipped while no request is open. Never a config or options field; honour
  `entry.pref_disable_polling`.
- **Load the tracker from its `Store` before the first refresh,** and make no catalog request at startup when its
  `last_loans_update` is today. Save after every successful check; remove the `Store` in `async_remove_entry`.
- **A failed check returns data built from the stored tracker, not `UpdateFailed`,** so entities stay available. Record
  the failure for the "Last successful check" sensor and the Repairs issue after a day without success.
- **Rebuild data just after midnight without a catalog request** — dates, overdue days and estimates count from today.

Source: docs/development/decisions/20261212-scheduled-checks-persisted-history.md
