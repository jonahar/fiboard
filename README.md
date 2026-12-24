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
  <a href="https://pypi.org/project/fiboard/"><img src="https://img.shields.io/pypi/pyversions/fiboard.svg" alt="Python versions" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jonahar/fiboard.svg" alt="MIT license" /></a>
  <br />
  <img src="https://img.shields.io/badge/Beancount-3-4B8BBE" alt="Beancount 3" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&amp;logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&amp;logoColor=black" alt="React 19" />
  <img src="https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&amp;logoColor=white" alt="TypeScript" />
</p>

FiBoard runs against a ledger file on your own machine — no accounts, no
cloud, no telemetry — and does a few reports well: a dashboard, balance
sheet, income statement, holdings, commodities, and a journal explorer.
It is read-only: your ledger file stays the source of truth, and FiBoard
never modifies it.

![FiBoard balance sheet](https://raw.githubusercontent.com/jonahar/fiboard/main/docs/assets/screenshot.png)

> **Status: early development (alpha).** The read-only core works against
> fixture and real ledgers, including ledgers that use Beancount plugins.
> There is no password login yet — FiBoard binds localhost by default and
> expects an authenticating reverse proxy for anything beyond that. It is
> not an editor and not a Fava clone; feature parity is not the goal.

## Features

- **Dashboard** — net worth (market vs. book) and income vs. expenses
  charts, each with its own period and granularity controls, plus custom
  widgets you declare in TOML: allocations, tables, top-N, series, and
  bars grouped by account structure or ledger metadata. No code.
- **Balance sheet & income statement** — sortable by amount at every
  account level; the income statement also filters by tag, so you can see
  just one project or trip. Every total drills down into the journal.
- **Holdings** — cost basis, market value, and unrealized gain per
  position, sortable by any column.
- **Commodities** — metadata, held units, latest prices, and a
  price-history chart per commodity.
- **Journal explorer** — fast filtering by account and tag, with the
  filters living in the URL so every view is linkable.
- **Explicit about money** — conversion mode (market / cost / units) and
  target currency are always visible, amounts are decimal-exact end to
  end, and conversion resolves inverse and cross-rates when no direct
  price exists. Missing prices are warnings on a dedicated diagnostics
  page, never silently absorbed into a total.
- **Honest about degraded loads** — a plugin that can't be imported is
  skipped with a banner on every page, not hidden behind a count.
- **File-watch refresh** — FiBoard notices ledger changes and offers a
  refresh; it never reloads under you.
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
everything is optional, and invalid values surface as diagnostics rather
than being silently ignored:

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
- [Architecture](docs/architecture.md) — how the pieces fit together
- [Extensions](docs/extensions.md) — declarative dashboards today,
  planned tiers
- [Conversion semantics](docs/adr/0001-conversion-semantics.md) — the
  money-math contract

## Roadmap

- **Now:** read-only core — dashboard with declarative widgets, balance
  sheet, income statement, holdings, commodities/prices, journal,
  diagnostics, file-watch refresh, Docker image, PyPI releases.
- **Next:** documents, error workflows, optional single-password login.
- **Later:** saved views, a BQL query console, Python and
  custom-frontend extensions with a versioned SDK
  ([docs/extensions.md](docs/extensions.md)), and — as its own design
  project — editing/import.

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

Issues and pull requests are welcome. Please keep changes slice-sized,
include tests, and make `./scripts/check.sh` pass. For anything touching
report math, add a fixture ledger case and state the expected numbers.

## License

[MIT](LICENSE) © Jona Harris
