---
id: 20261212-unique-id-hashed-card-number
status: accepted
rule: .agents/instructions/polaris_powerpac.config_flow.instructions.md
---

# Identify a config entry by the hashed library card number alone

## Context

One config entry is one library card. Its unique ID stops the same card being added twice and lets re-authentication
check that it is still the same card. The catalog shows no patron or account ID the library can read, so the card
number is the only identifier that belongs to the card. Card numbers are unique only within one library system, which
suggested adding the catalog host, and a library name was also considered.

## Decision

The unique ID is the SHA-256 hex digest of the card number with all whitespace removed. No host, URL, `ctx` value or
library name is part of it.

## Considered options

- **Catalog host + card number:** libraries move their catalog to new addresses, and the same card would then look
  new; `AGENTS.md` bans hosts and URLs in unique IDs for that reason.
- **Library name, typed or read from the site:** a typed name varies between attempts and a site name changes with a
  rebrand or names the consortium; the `ctx` code selects a member library's view, not the card's issuer.

## Consequences

- Two library systems issuing the same card number cannot both be added to one Home Assistant. Card numbers carry a
  system-specific prefix, so this is accepted as negligible.
- An unsalted hash of a short number can be reversed by brute force, so the unique ID is treated as personal data and
  redacted in diagnostics.
- A changed card number is a different card: reauth and reconfigure refuse it.
