---
id: 20261212-use-aiopolaris-powerpac
status: accepted
rule: .agents/instructions/polaris_powerpac.coordinator.instructions.md
---

# Use the aiopolaris-powerpac library instead of an own API client

## Context

Polaris PowerPAC has no patron API. The official PAPI needs staff keys a library issues only to itself, so the
account, request and title pages are HTML and have to be scraped. Scraping alone is not the hard part: a book's
lifecycle — request, copy found, ready, loan, renewals, return — has to be tracked across checks, requests linked to
the loans they became, and ready dates estimated from queue movement. That logic needs fixtures from a real catalog
and its own test suite.

## Decision

The integration uses `aiopolaris-powerpac` (PyPI, import `aiopolaris_powerpac`), written for it by the same developer
in [apaperclip/aiopolaris_powerpac](https://github.com/apaperclip/aiopolaris_powerpac). It owns the HTTP client,
parsing, the `Tracker` and its JSON state, estimates, metrics and events; one check is `run_check()`. The integration
holds no `api/` package and never parses HTML. The library is strictly typed, fully tested against anonymised
captured pages, and published to PyPI from GitHub releases by trusted publishing.

## Consequences

- `manifest.json` → `requirements` and `requirements.txt` pin one exact version; a library change is a library
  release first, then a `build(deps)` bump here.
- The library's exceptions are the integration's API exceptions; the coordinator maps them to Home Assistant's.
- The client keeps a login session in cookies, so each config entry gets its own session from
  `async_create_clientsession(hass)` instead of the shared one the blueprint uses.
- Bugs in scraping or tracking are fixed in the library repository, not worked around here.
