# ADR 0001: Conversion and valuation semantics

Status: accepted, December 2026.

Report math is the product. This ADR pins down what every number in
FiBoard means, so the UI, the API, and future extensions cannot drift
apart. If a case is not covered here, FiBoard must fail loudly
(diagnostic + incomplete total), never guess.

## Amounts and positions

- All money is `Decimal` end to end. The JSON API carries amounts as
  decimal strings. Floats never represent money.
- A *position* is (units, commodity, optional cost). Cost is the per-unit
  acquisition price and its currency, as booked by Beancount. FiBoard
  aggregates postings into positions; it never re-books lots. Booking
  method behavior (FIFO, STRICT, etc.) is whatever Beancount applied when
  loading the ledger.
- One exception (amended December 2026): a balance-account reduction
  booked *without* a cost spec — the classic case is an option expiring
  worthless, `-1 OPT @ 0 USD` with no `{}` — is matched against open
  lots oldest-first (FIFO), after spending any cost-less balance of the
  same commodity in the account. Beancount leaves such a reduction as a
  separate cost-less position next to the lot it closed, which would
  otherwise show as a phantom holding and keep its cost basis in
  cost-mode totals forever. Reductions that do specify a cost consume
  the matching lot first, then any cost-less balance of the commodity,
  then other lots FIFO. Flow accounts (Income/Expenses/Equity) are
  never lot-matched.
- Signed convention follows Beancount postings: debits positive, credits
  negative. Reports present liability/equity/income magnitudes as
  positive numbers in totals, with the accounting identity stated in the
  API response.

## Conversion modes

Every report request names a mode and (except for units) a target
currency. The mode is always visible in the UI; in the URL it appears
once changed from the default (`market` is omitted until then). The
income statement UI offers market and units only; the API also accepts
cost.

- **units** — no conversion. Each account node lists raw positions per
  commodity. There is no single total; totals are per-commodity.
- **cost** — a position is valued at `units × cost` in the cost currency,
  then converted to the target currency at the valuation date. Positions
  without cost in a face-value currency (plain cash holdings) are valued
  at face amount and converted. Face-value currencies are the operating
  currencies, every ISO 4217 currency (except the precious metals,
  bond-market units, and the XTS/XXX codes), and any commodity declared
  a currency via `type`/`asset-class` metadata on its commodity
  directive (`currency`/`cash`); a commodity declared a security that
  way (`security`/`stock`/`equity`) is never face-value, even if its
  code is an ISO currency code. A cost-less position in any other
  commodity (e.g. gifted shares booked without a `{cost}`) is valued at
  market value in cost/book figures too — an explicit assumption, not a
  silent one: Diagnostics warns per account and commodity, and cost-mode
  reports carry the same warning. Booking an explicit cost (including
  `{0 USD}` for a genuinely zero basis) silences it. This answers "what
  did I put in, in today's target currency terms" — FX movement on the
  cost basis is included, market movement of the asset is not, except
  for cost-less positions under the assumption above.
- **market** — a position is valued at `units × price` where price is
  looked up as of the valuation date (below), then converted to the
  target currency. Currency positions convert at the FX rate as of the
  valuation date.

The default target currency is the ledger's first `operating_currency`.
Conversion choices offered are the ledger's operating currencies only
(amended 21 Dec 2026): any priced commodity would also convert via cross
rates, but offering every ticker/points commodity as a target is noise.
The API still honors an explicit non-operating target in a URL.

## Price lookup

- Prices come from Beancount `price` directives in the loaded ledger
  (including plugin-generated ones). No external price fetching.
- For a valuation date D, the price of commodity C in currency X is the
  latest directive dated ≤ D. Directives after D are never used
  (no look-ahead).
- If no direct C→X price exists, FiBoard searches the price graph:
  inverse rates (X→C) and cross rates through intermediate currencies
  (e.g. ACME→USD→EUR), using each leg's latest price ≤ D. The shortest
  path wins; ties go to the path whose oldest leg is newest (a fresh
  cross beats a stale one), then alphabetical path order. A direct
  price is preferred over the inverse for the same leg. The path used
  is reported as information (not a warning) on the diagnostics page
  when it is not direct — inverse conversions included: cross-rates
  are normal, intended conversion. The diagnostics page evaluates only
  the default view (balance sheet, today, market, default currency),
  so paths used by other reports, dates, or currencies are not listed
  there.
- **Missing price:** the position cannot be valued. It is excluded from
  the numeric total, the total is flagged `incomplete: true`, and a
  warning names the commodity, account, and valuation date. The
  unconverted position is also shown as a residual next to the total
  (e.g. "1,000 ILS + 10 XYZ") on the holding account and every
  ancestor row, so what is missing is visible where it lives.
  Excluding
  silently would produce a confident wrong number; that is the one
  failure mode this project refuses.
- **Old price:** the newest usable price is used however old it is,
  without a warning. Month-end pricing is normal, and a years-old price
  usually means a residual balance; warning about it is noise that
  drowns the warnings that matter. Price dates stay visible where they
  are relevant (e.g. holdings).

## Dates and periods

- Balance sheet `as_of` is inclusive: all entries dated ≤ `as_of`.
  Valuation date = `as_of`.
- Income statement period is inclusive at both ends: entries with
  `from ≤ date ≤ to`. Valuation date for conversion = `to`.
  (Income converted at period-end rates is a deliberate, documented
  simplification; per-transaction-date conversion may be added as an
  explicit mode later, never as a silent change.)
- Dashboard trailing periods (6m/12m/2y/5y) start the day after the
  same date that many months before `as_of`, inclusive. Buckets are
  calendar-aligned and the first bucket is clipped to the period
  start, so flow totals are identical at monthly and yearly
  granularity (monthly shows a partial first month mid-period).
- The balance sheet includes a net-income line (income minus expenses,
  all entries ≤ `as_of`) so that
  `assets = liabilities + equity + net income` holds even when the
  ledger has not been closed into equity.

## Snapshots and invalidation

- A snapshot is one load of the ledger: entries, errors, options, and the
  set of files read (main file + every include Beancount read, including
  option-only ones, + the `fiboard.toml` candidate path whether or not
  it exists yet, + local plugin module files). Its ID is a hash of
  those files' paths and contents; config defaults and CLI choices are
  not hashed. Creating or deleting `fiboard.toml`, editing an
  option-only include, or editing local plugin code therefore marks
  the snapshot stale, and reload re-imports local plugin modules from
  disk (installed packages stay cached).
- Every successful `/api/v1/…` response carries `snapshot_id` (error
  and static responses do not). A report and its journal drill-down
  computed from the same snapshot always agree.
- File watching is stat-based polling of the snapshot's file set. When
  any file's mtime/size changes, status reports `stale: true` and the UI
  shows a Refresh button. Reload happens only on explicit user action
  (or process start). Config and snapshot swap as one atomic pair: a
  reload that raises (e.g. the ledger path became unreadable) keeps the
  previous pair serving and reports the failure, while a reload that
  produces load errors still replaces the snapshot and surfaces the
  errors as diagnostics; it never keeps serving the old numbers as if
  current.

## Errors

- Beancount load errors (parse errors, plugin failures, balance
  assertion failures, invalid directives) are diagnostics with severity,
  message, and source file/line where available. The app still serves
  reports from whatever entries loaded, with the diagnostics visible.
- Invalid `fiboard.toml` entries are diagnostics; only the invalid
  entries fall back to defaults — valid settings and widgets still
  apply — and the diagnostic says so explicitly.
