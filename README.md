<p align="center">
  <img src="docs/assets/logo.svg" alt="FiBoard logo" width="112" />
</p>

# FiBoard

A modern, local-first financial dashboard and web UI for
[Beancount](https://beancount.github.io/docs/) ledgers.

FiBoard runs against a ledger file on your own machine — no accounts, no
cloud, no telemetry — and gives you a few things done well: a
**dashboard** (net worth market vs. book, income vs. expenses, plus your
own declarative charts), a **balance sheet** and an **income statement**
(both sortable by amount at every account level; the income statement
also filterable by tag, so you can see just the income and expenses of
one project or trip),
**holdings** (cost basis, market value, unrealized gain per position,
sortable by any column),
**commodities** (metadata, held units, latest prices, and a price-history
chart per commodity), and a fast **journal explorer** with
drill-down by account and tag. It is read-only: your ledger file stays the
source of truth, and FiBoard never modifies it.

![FiBoard balance sheet](docs/assets/screenshot.png)

> **Status: early development.** The read-only MVP (dashboard, balance
> sheet, income statement, holdings, commodities/prices, journal
> explorer) works against
> fixture and real ledgers. A Docker image is published to GHCR (see
> below), and releases are published to PyPI. There is no password
> login yet — that is planned.

## What FiBoard is / isn't

**Is:**

- A read-only reporting UI for standard Beancount 3 ledgers, including
  ledgers that use Beancount plugins.
- Explicit about money: conversion mode (market / cost / units) and target
  currency are always visible, amounts are decimal-exact end to end, and
  missing prices are surfaced as warnings — never silently
  absorbed into a total (unconvertible positions show as residuals next
  to the total). Conversion resolves inverse and cross-rates through
  intermediate currencies when no direct price exists (shortest path,
  freshest legs on ties) and reports non-direct paths as information.
  Warnings live on a dedicated
  diagnostics page (badged in the sidebar) instead of cluttering every
  report.
- Honest about degraded loads: if a ledger plugin can't be imported, it is
  skipped, the reports still render, and a banner on every page says so —
  a skipped plugin can change the numbers, so it never hides behind the
  diagnostics count.
- Linkable: date, currency, conversion mode, and journal filters live in
  the URL, so every view can be bookmarked or shared.
- Fava-style reload: FiBoard watches your ledger files and shows a
  "Ledger changed — Refresh" button when they change. It never reloads
  under you.
- Themable: three preset themes — `calm` (light, warm), `terminal`
  (dark, monospace), and `editorial` (Swiss/print, red accent) —
  picked from the sidebar, with `fiboard.toml` setting the default.

**Isn't (yet):**

- An editor. No write-back, no statement import.
- A Fava clone. Feature parity is not the goal; a few reports done well,
  then growth in slices.
- Multi-user or hosted. Single user, localhost by default.

## Quickstart

From PyPI (requires Python ≥ 3.11; the web UI is bundled, no Node
needed):

```bash
uvx fiboard path/to/your-ledger.beancount
# or, to install it permanently:
pipx install fiboard
fiboard path/to/your-ledger.beancount
```

Then open <http://127.0.0.1:8765>.

From source (requires Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), and
Node ≥ 20 for the one-time frontend build):

```bash
git clone https://github.com/jonahar/fiboard.git
cd fiboard
./scripts/build-frontend.sh   # builds the web UI into the Python package
uv run fiboard path/to/your-ledger.beancount
```

Then open <http://127.0.0.1:8765>.

Try it against the bundled example ledger:

```bash
uv run fiboard fixtures/multi.beancount
```

### Ledgers with Python plugins

Beancount plugins (`plugin "plugins.my_checks"`) are imported
by name, so their package must be on Python's module search path. FiBoard
adds your ledger file's own directory automatically, which covers plugins
sitting next to the ledger. If your plugins live elsewhere — for example a
`plugins/` package at your ledger repo root, with the ledger in a
subdirectory — point FiBoard at that root:

```bash
uv run fiboard --python-path ~/my-ledger ~/my-ledger/ledger/main.beancount
# equivalently:
PYTHONPATH=~/my-ledger uv run fiboard ~/my-ledger/ledger/main.beancount
```

`--python-path` is repeatable. If a plugin still fails to import, FiBoard
shows the `LoadError` on the diagnostics page rather than silently
loading without it — check the path first.

### Command-line options

