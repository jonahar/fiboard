# Extensions

FiBoard grows in tiers. **Tier 1 (declarative dashboards) is
implemented**; Tiers 2–3 are design drafts. The seams below are what
the current code deliberately keeps open so later tiers need no rewrite.

## Seams present today

- **Versioned JSON API** (`/api/v1/…`) with an OpenAPI contract. The
  built-in UI consumes the same API future extensions will. Unknown
  API paths are a JSON 404 and unknown query parameters a 422 naming
  them, so typos fail loudly instead of silently using defaults.
- **Snapshot IDs** on every successful `/api/v1/…` response: an
  extension panel and the report next to it always describe the same
  ledger snapshot.
- **Design tokens** (CSS variables in `frontend/src/index.css`): extension
  UI inherits the active preset theme (`calm`, `terminal`, or
  `editorial`) instead of hard-coding colors.
- **Settings schema**: `fiboard.toml` validation is centralized in
  `fiboard.config`; extension settings will live under
  `[extensions.<name>]` tables validated the same way.
- **Nav registry**: the shell's navigation is a data list, ready for
  extension-registered pages.

## Tier 1: declarative dashboards (implemented)

The Dashboard page has a built-in Overview (net worth market vs. book,
income vs. expenses) and a Custom section declared in `fiboard.toml`
as `[[dashboard.widgets]]`. No code: each widget is a *selection*, a
*grouping*, and a *chart form*, computed by the backend from the same
snapshot and conversion semantics as the reports (missing prices are
excluded and flagged incomplete, never silently zeroed).

### Widget types

| Type | Form | Data |
| --- | --- | --- |
| `allocation` | Donut + legend (amount, percent) | Current balances by group |
| `table` | Ranked rows with total | Current balances by group |
| `top` | Like `table`, with `limit` (default 10) | Current balances by group |
| `series` | Line(s) over time | `measure = "balance"` (bucket-end) or `"flow"` (per bucket), one line per group |
| `bars` | Grouped bars per bucket | Flow per bucket, one bar per group |

### Fields

- `type`, `title` — required in spirit; a missing title gets a
  generated one, an unknown type is an error card + diagnostic.
- `accounts` — list of account patterns (default: the ledger's assets
  root — `Assets`, or your `name_assets` option):
  exact (`Assets:Bank:Checking`), subtree (`Assets:Bank`, which includes
  postings directly on `Assets:Bank`), or glob with `*` per component
  (`Assets:*:Checking`; a trailing `*` matches the rest of the subtree,
  so `Assets:Bank:*` covers sub-accounts but not postings directly on
  `Assets:Bank`).
- `group_by` — a source, or a list of sources forming a **fallback
  chain**: the first source yielding a non-empty label wins, then
  `default_label` (default `"Other"`). Sources:
  `account` (full name), `account:<n>` / `account:<n>-<m>` (1-based
  components), `commodity`, `tag`, `account-metadata:<key>` (from the
  account's `open` directive), `commodity-metadata:<key>` (from the
  `commodity` directive). The chain exists because classification
  naturally lives at two levels — e.g. a category usually comes from
  the commodity, but a specific account may override it:
  `group_by = ["account-metadata:category", "commodity-metadata:category"]`.
  It is deliberately one operator (coalesce), not an expression
  language. Note: grouping by `tag` counts a posting once per tag it
  carries.
- `groups` — explicit `[{label, accounts = [patterns]}]`; first
  matching group wins, unmatched → `default_label`. Takes precedence
  over `group_by`.
- `labels` — map raw group values to display values, e.g.
  `{ "true" = "Exposed", "false" = "Not Exposed" }` (metadata booleans
  normalize to `"true"`/`"false"`).
- `filter_group` + optional `filter_by` — keep only positions whose
  derived label equals `filter_group`. `filter_by` is a source chain
  for the test when it differs from the grouping (e.g. group by
  `account`, filter by derived category = `"Cash"`); without it, the
  group label itself is tested.
- `value` — `"signed"` (default) or `"absolute"` (sum magnitudes, so a
  negative balance doesn't shrink a slice).
- `conversion` — `"market"` (default) or `"cost"`; `currency` overrides
  the page currency for this widget.
- `tags` (written without the leading `#`), `commodities` — optional
  selection filters.
- `limit` — row cap for `allocation`/`table`/`top` (`top` defaults to
  10); it is an error on `series`/`bars`, which would ignore it.
- `range` (`6m|12m|2y|5y|all`), `granularity`
  (`monthly|yearly`), `measure` (`balance|flow`) — used by
  `series`/`bars` (`measure` only by `series`; `bars` always shows
  flow) and accepted but ignored on other types; range defaults to
  `12m`, granularity to `monthly`.

Invalid widget config is a config diagnostic on the Diagnostics page,
and that widget renders as an error card; other widgets are
unaffected. That includes unknown fields/types/sources, wrong types,
reversed `account:<n>-<m>` ranges, account patterns that can never
match (empty components, partial globs like `Ba*`, lowercase roots),
tags written with a leading `#`, lowercase currency/commodity names,
empty labels, and fields that would be ignored in combination (such
as `filter_by` without `filter_group`).

### Limits (by design)

Declarative widgets express selections and groupings, not computation:
no arbitrary formulas or ratios of series, no tax/lot logic, no joins,
no hierarchical (sunburst) grouping yet, no custom chart types, and no
interactivity beyond tooltips and the series legend toggles. Those needs are what Tier 2 is for; the
vocabulary grows only when a real use case demands it.

## Planned tiers

0. **Config** — settings, ledger metadata, custom directives. No code.
1. **Declarative dashboards** — implemented, above.
2. **Python backend extensions** — manifest, lifecycle, read-only
   snapshot API, namespaced endpoints, settings schema.
3. **Custom frontend extensions** — pages/panels as ES modules or web
   components against a versioned host SDK (routing, theme tokens, API
   client, filter context, UI primitives), framework-agnostic at the
   boundary, with an iframe isolation option for untrusted code.

## Trust model

Locally installed extensions are trusted code, exactly like Beancount and
Fava plugins today. FiBoard will not claim sandboxing it does not
provide; each tier will state explicitly which isolation it gets.
Tier 1 runs no user code at all.

## Draft manifest (tier 2/3, illustrative)

```toml
[extension]
name = "budget"
version = "0.1.0"
fiboard_api = ">=1,<2"
capabilities = ["read-snapshot", "page", "panel"]

[extension.settings]
monthly_limit = { type = "decimal", default = "1000" }
```
