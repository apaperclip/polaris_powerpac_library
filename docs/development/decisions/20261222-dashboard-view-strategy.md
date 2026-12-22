---
id: 20261222-dashboard-view-strategy
status: accepted
rule: AGENTS.md
---

# Ship the books dashboard as a view strategy inside the integration

## Context

The books dashboard was a hand-written YAML view built on auto-entities and Mushroom, with an `input_text` helper
holding the selected book. Handing it to users that way means pasting YAML again after every change, installing two
third-party cards first, and creating a helper that every person and screen in the house shares. An integration
cannot install other cards, and custom frontend code in Home Assistant cannot load only where a view uses it.

## Decision

The integration ships a dashboard and a view strategy, both `custom:polaris-powerpac`, in `frontend/`. A user adds it
with one line, as a whole dashboard with one tab per library card or as one tab; the view lays out the sections from the card's own sensors, found by `translation_key`, and its lists are
live cards of its own, so a new book appears without a reload. It uses native cards only. The selected book is in
the page address (`#sensor.…`), one per browser tab. A loader of under 1 KB is registered with `add_extra_js_url` on every
page and imports the dashboard code when a dashboard or view asks for it.

## Considered options

- **YAML in the user docs:** cheapest, but needs both third-party cards and the helper, and every change means
  pasting again.
- **A dashboard resource:** the documented way to load a strategy, but the user would add it by hand, or the
  integration would write into the user's dashboard settings, which fails for YAML dashboards.
- **One custom card for the whole view:** the most control, but every native card rebuilt by hand.

## Consequences

- The integration carries JavaScript: prettier formats it and Node's test runner tests it, through `script/hooks/`.
- `custom:polaris-powerpac` and its options are a public interface; renaming or removing them breaks users'
  dashboards.
- The view's words are English until the strategy reads translations.
- A view whose strategy was converted into an editable config keeps working only once the dashboard code is loaded
  by a strategy view.