```
fiboard [--host HOST] [--port PORT] [--config PATH]
         [--prefix /fiboard] [--python-path DIR]
         [--allow-insecure-remote] LEDGER
```

- `--host` / `--port` — bind address (default `127.0.0.1:8765`).
  Binding a non-localhost interface is refused unless you pass
  `--allow-insecure-remote`: FiBoard has no login yet, so anyone who
  can reach the port can read your ledger. Prefer a reverse proxy (see
  below).
- `--config` — path to `fiboard.toml` (default: next to the ledger).
- `--prefix` — serve under a URL sub-path behind a reverse proxy.
- `--python-path` — extra directory for plugin imports (repeatable).

## Docker

An image is published to the GitHub Container Registry:
`ghcr.io/jonahar/fiboard` (`latest` for releases, `edge` for the
current `main`). Mount your ledger directory read-only and publish the
port on localhost:

```bash
docker run -d --name fiboard \
  -p 127.0.0.1:8765:8765 \
  -v "$PWD/ledger:/ledger:ro" \
  ghcr.io/jonahar/fiboard:latest /ledger/ledger.beancount
```

Then open <http://127.0.0.1:8765>. The ledger path is the container
argument; any FiBoard CLI flags can precede it, e.g.
`--prefix /fiboard /ledger/main.beancount` to serve under a sub-path
behind a reverse proxy. `fiboard.toml` is read from next to the
ledger file inside the mount, as usual. A ready-made
[`docker-compose.yml`](docker-compose.yml) is in the repo root.

**Security:** FiBoard has no login yet. Inside the container it binds
all interfaces so the published port works; what protects it is how
you publish that port. Keep the `127.0.0.1:` host binding (or don't
publish the port at all and let a reverse proxy on the same Docker
network reach it), and put an authenticating proxy in front for
access from elsewhere — see "Behind a reverse proxy" below. Never
publish the port on a public interface as-is: anyone who can reach it
can read your ledger.

### Ledgers whose plugins need extra Python packages

The stock image contains only FiBoard's own dependencies. If your
ledger plugins import other packages, build a small derived image:

```dockerfile
FROM ghcr.io/jonahar/fiboard:latest
USER root
RUN pip install --no-cache-dir some-plugin-dependency
USER fiboard
```

and point FiBoard at your plugin code with `--python-path` (the
ledger directory is already on the path automatically), e.g. as the
container argument:
`--python-path /ledger /ledger/ledger.beancount`.

## Configuration

FiBoard reads an optional sidecar file, `fiboard.toml`, next to your main
ledger file. If it doesn't exist, defaults apply. Four top-level
settings are supported, all optional, plus the dashboard widgets
declared further below:

```toml
default_page = "dashboard"   # dashboard | balance-sheet | income-statement | holdings | journal
theme = "calm"               # calm | terminal | editorial
show_zero_balance_accounts = false
show_closed_accounts = false
```

The theme is one of three presets: `calm` (light, warm sage — the
default), `terminal` (dark, monospace, phosphor green), and
`editorial` (white, hairlines, Swiss red accent). Individual colors
can't be overridden. The `theme` key sets the default; each user can
also pick a theme from the bottom of the sidebar, and that choice is
remembered in their browser (localStorage) and wins over the default.

Invalid config is reported as a diagnostic in the UI rather than silently
ignored. `--config <path>` overrides discovery. Secrets never go in this
file.

## Dashboard

The Dashboard page has a built-in **Overview** — net worth over time
(market vs. book value; the gap is unrealized gain) and income vs.
expenses per period. Each chart has its own period (6M–All) and
granularity (monthly/yearly) controls in its header — net worth
defaults to 5Y monthly, income vs. expenses to 12M monthly — while
currency and as-of apply to the whole page. Below it is a
**Custom** section you declare yourself in `fiboard.toml`. Custom
widgets are declarative: no code, just a selection, a grouping, and a
chart form. Grouping can follow your account structure or metadata you
annotate in the ledger (`open`/`commodity` directives), with a fallback
chain when a value may live in either place:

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
`commodity-metadata:<key>` — a list is a fallback chain, first
non-empty wins. Widgets also accept explicit `groups`
(`[{label, accounts}]`, unmatched → "Other"), `labels` (rename raw
values), `value = "absolute"`, `conversion = "cost"`, a `currency`
override, `limit` (for `top`), and `range`/`granularity`/`measure`
(for `series`/`bars`). A widget with invalid config renders as an
error card and a diagnostic; it never breaks the rest of the page.
See [docs/extensions.md](docs/extensions.md) for the full vocabulary
and its limits.

