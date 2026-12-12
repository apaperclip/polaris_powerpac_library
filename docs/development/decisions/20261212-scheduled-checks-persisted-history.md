---
id: 20261212-scheduled-checks-persisted-history
status: accepted
rule: .agents/instructions/polaris_powerpac.coordinator.instructions.md
---

# Check at fixed times of day and keep serving the persisted history

## Context

The blueprint's coordinator polls on an interval and makes every entity unavailable when an update fails. Library data
changes a few times a day at most, the catalog locks a card after five failed logins, and each check is a login plus
several scraped pages. The tracker's state is not a point-in-time reading: it is the books' history, which stays true
when a check fails and is the only copy of it.

## Decision

- Checks run at fixed local times, set in code: 08:00 full, 12:00 and 16:00 requests-only, skipped when no request is
  open. They are not an option; custom timing uses "Enable polling for changes" plus the refresh action.
- The tracker is persisted in a `Store` per config entry and loaded before the first refresh. On a restart after the
  day's full check, no catalog request is made.
- A failed check leaves the tracker untouched and the coordinator keeps returning data built from it, so entities stay
  available. A "Last successful check" diagnostic sensor shows the age, and a Repairs issue appears after a day without
  a successful check. A refused login still raises `ConfigEntryAuthFailed`.

## Consequences

- The coordinator has `update_interval=None` and its own time-change listeners, including a just-after-midnight rebuild
  without catalog requests, since dates and estimates count from today.
- `coordinator.last_update_success` no longer says whether the catalog answered; the sensor and the Repairs issue do.
- Removing the config entry deletes the history with its `Store`.
