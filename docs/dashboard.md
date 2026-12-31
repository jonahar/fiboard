# Dashboard

The Dashboard page has a built-in **Overview** — net worth over time
(market vs. book value; the gap is unrealized gain) and income vs.
expenses per period. Each chart has its own period (6M–All) and
granularity (monthly/yearly) controls in its header — net worth defaults
to 5Y monthly, income vs. expenses to 12M monthly — while currency and
as-of date apply to the whole page (a widget can override the currency;
see below). A trailing period (6M/12M/2Y/5Y) starts the day after the
same date that many months before the as-of date, and the first bucket
is clipped to that start — so mid-month, monthly flow has a partial
first month and its total matches the yearly view of the same period.

Below the Overview is a **Custom** section you declare yourself in
`fiboard.toml` (see [configuration.md](configuration.md)). Custom widgets
are declarative: no code, just a selection, a grouping, and a chart form.
Grouping can follow your account structure or metadata you annotate in
the ledger (`open`/`commodity` directives), with a fallback chain when a
value may live in either place:

```toml
[[dashboard.widgets]]
type = "allocation"          # allocation | table | top | series | bars
title = "By category"
accounts = ["Assets"]        # patterns: exact, subtree, or glob per component
group_by = ["account-metadata:category", "commodity-metadata:category"]
default_label = "Uncategorized"

[[dashboard.widgets]]
type = "allocation"
title = "By location"
accounts = ["Assets"]
group_by = "account-metadata:location"
default_label = "Unspecified"

[[dashboard.widgets]]
type = "table"
title = "Cash by account"
accounts = ["Assets"]
group_by = "account"
filter_by = ["account-metadata:category", "commodity-metadata:category"]
filter_group = "Cash"
```

`group_by` sources: `account`, `account:<n>` / `account:<n>-<m>`
(components), `commodity`, `tag`, `account-metadata:<key>`,
`commodity-metadata:<key>` — a list is a fallback chain, first non-empty
wins. Widgets also accept explicit `groups` (`[{label, accounts}]`;
unmatched postings go to `default_label`, which defaults to `"Other"`),
`labels` (rename raw values), `value = "absolute"`,
`conversion = "cost"`, a `currency` override, `limit` (row cap for `allocation`/`table`/`top`),
`tags`/`commodities` filters, and `range`/`granularity`/`measure`.
The last three only affect `series`/`bars` (`measure` only `series`;
`bars` always shows flow) and are ignored on other widget types. A widget with invalid config renders as an error card
and a diagnostic; it never breaks the rest of the page.

See [extensions.md](extensions.md) for the full widget vocabulary, its
limits, and where declarative dashboards sit in the extension tiers.
