<p align="center">
  <img src="https://raw.githubusercontent.com/jonahar/fiboard/main/docs/assets/logo.svg" alt="FiBoard logo" width="112" />
</p>

<h1 align="center">FiBoard</h1>

<p align="center">
  <strong>Your Beancount dashboard.</strong><br />
  A modern, local-first web UI for
  <a href="https://beancount.github.io/docs/">Beancount</a> ledgers.
</p>

<p align="center">
  <a href="https://github.com/jonahar/fiboard/actions/workflows/ci.yml"><img src="https://github.com/jonahar/fiboard/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://pypi.org/project/fiboard/"><img src="https://img.shields.io/pypi/v/fiboard.svg" alt="PyPI version" /></a>
  <a href="https://github.com/jonahar/fiboard/pkgs/container/fiboard"><img src="https://img.shields.io/badge/Docker-ghcr.io-2496ED?logo=docker&logoColor=white" alt="Docker image on GHCR" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT license" /></a>
</p>

FiBoard runs against a ledger file on your own machine. It has no
accounts and sends no telemetry. It provides a dashboard, balance sheet,
income statement, holdings, commodities, and a journal explorer. It is
read-only: your ledger file stays the source of truth, and FiBoard never
modifies it.

![FiBoard balance sheet](https://raw.githubusercontent.com/jonahar/fiboard/main/docs/assets/screenshot.png)


## Features

- **Dashboard** — net worth (market vs. book) and income vs. expenses
  charts, each with its own period and granularity controls, plus custom
  widgets you declare in TOML: allocations, tables, top-N, series, and
  bars grouped by account structure or ledger metadata.
- **Balance sheet & income statement** — sortable by amount at every
  account level. The income statement covers any period — year to date,
  a whole month picked from a calendar, the last 12 months, all time, or
  a custom range — and filters by tag, so you can see just one project
  or trip. It also shows income and expenses broken down by category as
  two-layer donuts for the selected period: categories in the inner
  ring, their sub-accounts in the outer ring, with hover tooltips naming
  every slice. Every total drills down into the journal.
- **Holdings** — your portfolio as of any date: cost basis, market
  value, and unrealized gain per position, sortable by any column.
- **Commodities** — a reference catalog of every commodity in the
  ledger: metadata, latest prices, and a price-history chart per
  commodity.
- **Journal explorer** — filtering by account and tag, with the filters
  in the URL so views are linkable.
- **Conversion you can see** — market / cost / units mode and target
  currency are always on screen, amounts are decimal-exact, inverse and
  cross-rates resolve automatically, and missing prices show up as
  warnings on a diagnostics page instead of quietly skewing a total.
- **File-watch refresh** — FiBoard notices when the ledger file changes
  and offers a refresh.
- **Three preset themes** — `calm` (light), `terminal` (dark), and
  `editorial` (print) — picked from the sidebar or set as the default in
  config.

## Quickstart

From PyPI (Python ≥ 3.11; the web UI is bundled, no Node needed):

```bash
uvx fiboard path/to/your-ledger.beancount
# or, to install it permanently:
pipx install fiboard
fiboard path/to/your-ledger.beancount
```

No ledger handy? `uvx fiboard --demo` serves a generated sample ledger
(three years of fictional finances in USD, EUR and ILS) so you can look
around first.

With Docker (image: `ghcr.io/jonahar/fiboard`, `latest` for releases,
`edge` for `main`):

```bash
docker run -d --name fiboard \
  -p 127.0.0.1:8765:8765 \
  -v "$PWD/ledger:/ledger:ro" \
  ghcr.io/jonahar/fiboard:latest /ledger/ledger.beancount
```

Then open <http://127.0.0.1:8765>. A ready-made
[`docker-compose.yml`](docker-compose.yml) is in the repo root; see
[docs/deployment.md](docs/deployment.md) for the security model,
plugin dependencies, and reverse-proxy setup.

From source (Python ≥ 3.11, [uv](https://docs.astral.sh/uv/), Node ≥ 20
for the one-time frontend build):

```bash
git clone https://github.com/jonahar/fiboard.git
cd fiboard
./scripts/build-frontend.sh
uv run fiboard fixtures/multi.beancount   # bundled example ledger
```

## Configuration

An optional `fiboard.toml` next to your ledger sets the defaults —
everything is optional, and invalid values are reported as diagnostics:

```toml
default_page = "dashboard"   # dashboard | balance-sheet | income-statement | holdings | journal
theme = "calm"               # calm | terminal | editorial
show_zero_balance_accounts = false
show_closed_accounts = false

[[dashboard.widgets]]
type = "allocation"
title = "By category"
accounts = ["Assets"]
group_by = ["account-metadata:category", "commodity-metadata:category"]
```

See [docs/configuration.md](docs/configuration.md) for all settings, CLI
options, and plugin paths, and [docs/dashboard.md](docs/dashboard.md)
for the full widget vocabulary.

## Documentation

- [Configuration](docs/configuration.md) — `fiboard.toml`, CLI flags,
  Beancount plugins
- [Dashboard](docs/dashboard.md) — overview charts and custom widgets
- [Deployment](docs/deployment.md) — Docker, security, reverse proxies
  (`--prefix`)
- [Architecture](docs/architecture.md) — how the parts fit together
- [Extensions](docs/extensions.md) — declarative dashboards today,
  planned tiers
- [Conversion semantics](docs/adr/0001-conversion-semantics.md) — the
  conversion rules

## Development

```bash
uv sync                      # backend + dev dependencies
cd frontend && npm install   # frontend dependencies
uv run fiboard fixtures/multi.beancount --port 8765
cd frontend && npm run dev   # frontend dev server, proxies /api
./scripts/check.sh           # tests, lint, typecheck, drift check (as CI)
```

The server serves the pre-built frontend from `src/fiboard/static/` (not
in git), so after pulling frontend changes re-run
`./scripts/build-frontend.sh`; backend-only changes need only a restart.

## Contributing

Issues and pull requests are welcome. Please keep changes small and focused,
include tests, and make `./scripts/check.sh` pass. For anything touching
report math, add a fixture ledger case and state the expected numbers.

## License

[MIT](LICENSE) © Jona Harris
