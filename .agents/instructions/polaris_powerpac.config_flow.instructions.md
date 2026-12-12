---
name: "Polaris PowerPAC config flow"
description: "The unique ID of a library card entry and how it is protected"
applyTo: "custom_components/**/config_flow_handler/**/*.py, custom_components/**/config_flow.py, custom_components/**/diagnostics.py"
paths:
  - "custom_components/**/config_flow_handler/**/*.py"
  - "custom_components/**/config_flow.py"
  - "custom_components/**/diagnostics.py"
---

# Polaris PowerPAC config flow

Adds to `blueprint.config_flow` and `haci.config-flow`. The flow's steps are in `docs/development/DESIGN.md` §7.3.

## Unique ID

- **The unique ID is `sha256` of the card number with all whitespace removed, as hex** — never with the catalog host,
  URL, `ctx` or a library name in it. Build it in one helper that the user, reauth and reconfigure steps all call.
- **Reauth and reconfigure refuse a different card:** compare the new unique ID with the entry's and abort with
  `wrong_account` on a mismatch.
- **Treat the unique ID as personal data:** a short card number's hash is reversible, so diagnostics redact it with the
  card number and PIN, and it is never logged.

Source: docs/development/decisions/20261212-unique-id-hashed-card-number.md
