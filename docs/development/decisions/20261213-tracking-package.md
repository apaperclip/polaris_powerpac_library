---
id: 20261213-tracking-package
status: accepted
supersedes: 20261212-use-aiopolaris-powerpac
rule:
  - .agents/instructions/polaris_powerpac.coordinator.instructions.md
  - AGENTS.md
---

# Move tracking into a `tracking/` package; the library only fetches and parses

## Context

`aiopolaris-powerpac` 0.10.0 does two jobs: it reads the catalog (client, parsers, models, exceptions), and it
interprets what it read across checks (`Tracker`, projection, metrics, `run_check`). Home Assistant's API library
guidelines ask a library to represent the API's data without interpreting it. The tracker's JSON is also what each
card's `Store` holds, yet its version and migrations live here, so a library release could change users' saved data
unnoticed. Every tracking change also needed a library release before it could be tried in Home Assistant.

## Decision

The library becomes a pure API client from 0.11.0. The tracker, projection, metrics and check orchestration move
into the integration as `custom_components/polaris_powerpac/tracking/`, a package with no Home Assistant imports, so
it keeps its plain pytest suite and could be lifted out again if a second user appears.

## Considered options

- **Inside `coordinator/`:** no new package, but about 1,500 lines of pure logic would sit beside the Home Assistant
  glue, sensors and calendars would import their data types from the coordinator, and the no-Home-Assistant boundary
  would be a convention inside one folder.
- **`utils/`:** meant for small shared helpers, not a subsystem with its own stored format.

## Consequences

- The `Store` format, `STORAGE_VERSION` and its migrations live in one repository; `to_dict()`/`from_dict()` keep the
  0.10.0 structure byte for byte, proven by a stored-data compatibility test.
- The library is still the only code that requests or parses catalog pages, through one client session per config
  entry (the login lives in its cookies), and its exceptions are still mapped only in the coordinator.
- Tracking bugs are fixed here; scraping bugs are still a library release first.
