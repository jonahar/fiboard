# Configuration

FiBoard reads an optional sidecar file, `fiboard.toml`, next to your main
ledger file. If it doesn't exist, defaults apply. Four top-level settings
are supported, all optional, plus the dashboard widgets described in
[dashboard.md](dashboard.md):

```toml
default_page = "dashboard"   # dashboard | balance-sheet | income-statement | holdings | journal
theme = "calm"               # calm | terminal | editorial
show_zero_balance_accounts = false
show_closed_accounts = false
```

- `default_page` — where `/` redirects.
- `theme` — the default theme, one of three presets: `calm` (light, warm
  sage — the default), `terminal` (dark, monospace, phosphor green), and
  `editorial` (white, hairlines, Swiss red accent). Individual colors
  can't be overridden. Each user can also pick a theme from the bottom of
  the sidebar; that choice is remembered in their browser (localStorage)
  and wins over the default.
- `show_zero_balance_accounts` / `show_closed_accounts` — include
  zero-balance / closed accounts in report trees. The two are
  independent: a zero account closed by the report date shows with
  `show_closed_accounts` alone (even if it closed before the report
  period), a zero account still open shows with
  `show_zero_balance_accounts` alone, and an account opened after
  the report date/period end never shows. Non-zero accounts always
  show.

Invalid config — unknown keys, wrong types, unknown values — is reported
as a diagnostic in the UI rather than silently ignored, with the default
used in its place. `--config <path>` overrides discovery. Secrets never
go in this file.

## Command-line options

```
fiboard [--host HOST] [--port PORT] [--config PATH]
         [--prefix /fiboard] [--python-path DIR]
         [--allow-insecure-remote] [--version] LEDGER
fiboard --demo
```

- `--host` / `--port` — bind address (default `127.0.0.1:8765`).
  Binding a non-localhost interface is refused unless you pass
  `--allow-insecure-remote`: FiBoard has no login yet, so anyone who can
  reach the port can read your ledger. Prefer a reverse proxy (see
  [deployment.md](deployment.md)).
- `--config` — path to `fiboard.toml` (default: next to the ledger).
- `--prefix` — serve under a URL sub-path behind a reverse proxy.
- `--python-path` — extra directory for plugin imports (repeatable).
- `--demo` — serve a generated sample ledger (three years of fictional
  finances, dates relative to today) instead of your own; takes no
  ledger argument and includes its own dashboard config.
- `--version` — print the version and exit.

## Ledgers with Python plugins

Beancount plugins (`plugin "plugins.my_checks"`) are imported by name, so
their package must be on Python's module search path. FiBoard adds your
ledger file's own directory automatically, which covers plugins sitting
next to the ledger. If your plugins live elsewhere — for example a
`plugins/` package at your ledger repo root, with the ledger in a
subdirectory — point FiBoard at that root:

```bash
uvx fiboard --python-path ~/my-ledger ~/my-ledger/ledger/main.beancount
# equivalently:
PYTHONPATH=~/my-ledger uvx fiboard ~/my-ledger/ledger/main.beancount
```

`--python-path` is repeatable. If a plugin still fails to import, FiBoard
skips it, keeps rendering the reports, and shows a banner on every page
saying so — a skipped plugin can change the numbers, so it never hides
behind the diagnostics count. The full `LoadError` is on the diagnostics
page; check the path first.