## Behind a reverse proxy

FiBoard has no login yet, so for server deployment put it behind a
reverse proxy that handles authentication, and keep FiBoard itself
bound to localhost (the default) so the proxy is the only way in —
`--allow-insecure-remote` is not needed for this setup, and anyone who
can reach the FiBoard port directly would bypass the proxy, so don't
expose it.

To mount FiBoard on a sub-path of a shared origin (for example
`https://example.com/fiboard/`), start it with `--prefix`:

```bash
uv run fiboard --prefix /fiboard path/to/your-ledger.beancount
```

The whole app — pages, assets, API, redirects — then lives under
`/fiboard/*`, and nothing is served outside the prefix. The proxy must
forward the path **unchanged** (no stripping): FiBoard expects to see
the full prefixed path, the same contract as Fava's `--prefix`. With
nginx, for example:

```nginx
# Bare /fiboard (no trailing slash) -> /fiboard/
location = /fiboard {
    return 307 /fiboard/;
}

location /fiboard/ {
    # Authentication goes here: auth_basic, auth_request, an SSO
    # module, or whatever your proxy provides. The proxy is the gate.
    proxy_pass http://127.0.0.1:8765;  # no URI part: path forwarded as-is
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```

Redirects FiBoard emits are path-only, so they stay correct behind a
TLS-terminating proxy; sending `X-Forwarded-Proto`/`Host` as above is
still good practice for logs and future absolute URLs. Without
`--prefix`, FiBoard serves at the origin root exactly as before, which
also works behind a proxy on its own subdomain.

## Architecture

```
Ledger files ──▶ Python core ──▶ versioned JSON API ──▶ React SPA
                 Beancount 3 as    snapshot ID on        Calm design,
                 a library behind  every response        URL state
                 an adapter
```

- **Backend:** Python, FastAPI + Pydantic. Beancount itself does parsing,
  booking, balancing, plugins, and validation — FiBoard never
  reimplements Beancount semantics. Money crosses the API as decimal
  strings, never floats.
- **Frontend:** React + TypeScript + Vite, TanStack Router/Query/Virtual,
  Tailwind design tokens. The TypeScript API client types are generated
  from the backend's OpenAPI schema; a check script fails on drift.
- **Snapshot consistency:** every API response carries the ID of the
  ledger snapshot it was computed from, so a report and its drill-down
  always agree.
- **Conversion semantics** (cost vs. market vs. units, price lookup,
  missing-price handling, period boundaries) are specified in
  [docs/adr/0001-conversion-semantics.md](docs/adr/0001-conversion-semantics.md).

## Development

```bash
uv sync                      # backend + dev dependencies
cd frontend && npm install   # frontend dependencies
```

Run the backend with a fixture ledger and the frontend dev server (which
proxies `/api` to the backend):

```bash
uv run fiboard fixtures/multi.beancount --port 8765
cd frontend && npm run dev
```

Checks (all of them, as CI runs):

```bash
./scripts/check.sh
```

That runs backend tests (`pytest`), lint (`ruff`), typecheck (`mypy`),
frontend typecheck/tests/build, and the OpenAPI client drift check.

Note: the server serves the pre-built frontend from
`src/fiboard/static/` (not in git), so after pulling frontend changes
re-run `./scripts/build-frontend.sh` — `git pull` alone does not
rebuild it. Backend-only changes need only a restart.

## Roadmap

- **Now:** read-only MVP — dashboard with declarative custom widgets,
  balance sheet, income statement, holdings basics, commodities/prices,
  journal explorer, conversion controls, diagnostics, file-watch refresh,
  Docker image on GHCR, PyPI releases via Trusted Publishing.
- **Next:** documents, error workflows;
  optional single-password login.
- **Later:** saved views, BQL query console, Python + custom-frontend
  extensions with a versioned SDK (declarative dashboards are Tier 1;
  see [docs/extensions.md](docs/extensions.md)), and — as its own design
  project — editing/import.

## Contributing

Issues and pull requests are welcome. Please keep changes slice-sized,
include tests, and make `./scripts/check.sh` pass. For anything touching
report math, add a fixture ledger case and state the expected numbers.

## License

[MIT](LICENSE)
