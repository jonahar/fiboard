"""Ledger core: Beancount adapter, conversion, reports, journal.

All Beancount-specific types are confined to this module. The rest of the
app sees plain dataclasses/dicts with Decimal amounts. Semantics follow
docs/adr/0001-conversion-semantics.md.
"""

from __future__ import annotations

import hashlib
import heapq
import importlib.util
import os
import re
import sys
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from decimal import Context, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

os.environ.setdefault("BEANCOUNT_DISABLE_LOAD_CACHE", "1")

from beancount import loader  # noqa: E402
from beancount.core import data  # noqa: E402

ZERO = Decimal(0)


def dec_str(value: Decimal) -> str:
    """Decimal to plain string, no exponent, no trailing-zero noise beyond scale."""
    if value == 0:
        return "0"
    # normalize() under the default context rounds past 28 significant
    # digits; widen it so serialization stays exact at any magnitude.
    context = Context(prec=max(28, len(value.as_tuple().digits) + 2))
    return format(value.normalize(context), "f")


@dataclass
class Diagnostic:
    severity: str  # "error" | "warning"
    kind: str
    message: str
    filename: str | None = None
    lineno: int | None = None
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "kind": self.kind,
            "message": self.message,
            "filename": self.filename,
            "lineno": self.lineno,
            "detail": self.detail,
        }


@dataclass
class Position:
    units: Decimal
    commodity: str
    cost_number: Decimal | None = None
    cost_currency: str | None = None


class PriceBook:
    """Latest-price lookup with inverse/cross rates, no look-ahead."""

    def __init__(self, entries: list[Any]) -> None:
        self._prices: dict[tuple[str, str], list[tuple[date, Decimal]]] = defaultdict(list)
        self.currencies: set[str] = set()
        for entry in entries:
            if (
                isinstance(entry, data.Price)
                and entry.amount is not None
                and entry.amount.number is not None
            ):
                self._prices[(entry.currency, entry.amount.currency)].append(
                    (entry.date, entry.amount.number)
                )
                self.currencies.add(entry.currency)
                self.currencies.add(entry.amount.currency)
        for series in self._prices.values():
            # Stable sort by date only: same-date directives keep load
            # order, so the last one wins (a correction), not the max.
            series.sort(key=lambda point: point[0])
        self._neighbors: dict[str, set[str]] = defaultdict(set)
        for base, quote in self._prices:
            self._neighbors[base].add(quote)
            self._neighbors[quote].add(base)
        self._cache: dict[tuple[str, str, date], tuple[Decimal, date, list[str]] | None] = {}

    def _direct(self, base: str, quote: str, on: date) -> tuple[Decimal, date] | None:
        series = self._prices.get((base, quote))
        if not series:
            return None
        best: tuple[date, Decimal] | None = None
        for price_date, value in series:
            if price_date <= on:
                best = (price_date, value)
            else:
                break
        if best is None:
            return None
        # A zero price is a real price (e.g. an expired option written
        # down to 0), not a missing one.
        return best[1], best[0]

    def rate(
        self, base: str, quote: str, on: date
    ) -> tuple[Decimal, date, list[str]] | None:
        """Units of `quote` per 1 `base` as of `on`, oldest leg date, path.

        Shortest path wins; ties go to the path whose oldest leg is
        newest (a fresh cross beats a stale one), then alphabetical
        path order for determinism. A direct price is preferred over
        the inverse for the same leg.
        """
        if base == quote:
            return Decimal(1), on, [base]
        key = (base, quote, on)
        if key in self._cache:
            return self._cache[key]
        # Dijkstra over (path length, -oldest leg date, path): the
        # first time `quote` is popped, its path is optimal. The
        # graph is commodities, not postings, and results are cached
        # per (base, quote, date), so this stays cheap.
        heap: list[tuple[int, int, tuple[str, ...], Decimal, date]] = [
            (0, -on.toordinal(), (base,), Decimal(1), on)
        ]
        best: dict[str, tuple[int, int, tuple[str, ...]]] = {
            base: (0, -on.toordinal(), (base,))
        }
        result: tuple[Decimal, date, list[str]] | None = None
        while heap:
            length, _neg_oldest, path, acc, oldest = heapq.heappop(heap)
            current = path[-1]
            if best.get(current) != (length, -oldest.toordinal(), path):
                continue  # stale heap entry, superseded by a better path
            if current == quote:
                result = (acc, oldest, list(path))
                break
            for nxt in sorted(self._neighbors.get(current, ())):
                if nxt in path:
                    continue
                direct = self._direct(current, nxt, on)
                if direct is not None:
                    leg_rate, leg_date = direct
                else:
                    inverse = self._direct(nxt, current, on)
                    if inverse is None or inverse[0] == 0:
                        # No inverse of a zero price.
                        continue
                    leg_rate, leg_date = Decimal(1) / inverse[0], inverse[1]
                new_oldest = min(oldest, leg_date)
                new_path = path + (nxt,)
                priority = (length + 1, -new_oldest.toordinal(), new_path)
                if nxt not in best or priority < best[nxt]:
                    best[nxt] = priority
                    heapq.heappush(
                        heap, (*priority, acc * leg_rate, new_oldest)
                    )
        self._cache[key] = result
        return result


# ISO 4217 alphabetic codes (list one, published 2026-09-17) whose
# cost-less balances are plain cash at face value in cost mode — a
# currency balance is money itself, so converting it at the FX rate is
# not a cost-basis assumption. Excluded: the precious metals (XAG, XAU,
# XPD, XPT — commodities with a meaningful cost basis), the bond-market
# units (XBA–XBD), the testing code XTS, and XXX ("no currency").
# Withdrawn codes (e.g. HRK) are not listed; a ledger still holding one
# declares it a currency via commodity metadata (see
# Snapshot.face_value_currencies).
ISO_4217_CURRENCIES = frozenset(
    [
        "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT",
        "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD",
        "CAD", "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNY", "COP", "COU", "CRC", "CUP",
        "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP",
        "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF",
        "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR",
        "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD",
        "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN",
        "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN",
        "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD",
        "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN", "SVC", "SYP",
        "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX",
        "USD", "USN", "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAD",
        "XAF", "XCD", "XCG", "XDR", "XOF", "XPF", "XSU", "XUA", "YER", "ZAR", "ZMW", "ZWG",
    ]
)


def missing_cost_basis_message(
    units: Decimal, commodity: str, account: str | None
) -> str:
    where = f" in {account}" if account else ""
    return (
        f"{dec_str(units)} {commodity}{where} has no recorded cost basis; "
        "cost/book values assume market value. "
        "Add a {cost} to the booking if the cost is known."
    )


@dataclass
class ConversionWarning:
    # "missing-price" | "missing-cost-basis" (warnings) | "cross-rate" (info)
    kind: str
    commodity: str
    target: str
    message: str
    account: str | None = None

    @property
    def severity(self) -> str:
        # Cross-rates are normal, intended conversion; they are reported
        # for transparency, not as warnings.
        return "info" if self.kind == "cross-rate" else "warning"

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "severity": self.severity,
            "commodity": self.commodity,
            "target": self.target,
            "message": self.message,
            "account": self.account,
        }


class Converter:
    def __init__(
        self,
        prices: PriceBook,
        mode: str,
        target: str,
        on: date,
        face_value_currencies: Collection[str] = (),
    ) -> None:
        self.prices = prices
        self.mode = mode  # "market" | "cost" | "units"
        self.target = target
        self.on = on
        # Cash in a face-value currency is face value in cost mode;
        # a cost-less position in anything else is valued at market
        # by assumption, which the warning below makes visible.
        self.face_value_currencies = frozenset(face_value_currencies)
        # Keyed by (kind, commodity, target, account): missing-price
        # warnings are per account (the ADR requires naming it), while
        # cross/inverse info carries no account and dedups per pair.
        self.warnings: dict[tuple[str, str, str, str], ConversionWarning] = {}

    def _warn(self, warning: ConversionWarning) -> None:
        key = (warning.kind, warning.commodity, warning.target, warning.account or "")
        self.warnings.setdefault(key, warning)

    def _convert_amount(
        self, amount: Decimal, currency: str, account: str | None = None
    ) -> Decimal | None:
        if currency == self.target:
            return amount
        found = self.prices.rate(currency, self.target, self.on)
        if found is None:
            where = f" in {account}" if account else ""
            self._warn(
                ConversionWarning(
                    "missing-price",
                    currency,
                    self.target,
                    f"No price for {currency} in {self.target} on or before {self.on}"
                    f"{where}; affected amounts are excluded from totals.",
                    account=account,
                )
            )
            return None
        rate, _leg_date, path = found
        if len(path) > 2:
            self._warn(
                ConversionWarning(
                    "cross-rate",
                    currency,
                    self.target,
                    f"{currency} converted to {self.target} via {' → '.join(path)}.",
                )
            )
        elif self.prices._direct(currency, self.target, self.on) is None:
            # Single leg, but only the inverse price exists: still not
            # direct, so the ADR wants it reported as information.
            self._warn(
                ConversionWarning(
                    "cross-rate",
                    currency,
                    self.target,
                    f"{currency} converted to {self.target} via the inverse "
                    f"of the {self.target} price in {currency}.",
                )
            )
        return amount * rate

    def base_amount(self, position: Position) -> tuple[Decimal, str]:
        """The (amount, currency) this mode tries to convert: cost basis
        in cost mode when the position has one, else the units
        themselves. When conversion fails, this is exactly the
        unconvertible residual — in cost mode that is the cost amount
        in the cost currency, not the commodity units."""
        if self.mode == "cost" and position.cost_number is not None:
            return (
                position.units * position.cost_number,
                position.cost_currency or self.target,
            )
        # market mode, or cost mode without cost basis: face/market value
        return position.units, position.commodity

    def value(
        self, position: Position, account: str | None = None
    ) -> Decimal | None:
        """Converted value, or None if unvaluable / units mode."""
        if self.mode == "units":
            return None
        if (
            self.mode == "cost"
            and position.cost_number is None
            and position.units != 0
            and position.commodity not in self.face_value_currencies
        ):
            self._warn(
                ConversionWarning(
                    "missing-cost-basis",
                    position.commodity,
                    self.target,
                    missing_cost_basis_message(
                        position.units, position.commodity, account
                    ),
                    account=account,
                )
            )
        amount, currency = self.base_amount(position)
        return self._convert_amount(amount, currency, account)


@dataclass(frozen=True)
class AccountRoots:
    """The five account roots, honoring Beancount's ``name_assets`` /
    ``name_liabilities`` / ``name_equity`` / ``name_income`` /
    ``name_expenses`` options. API field names stay
    assets/liabilities/etc.; these are the actual account names."""

    assets: str = "Assets"
    liabilities: str = "Liabilities"
    equity: str = "Equity"
    income: str = "Income"
    expenses: str = "Expenses"

    @property
    def balance(self) -> tuple[str, str]:
        """Roots whose postings are balance positions (lots)."""
        return (self.assets, self.liabilities)

    @property
    def credit(self) -> frozenset[str]:
        """Roots with a credit-normal sign (displayed negated)."""
        return frozenset({self.liabilities, self.equity, self.income})

    def as_dict(self) -> dict[str, str]:
        return {
            "assets": self.assets,
            "liabilities": self.liabilities,
            "equity": self.equity,
            "income": self.income,
            "expenses": self.expenses,
        }


@dataclass
class Snapshot:
    ledger_path: Path
    entries: list[Any]
    errors: list[Any]
    options: dict[str, Any]
    files: list[Path]
    snapshot_id: str
    prices: PriceBook = field(init=False)
    accounts_open: dict[str, date] = field(default_factory=dict)
    accounts_closed: dict[str, date] = field(default_factory=dict)
    # Metadata from `open` directives, by account (filename/lineno stripped).
    account_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Metadata from `commodity` directives, by commodity.
    commodity_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    transactions: list[Any] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.prices = PriceBook(self.entries)
        for entry in self.entries:
            if isinstance(entry, data.Open):
                self.accounts_open.setdefault(entry.account, entry.date)
                meta = {
                    key: value
                    for key, value in (entry.meta or {}).items()
                    if key not in ("filename", "lineno") and not key.startswith("__")
                }
                if meta:
                    self.account_meta.setdefault(entry.account, meta)
            elif isinstance(entry, data.Close):
                self.accounts_closed[entry.account] = entry.date
            elif isinstance(entry, data.Commodity):
                meta = {
                    key: value
                    for key, value in (entry.meta or {}).items()
                    if key not in ("filename", "lineno") and not key.startswith("__")
                }
                if meta:
                    self.commodity_meta.setdefault(entry.currency, meta)
            elif isinstance(entry, data.Transaction):
                self.transactions.append(entry)
        self.transactions.sort(key=lambda t: (t.date, t.meta.get("lineno", 0)))

    @property
    def roots(self) -> AccountRoots:
        defaults = AccountRoots()
        values: dict[str, str] = {}
        for field_name in ("assets", "liabilities", "equity", "income", "expenses"):
            raw = self.options.get(f"name_{field_name}")
            # A root is a single account component; anything else in the
            # option cannot be a root accounts actually live under.
            if isinstance(raw, str) and raw.strip() and ":" not in raw.strip():
                values[field_name] = raw.strip()
            else:
                values[field_name] = getattr(defaults, field_name)
        return AccountRoots(**values)

    @property
    def title(self) -> str:
        return str(self.options.get("title") or self.ledger_path.name)

    @property
    def operating_currencies(self) -> list[str]:
        currencies = self.options.get("operating_currency") or []
        return list(currencies)

    @property
    def tags(self) -> list[str]:
        return sorted({tag for txn in self.transactions for tag in (txn.tags or set())})

    @property
    def default_currency(self) -> str:
        if self.operating_currencies:
            return self.operating_currencies[0]
        return "USD"

    @property
    def face_value_currencies(self) -> frozenset[str]:
        """Commodities whose cost-less balances are plain cash at face
        value in cost mode, so they never raise the missing-cost-basis
        warning: the operating currencies (or the default currency
        when none are declared), every ISO 4217 currency, and any
        commodity the ledger declares a currency via ``type`` /
        ``asset-class`` metadata on its commodity directive — minus
        any commodity declared a security that way, which wins over
        the ISO list (a COP stock is not the Colombian peso) and
        over a conflicting currency declaration. Neither key is a
        Beancount standard; both are widespread conventions, with
        ``currency``/``cash`` and ``security``/``stock``/``equity``
        as the recognized values."""
        face = set(self.operating_currencies or [self.default_currency])
        face |= ISO_4217_CURRENCIES
        for commodity, meta in self.commodity_meta.items():
            declared = {
                str(meta[key]).strip().lower()
                for key in ("type", "asset-class", "asset_class")
                if isinstance(meta.get(key), str)
            }
            if declared & {"security", "stock", "equity"}:
                face.discard(commodity)
            elif declared & {"currency", "cash"}:
                face.add(commodity)
        return frozenset(face)

    def diagnostics(self) -> list[Diagnostic]:
        result: list[Diagnostic] = []
        for error in self.errors:
            source = getattr(error, "source", {}) or {}
            message = str(getattr(error, "message", error))
            kind = type(error).__name__
            detail = None
            # A plugin that fails to import is skipped by Beancount and the
            # reports render without it — which can change the numbers, so
            # it gets its own kind (the UI banners it) and a clean message
            # instead of Beancount's raw traceback.
            plugin = re.match(r'Error importing "([^"]+)"', message)
            if plugin:
                kind = "PluginLoadError"
                detail = message
                message = (
                    f'Plugin "{plugin.group(1)}" could not be imported and '
                    "was skipped, so these reports may differ from the full "
                    "ledger. If the plugin lives outside the ledger's "
                    "directory, restart FiBoard with --python-path "
                    "pointing at the directory that contains it."
                )
            result.append(
                Diagnostic(
                    severity="error",
                    kind=kind,
                    message=message,
                    filename=source.get("filename"),
                    lineno=source.get("lineno"),
                    detail=detail,
                )
            )
        result.extend(self._missing_cost_basis_diagnostics())
        return result

    def _missing_cost_basis_diagnostics(self) -> list[Diagnostic]:
        """Warn per account+commodity with a net cost-less balance in a
        balance account (assets/liabilities roots), for commodities
        that are not face-value currencies. Cost/book values keep
        assuming market value — the warning only makes that visible.
        Evaluated over the whole loaded snapshot, like the load
        diagnostics above; lot matching is the reports' own, so a
        position netted to zero does not warn."""
        by_account = aggregate_positions(
            self.transactions,
            roots=self.roots.balance,
            balance_roots=self.roots.balance,
        )
        result = []
        for account in sorted(by_account):
            positions = sorted(by_account[account].items())
            for (commodity, cost_number, _cost_currency), units in positions:
                if (
                    cost_number is None
                    and units != 0
                    and commodity not in self.face_value_currencies
                ):
                    result.append(
                        Diagnostic(
                            severity="warning",
                            kind="missing-cost-basis",
                            message=missing_cost_basis_message(
                                units, commodity, account
                            ),
                        )
                    )
        return result

    def file_signatures(self) -> dict[str, tuple[int, int]]:
        signatures: dict[str, tuple[int, int]] = {}
        for path in self.files:
            try:
                stat = path.stat()
                signatures[str(path)] = (stat.st_mtime_ns, stat.st_size)
            except OSError:
                signatures[str(path)] = (-1, -1)
        return signatures


def _local_module_files(roots: list[Path]) -> dict[str, Path]:
    """Imported modules living under the ledger/plugin roots, by name.

    These are the user's plugin code (and its local helpers); FiBoard's
    own package is never included."""
    found: dict[str, Path] = {}
    for name, module in list(sys.modules.items()):
        if name == "__main__" or name.split(".", 1)[0] == "fiboard":
            continue
        filename = getattr(module, "__file__", None)
        if not filename:
            continue
        path = Path(filename).resolve()
        if any(path.is_relative_to(root) for root in roots):
            found[name] = path
    return found


def load_snapshot(
    ledger_path: Path,
    extra_files: list[Path] | None = None,
    python_paths: list[Path] | None = None,
) -> Snapshot:
    # Beancount plugins are imported by name, so their package must be on
    # sys.path. The ledger file's own directory is added automatically
    # (the common layout: plugins next to the ledger); callers can add
    # more roots (e.g. a repo root containing a plugins/ package) via
    # python_paths / --python-path, and PYTHONPATH is honored as usual.
    roots = [ledger_path.resolve().parent, *(python_paths or [])]
    roots = [path.resolve() for path in roots]
    for path in roots:
        path_entry = str(path)
        if path_entry not in sys.path:
            sys.path.insert(0, path_entry)
    # Evict already-imported local modules so a reload re-imports plugin
    # code from disk instead of running the cached copy. Installed
    # packages (outside the roots) stay cached.
    for name, path in _local_module_files(roots).items():
        del sys.modules[name]
        # A same-size edit within one second would otherwise reuse the
        # cached bytecode (its validation is mtime-seconds + size).
        cache_dir = path.parent / "__pycache__"
        if cache_dir.is_dir():
            for cached in cache_dir.glob(f"{path.stem}.*.pyc"):
                cached.unlink(missing_ok=True)
    importlib.invalidate_caches()
    entries, errors, options = loader.load_file(str(ledger_path))
    files: dict[str, Path] = {str(ledger_path): ledger_path}
    # Every file Beancount read, including option-only includes that
    # produce no entries.
    for filename in options.get("include") or []:
        files.setdefault(str(filename), Path(filename))
    for entry in entries:
        filename = (getattr(entry, "meta", None) or {}).get("filename")
        if filename:
            files.setdefault(filename, Path(filename))
    for error in errors:
        filename = (getattr(error, "source", {}) or {}).get("filename")
        if filename:
            files.setdefault(filename, Path(filename))
    # Plugin code is part of the snapshot: editing it marks stale and
    # changes the snapshot ID. Local modules imported during the load
    # (plugin + helpers) are watched; a plugin that failed to import
    # gets its candidate paths watched so creating it marks stale.
    for path in _local_module_files(roots).values():
        files.setdefault(str(path), path)
    for plugin in options.get("plugin") or []:
        name = plugin[0] if isinstance(plugin, (tuple, list)) else str(plugin)
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            spec = None
        if spec is not None and spec.origin and spec.origin.endswith(".py"):
            origin = Path(spec.origin)
            files.setdefault(str(origin), origin)
        elif spec is None:
            relative = Path(*name.split("."))
            for root in roots:
                for candidate in (
                    root / relative.with_suffix(".py"),
                    root / relative / "__init__.py",
                ):
                    files.setdefault(str(candidate), candidate)
    for extra in extra_files or []:
        files.setdefault(str(extra), extra)
    digest = hashlib.sha256()
    for path in sorted(files.values(), key=str):
        digest.update(str(path).encode())
        try:
            digest.update(path.read_bytes())
        except OSError:
            digest.update(b"<missing>")
    return Snapshot(
        ledger_path=ledger_path,
        entries=list(entries),
        errors=list(errors),
        options=dict(options),
        files=sorted(files.values(), key=str),
        snapshot_id=digest.hexdigest()[:16],
    )


# ---------------------------------------------------------------------------
# Aggregation and report trees
# ---------------------------------------------------------------------------

PositionKey = tuple[str, Decimal | None, str | None]



@dataclass
class _Lot:
    cost_number: Decimal
    cost_currency: str | None
    lot_date: date
    units: Decimal
    seq: int


class LotBook:
    """Chronological lot matching for balance positions, keyed by an
    arbitrary hashable (account, or (account, tag) for dashboard widgets).

    Beancount happily books a reduction with no cost spec — the classic
    case is an option expiring worthless, recorded as ``-1 OPT @ 0 USD``
    with no ``{}``. Plain aggregation then leaves a phantom ``+1 OPT
    {cost}`` lot next to a ``-1 OPT`` cost-less position: net units zero,
    but holdings still shows the lot and cost-mode totals still carry its
    cost basis. So cost-less reductions here consume lots, oldest first
    (FIFO), after spending any cost-less balance of the same commodity
    (plain cash in the account is spent before cost lots of that
    currency). Reductions that do specify a cost consume the matching
    lot first, then any cost-less balance, then other lots FIFO; any
    excess becomes a negative lot
    at the specified cost (a short). Augmentations symmetrically close
    negative lots / cost-less shorts before opening a new lot.
    """

    def __init__(self) -> None:
        self._lots: dict[tuple[Any, str], list[_Lot]] = defaultdict(list)
        self._costless: dict[tuple[Any, str], Decimal] = defaultdict(Decimal)
        self._seq = 0

    def _consume(
        self,
        book_key: tuple[Any, str],
        amount: Decimal,
        *,
        sign: int,
        match: tuple[Decimal, str | None, date | None] | None = None,
        only_match: bool = False,
    ) -> Decimal:
        """Reduce lots whose units have ``sign`` toward zero by up to
        ``amount`` (positive), oldest first. With ``match``, lots at that
        cost are consumed before the rest (only those, with
        ``only_match``). Returns the unconsumed rest."""
        lots = [lot for lot in self._lots[book_key] if lot.units * sign > 0]
        if match is not None:
            cost_number, cost_currency, lot_date = match
            if only_match:
                lots = [
                    lot
                    for lot in lots
                    if lot.cost_number == cost_number
                    and lot.cost_currency == cost_currency
                ]
            lots.sort(
                key=lambda lot: (
                    not (
                        lot.cost_number == cost_number
                        and lot.cost_currency == cost_currency
                    ),
                    lot.lot_date != lot_date,
                    lot.lot_date,
                    lot.seq,
                )
            )
        else:
            lots.sort(key=lambda lot: (lot.lot_date, lot.seq))
        remaining = amount
        for lot in lots:
            if remaining <= 0:
                break
            take = min(abs(lot.units), remaining)
            lot.units -= sign * take
            remaining -= take
        return remaining

    def _add_lot(
        self,
        book_key: tuple[Any, str],
        units: Decimal,
        cost_number: Decimal,
        cost_currency: str | None,
        lot_date: date,
    ) -> None:
        for lot in self._lots[book_key]:
            if (
                lot.cost_number == cost_number
                and lot.cost_currency == cost_currency
                and lot.lot_date == lot_date
            ):
                lot.units += units
                return
        self._seq += 1
        self._lots[book_key].append(
            _Lot(cost_number, cost_currency, lot_date, units, self._seq)
        )

    def add(
        self,
        key: Any,
        commodity: str,
        units: Decimal,
        *,
        cost_number: Decimal | None = None,
        cost_currency: str | None = None,
        lot_date: date | None = None,
        on: date,
    ) -> None:
        if units == 0:
            return
        book_key = (key, commodity)
        if cost_number is None:
            if units > 0:
                # Close shorts booked at cost before adding to the
                # cost-less balance (e.g. shares received back).
                remaining = self._consume(book_key, units, sign=-1)
                if remaining > 0:
                    self._costless[book_key] += remaining
            else:
                remaining = -units
                # Spend the cost-less balance (cash) first, then lots.
                take = min(max(self._costless[book_key], ZERO), remaining)
                self._costless[book_key] -= take
                remaining = self._consume(book_key, remaining - take, sign=1)
                if remaining > 0:
                    self._costless[book_key] -= remaining
            return
        effective_date = lot_date or on
        if units > 0:
            remaining = self._consume(
                book_key,
                units,
                sign=-1,
                match=(cost_number, cost_currency, lot_date),
            )
            if remaining > 0 and self._costless[book_key] < 0:
                take = min(-self._costless[book_key], remaining)
                self._costless[book_key] += take
                remaining -= take
            if remaining > 0:
                self._add_lot(
                    book_key, remaining, cost_number, cost_currency, effective_date
                )
        else:
            # A specified-cost reduction closes its matching lot first;
            # then any cost-less balance of the commodity (symmetry with
            # cost-less reductions, so +10 cost-less then -10 {cost}
            # nets to zero instead of leaving both sides standing);
            # then other lots FIFO; excess is a short at the cost.
            remaining = self._consume(
                book_key,
                -units,
                sign=1,
                match=(cost_number, cost_currency, lot_date),
                only_match=True,
            )
            if remaining > 0:
                take = min(max(self._costless[book_key], ZERO), remaining)
                self._costless[book_key] -= take
                remaining -= take
            if remaining > 0:
                remaining = self._consume(book_key, remaining, sign=1)
            if remaining > 0:
                self._add_lot(
                    book_key, -remaining, cost_number, cost_currency, effective_date
                )

    def positions(self) -> dict[tuple[Any, str, Decimal | None, str | None], Decimal]:
        """Current positions keyed by (key, commodity, cost, cost currency),
        lots at the same cost merged across lot dates."""
        result: dict[tuple[Any, str, Decimal | None, str | None], Decimal] = (
            defaultdict(Decimal)
        )
        for (key, commodity), lots in self._lots.items():
            for lot in lots:
                if lot.units != 0:
                    result[(key, commodity, lot.cost_number, lot.cost_currency)] += (
                        lot.units
                    )
        for (key, commodity), units in self._costless.items():
            if units != 0:
                result[(key, commodity, None, None)] += units
        return dict(result)


def aggregate_positions(
    transactions: list[Any],
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    roots: tuple[str, ...] | None = None,
    tag: str | None = None,
    balance_roots: tuple[str, ...] = ("Assets", "Liabilities"),
) -> dict[str, dict[PositionKey, Decimal]]:
    """Positions by account as of ``date_to``. Balance-root postings
    go through chronological lot matching (see LotBook) so a cost-less
    reduction closes lots instead of leaving a phantom position; flow
    accounts (Income/Expenses/Equity) aggregate plainly."""
    by_account: dict[str, dict[PositionKey, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    book = LotBook()
    for txn in transactions:
        if date_from is not None and txn.date < date_from:
            continue
        if date_to is not None and txn.date > date_to:
            continue
        if tag and tag.lstrip("#") not in (txn.tags or set()):
            continue
        for posting in txn.postings:
            account = posting.account
            root = account.split(":", 1)[0]
            if roots is not None and root not in roots:
                continue
            if posting.units is None or posting.units.number is None:
                continue
            cost_number = posting.cost.number if posting.cost else None
            cost_currency = posting.cost.currency if posting.cost else None
            if root in balance_roots:
                book.add(
                    account,
                    posting.units.currency,
                    posting.units.number,
                    cost_number=cost_number,
                    cost_currency=cost_currency,
                    lot_date=posting.cost.date if posting.cost else None,
                    on=txn.date,
                )
            else:
                key: PositionKey = (posting.units.currency, cost_number, cost_currency)
                by_account[account][key] += posting.units.number
    for (account, commodity, cost_number, cost_currency), units in (
        book.positions().items()
    ):
        by_account[account][(commodity, cost_number, cost_currency)] += units
    return by_account


@dataclass
class TreeNode:
    account: str
    children: dict[str, TreeNode] = field(default_factory=dict)
    positions: list[Position] = field(default_factory=list)
    total: Decimal | None = None
    incomplete: bool = False
    units_totals: dict[str, Decimal] = field(default_factory=dict)
    residuals: dict[str, Decimal] = field(default_factory=dict)


def build_tree(
    by_account: dict[str, dict[PositionKey, Decimal]],
    roots: tuple[str, ...],
    converter: Converter,
    *,
    all_accounts: set[str] | None = None,
) -> list[TreeNode]:
    nodes: dict[str, TreeNode] = {}

    def ensure(account: str) -> TreeNode:
        if account not in nodes:
            nodes[account] = TreeNode(account=account)
            if ":" in account:
                parent = ensure(account.rsplit(":", 1)[0])
                parent.children[account] = nodes[account]
        return nodes[account]

    for root in roots:
        ensure(root)
    for account in sorted(by_account):
        node = ensure(account)
        for (commodity, cost_number, cost_currency), units in sorted(
            by_account[account].items(), key=lambda item: item[0][0]
        ):
            if units != 0:
                node.positions.append(Position(units, commodity, cost_number, cost_currency))
    if all_accounts:
        for account in sorted(all_accounts):
            if account.split(":", 1)[0] in roots:
                ensure(account)

    def compute(node: TreeNode) -> None:
        total = ZERO
        incomplete = False
        units_totals: dict[str, Decimal] = defaultdict(Decimal)
        residuals: dict[str, Decimal] = defaultdict(Decimal)
        for position in node.positions:
            units_totals[position.commodity] += position.units
            value = converter.value(position, node.account)
            if converter.mode != "units":
                if value is None:
                    incomplete = True
                    amount, currency = converter.base_amount(position)
                    residuals[currency] += amount
                else:
                    total += value
        for child in node.children.values():
            compute(child)
            for commodity, amount in child.units_totals.items():
                units_totals[commodity] += amount
            for commodity, amount in child.residuals.items():
                residuals[commodity] += amount
            if converter.mode != "units":
                if child.total is not None:
                    total += child.total
                incomplete = incomplete or child.incomplete
        node.units_totals = dict(units_totals)
        node.residuals = dict(residuals)
        node.total = None if converter.mode == "units" else total
        node.incomplete = incomplete

    result = [nodes[root] for root in roots]
    for node in result:
        compute(node)
    return result


def prune_tree(
    nodes: list[TreeNode],
    *,
    show_zero: bool,
    show_closed: bool,
    opened: dict[str, date],
    closed: dict[str, date],
    as_of: date,
) -> list[TreeNode]:
    """Drop accounts the report window/flags exclude. ``as_of`` is
    the window end (balance-sheet date / income period end).

    The flags are independent: a zero account closed by ``as_of``
    shows iff ``show_closed`` (even if it closed before the window —
    the flag opts into seeing closed accounts), a zero account still
    open at ``as_of`` shows iff ``show_zero``, and an account opened
    after ``as_of`` never shows. Non-zero accounts always show, and
    ancestors of shown accounts are retained."""
    def is_zero(node: TreeNode) -> bool:
        if node.total is not None:
            return node.total == 0 and not node.incomplete
        return all(amount == 0 for amount in node.units_totals.values())

    def keep(node: TreeNode) -> bool:
        node.children = {k: v for k, v in node.children.items() if keep(v)}
        if node.children:
            return True
        opened_date = opened.get(node.account)
        if opened_date is not None and opened_date > as_of:
            return False
        if not is_zero(node):
            return True
        closed_date = closed.get(node.account)
        if closed_date is not None and closed_date <= as_of:
            return show_closed
        return show_zero

    return [node for node in nodes if keep(node) or node.children]


def serialize_node(
    node: TreeNode,
    converter: Converter,
    sign: int = 1,
    credit_roots: frozenset[str] = AccountRoots().credit,
) -> dict[str, Any]:
    if node.account in credit_roots:
        sign = -1
    return {
        "account": node.account,
        "name": node.account.rsplit(":", 1)[-1],
        "total": dec_str(sign * node.total) if node.total is not None else None,
        "currency": converter.target if converter.mode != "units" else None,
        "incomplete": node.incomplete,
        "units": [
            {"commodity": commodity, "amount": dec_str(amount)}
            for commodity, amount in sorted(node.units_totals.items())
            if amount != 0
        ],
        "residuals": [
            {"commodity": commodity, "amount": dec_str(sign * amount)}
            for commodity, amount in sorted(node.residuals.items())
            if amount != 0
        ],
        "children": [
            serialize_node(child, converter, sign, credit_roots)
            for child in sorted(node.children.values(), key=lambda c: c.account)
        ],
    }


def _signed_total(
    by_account: dict[str, dict[PositionKey, Decimal]], converter: Converter
) -> tuple[Decimal | None, bool]:
    if converter.mode == "units":
        return None, False
    total = ZERO
    incomplete = False
    for account, positions in by_account.items():
        for (commodity, cost_number, cost_currency), units in positions.items():
            if units == 0:
                continue
            value = converter.value(
                Position(units, commodity, cost_number, cost_currency), account
            )
            if value is None:
                incomplete = True
            else:
                total += value
    return total, incomplete


def balance_sheet(
    snapshot: Snapshot,
    *,
    as_of: date,
    mode: str,
    currency: str,
    show_zero: bool,
    show_closed: bool,
) -> dict[str, Any]:
    converter = Converter(snapshot.prices, mode, currency, as_of,
        face_value_currencies=snapshot.face_value_currencies)
    account_roots = snapshot.roots
    roots = (account_roots.assets, account_roots.liabilities, account_roots.equity)
    by_account = aggregate_positions(
        snapshot.transactions, date_to=as_of, roots=roots,
        balance_roots=account_roots.balance,
    )
    all_accounts = set(snapshot.accounts_open) if (show_zero or show_closed) else None
    tree = build_tree(by_account, roots, converter, all_accounts=all_accounts)
    tree = prune_tree(
        tree, show_zero=show_zero, show_closed=show_closed,
        opened=snapshot.accounts_open, closed=snapshot.accounts_closed,
        as_of=as_of,
    )
    income_by_account = aggregate_positions(
        snapshot.transactions, date_to=as_of,
        roots=(account_roots.income, account_roots.expenses),
        balance_roots=account_roots.balance,
    )
    income_signed, income_incomplete = _signed_total(income_by_account, converter)
    present = {node.account for node in tree}
    for root in roots:
        if root not in present:
            empty = TreeNode(account=root)
            empty.total = None if mode == "units" else ZERO
            tree.append(empty)
    tree.sort(key=lambda n: roots.index(n.account))
    signed: dict[str, Decimal | None] = {}
    for root in roots:
        subset = {a: p for a, p in by_account.items() if a.split(":", 1)[0] == root}
        signed[root], _ = _signed_total(subset, converter)
    assets = signed.get(account_roots.assets)
    liabilities = signed.get(account_roots.liabilities)
    equity = signed.get(account_roots.equity)
    net_income = -income_signed if income_signed is not None else None
    totals = {
        "net_worth": (
            dec_str(assets + liabilities)
            if assets is not None and liabilities is not None
            else None
        ),
        "assets": dec_str(assets) if assets is not None else None,
        "liabilities": dec_str(-liabilities) if liabilities is not None else None,
        "equity": dec_str(-equity) if equity is not None else None,
        "net_income": dec_str(net_income) if net_income is not None else None,
        "currency": currency if mode != "units" else None,
        "incomplete": income_incomplete or any(n.incomplete for n in tree),
    }
    return {
        "snapshot_id": snapshot.snapshot_id,
        "as_of": as_of.isoformat(),
        "conversion": mode,
        "currency": currency,
        "sections": [
            serialize_node(node, converter, credit_roots=account_roots.credit)
            for node in tree
        ],
        "totals": totals,
        "warnings": [w.as_dict() for w in converter.warnings.values()],
    }


def income_statement(
    snapshot: Snapshot,
    *,
    date_from: date,
    date_to: date,
    mode: str,
    currency: str,
    show_zero: bool,
    show_closed: bool,
    tag: str | None = None,
) -> dict[str, Any]:
    converter = Converter(snapshot.prices, mode, currency, date_to,
        face_value_currencies=snapshot.face_value_currencies)
    account_roots = snapshot.roots
    roots = (account_roots.income, account_roots.expenses)
    # Same semantics as the journal tag filter: exact match, a leading
    # "#" is optional. Only tagged transactions' postings count.
    normalized_tag = (tag.lstrip("#") if tag else None) or None
    by_account = aggregate_positions(
        snapshot.transactions, date_from=date_from, date_to=date_to,
        roots=roots, tag=normalized_tag, balance_roots=account_roots.balance,
    )
    all_accounts = set(snapshot.accounts_open) if (show_zero or show_closed) else None
    tree = build_tree(by_account, roots, converter, all_accounts=all_accounts)
    tree = prune_tree(
        tree, show_zero=show_zero, show_closed=show_closed,
        opened=snapshot.accounts_open, closed=snapshot.accounts_closed,
        as_of=date_to,
    )
    present = {node.account for node in tree}
    for root in roots:
        if root not in present:
            empty = TreeNode(account=root)
            empty.total = None if mode == "units" else ZERO
            tree.append(empty)
    tree.sort(key=lambda n: roots.index(n.account))
    signed = {}
    for root in roots:
        subset = {a: p for a, p in by_account.items() if a.split(":", 1)[0] == root}
        signed[root], _ = _signed_total(subset, converter)
    income = signed.get(account_roots.income)
    expenses = signed.get(account_roots.expenses)
    net = None
    if income is not None and expenses is not None:
        net = -income - expenses
    return {
        "snapshot_id": snapshot.snapshot_id,
        "from": date_from.isoformat(),
        "to": date_to.isoformat(),
        "tag": normalized_tag,
        "conversion": mode,
        "currency": currency,
        "sections": [
            serialize_node(node, converter, credit_roots=account_roots.credit)
            for node in tree
        ],
        "totals": {
            "income": dec_str(-income) if income is not None else None,
            "expenses": dec_str(expenses) if expenses is not None else None,
            "net": dec_str(net) if net is not None else None,
            "currency": currency if mode != "units" else None,
            "incomplete": any(n.incomplete for n in tree),
        },
        "warnings": [w.as_dict() for w in converter.warnings.values()],
    }


def _round6(value: Decimal) -> str:
    """Per-unit amounts (average cost, price): 6dp is plenty, exact totals
    are computed from unrounded values."""
    try:
        return dec_str(value.quantize(Decimal("0.000001")))
    except InvalidOperation:
        # Absurd magnitude: quantize overflows the decimal context.
        # Degrade to the exact value instead of failing the report.
        return dec_str(value)


def _converted_total(
    lots: list[Position], converter: Converter, account: str | None = None
) -> Decimal | None:
    total = ZERO
    for lot in lots:
        value = converter.value(lot, account)
        if value is None:
            return None
        total += value
    return total


def holdings(snapshot: Snapshot, *, as_of: date, currency: str) -> dict[str, Any]:
    """Asset positions with a cost basis, grouped by
    account/commodity/cost currency, with cost basis, market value, and
    unrealized gain in the target currency. Assets root only: cost-bearing
    postings elsewhere (e.g. income offsets for granted shares) are not
    holdings. Unvaluable rows carry nulls plus a conversion warning —
    never a silently absorbed zero."""
    cost_converter = Converter(snapshot.prices, "cost", currency, as_of,
        face_value_currencies=snapshot.face_value_currencies)
    market_converter = Converter(snapshot.prices, "market", currency, as_of,
        face_value_currencies=snapshot.face_value_currencies)
    by_account = aggregate_positions(
        snapshot.transactions, date_to=as_of, roots=(snapshot.roots.assets,),
        balance_roots=snapshot.roots.balance,
    )
    groups: dict[tuple[str, str, str], list[Position]] = defaultdict(list)
    for account, positions in by_account.items():
        for (commodity, cost_number, cost_currency), units in positions.items():
            if units == 0 or cost_number is None:
                continue
            groups[(account, commodity, cost_currency or currency)].append(
                Position(units, commodity, cost_number, cost_currency)
            )
    rows: list[dict[str, Any]] = []
    total_cost = ZERO
    total_market = ZERO
    # Gain is computed only over rows where both sides exist; mixing
    # populations (unpriced cost in, its market value out) would
    # present a fake loss.
    paired_cost = ZERO
    paired_market = ZERO
    has_paired = False
    incomplete = False
    for (account, commodity, cost_currency), lots in groups.items():
        units = sum((lot.units for lot in lots), ZERO)
        if units == 0:
            continue
        cost_basis_native = sum(
            (lot.units * (lot.cost_number or ZERO) for lot in lots), ZERO
        )

        cost_basis = _converted_total(lots, cost_converter, account)
        market_value = _converted_total(lots, market_converter, account)
        gain = (
            market_value - cost_basis
            if market_value is not None and cost_basis is not None
            else None
        )
        gain_percent = (
            (gain / abs(cost_basis) * 100).quantize(Decimal("0.01"))
            if gain is not None and cost_basis
            else None
        )
        price = (
            snapshot.prices.rate(commodity, cost_currency, as_of)
            if commodity != cost_currency
            else None
        )
        if cost_basis is None or market_value is None:
            incomplete = True
        if cost_basis is not None:
            total_cost += cost_basis
        if market_value is not None:
            total_market += market_value
        if cost_basis is not None and market_value is not None:
            paired_cost += cost_basis
            paired_market += market_value
            has_paired = True
        rows.append(
            {
                "account": account,
                "commodity": commodity,
                "units": dec_str(units),
                "cost_currency": cost_currency,
                "average_cost": _round6(cost_basis_native / units),
                "price": _round6(price[0]) if price else None,
                "price_date": price[1].isoformat() if price else None,
                "cost_basis": dec_str(cost_basis) if cost_basis is not None else None,
                "market_value": (
                    dec_str(market_value) if market_value is not None else None
                ),
                "gain": dec_str(gain) if gain is not None else None,
                "gain_percent": (
                    dec_str(gain_percent) if gain_percent is not None else None
                ),
                "lots": [
                    {
                        "units": dec_str(lot.units),
                        "cost_per_unit": dec_str(lot.cost_number or ZERO),
                    }
                    for lot in sorted(lots, key=lambda lot: lot.cost_number or ZERO)
                ],
                "_sort": market_value,
            }
        )
    rows.sort(
        key=lambda r: (
            r["_sort"] is None,
            -r["_sort"] if r["_sort"] is not None else ZERO,
            r["account"],
            r["commodity"],
        )
    )
    for row in rows:
        del row["_sort"]
    total_gain = paired_market - paired_cost if has_paired else None
    warnings = {
        **cost_converter.warnings,
        **market_converter.warnings,
    }
    return {
        "snapshot_id": snapshot.snapshot_id,
        "as_of": as_of.isoformat(),
        "currency": currency,
        "rows": rows,
        "totals": {
            "cost_basis": dec_str(total_cost),
            "market_value": dec_str(total_market),
            "gain": dec_str(total_gain) if total_gain is not None else None,
            "gain_percent": (
                dec_str((total_gain / abs(paired_cost) * 100).quantize(Decimal("0.01")))
                if total_gain is not None and paired_cost
                else None
            ),
            "currency": currency,
            "incomplete": incomplete,
        },
        "warnings": [w.as_dict() for w in warnings.values()],
    }


# ---------------------------------------------------------------------------
# Commodities and prices
# ---------------------------------------------------------------------------

def _commodity_names(snapshot: Snapshot) -> set[str]:
    names: set[str] = set()
    for entry in snapshot.entries:
        if isinstance(entry, data.Commodity):
            names.add(entry.currency)
        elif isinstance(entry, data.Price) and entry.amount is not None:
            names.add(entry.currency)
            names.add(entry.amount.currency)
    for txn in snapshot.transactions:
        for posting in txn.postings:
            if posting.units is not None and posting.units.currency:
                names.add(posting.units.currency)
    return names


def _price_series(
    snapshot: Snapshot, commodity: str
) -> dict[str, list[tuple[date, Decimal]]]:
    """Price history for `commodity` as base, grouped by quote currency.

    Directives only (including plugin-generated ones, which are ordinary
    loaded entries) — no inverse or cross-rate synthesis, so the history
    shows exactly what the ledger says. A zero price is a real price.
    """
    series: dict[str, list[tuple[date, Decimal]]] = {}
    for (base, quote), points in snapshot.prices._prices.items():
        if base == commodity:
            # Date only, stable: same-date points keep load order so
            # the last directive is the latest price, not the maximum.
            series[quote] = sorted(points, key=lambda point: point[0])
    return dict(sorted(series.items()))



def _commodity_summary(snapshot: Snapshot, commodity: str) -> dict[str, Any]:
    # Reference catalog only: metadata and prices. Positions belong to
    # Holdings (portfolio, as of a date), not here.
    series = _price_series(snapshot, commodity)
    all_dates = [d for points in series.values() for d, _ in points]
    return {
        "commodity": commodity,
        "meta": {
            key: _meta_value(value)
            for key, value in snapshot.commodity_meta.get(commodity, {}).items()
        },
        "latest_prices": [
            {
                "currency": quote,
                "amount": dec_str(points[-1][1]),
                "date": points[-1][0].isoformat(),
            }
            for quote, points in series.items()
            if points
        ],
        "price_count": sum(len(points) for points in series.values()),
        "first_price_date": min(all_dates).isoformat() if all_dates else None,
        "last_price_date": max(all_dates).isoformat() if all_dates else None,
    }


def commodities(snapshot: Snapshot) -> dict[str, Any]:
    """Every commodity seen in the ledger: commodity directives, price
    directives (either side), and posting units."""
    return {
        "snapshot_id": snapshot.snapshot_id,
        "commodities": [
            _commodity_summary(snapshot, name)
            for name in sorted(_commodity_names(snapshot))
        ],
    }


def commodity_detail(snapshot: Snapshot, commodity: str) -> dict[str, Any] | None:
    if commodity not in _commodity_names(snapshot):
        return None
    result = _commodity_summary(snapshot, commodity)
    result["snapshot_id"] = snapshot.snapshot_id
    result["price_history"] = [
        {
            "currency": quote,
            "points": [
                {"date": point_date.isoformat(), "amount": dec_str(amount)}
                for point_date, amount in points
            ],
        }
        for quote, points in _price_series(snapshot, commodity).items()
    ]
    return result


# ---------------------------------------------------------------------------
# Journal
# ---------------------------------------------------------------------------


def _meta_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return dec_str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def transaction_id(txn: Any) -> str:
    meta = txn.meta or {}
    raw = f"{meta.get('filename')}:{meta.get('lineno')}:{txn.date}:{txn.payee}:{txn.narration}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def serialize_transaction(txn: Any, *, detail: bool = False) -> dict[str, Any]:
    meta = {
        key: _meta_value(value)
        for key, value in (txn.meta or {}).items()
        if key not in ("filename", "lineno") and not key.startswith("__")
    }
    postings = []
    for posting in txn.postings:
        item: dict[str, Any] = {
            "account": posting.account,
            "amount": dec_str(posting.units.number)
            if posting.units is not None and posting.units.number is not None
            else None,
            "currency": posting.units.currency if posting.units is not None else None,
            "cost": None,
            "price": None,
            "flag": posting.flag,
        }
        if posting.cost is not None and posting.cost.number is not None:
            item["cost"] = {
                "amount": dec_str(posting.cost.number),
                "currency": posting.cost.currency,
                "date": posting.cost.date.isoformat() if posting.cost.date else None,
                "label": posting.cost.label,
            }
        if posting.price is not None and posting.price.number is not None:
            item["price"] = {
                "amount": dec_str(posting.price.number),
                "currency": posting.price.currency,
            }
        if detail:
            item["meta"] = {
                key: _meta_value(value)
                for key, value in (posting.meta or {}).items()
                if key not in ("filename", "lineno") and not key.startswith("__")
            }
        postings.append(item)
    return {
        "id": transaction_id(txn),
        "date": txn.date.isoformat(),
        "flag": txn.flag,
        "payee": txn.payee,
        "narration": txn.narration,
        "tags": sorted(txn.tags or []),
        "links": sorted(txn.links or []),
        "meta": meta,
        "postings": postings,
        "filename": (txn.meta or {}).get("filename"),
        "lineno": (txn.meta or {}).get("lineno"),
    }


def journal(
    snapshot: Snapshot,
    *,
    account: str | None = None,
    tag: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    # Whitespace-separated terms, all of which must match (in any order,
    # possibly in different fields) as case-insensitive substrings.
    terms = query.lower().split() if query else []
    matched: list[Any] = []
    for txn in reversed(snapshot.transactions):
        if date_from is not None and txn.date < date_from:
            continue
        if date_to is not None and txn.date > date_to:
            continue
        if tag and tag.lstrip("#") not in (txn.tags or set()):
            continue
        if account and not any(
            p.account == account or p.account.startswith(account + ":") for p in txn.postings
        ):
            continue
        if terms:
            haystack = " ".join(
                filter(
                    None,
                    [txn.payee, txn.narration]
                    + [p.account for p in txn.postings]
                    + sorted(txn.tags or []),
                )
            ).lower()
            if not all(term in haystack for term in terms):
                continue
        matched.append(txn)
    page = matched[offset : offset + limit]
    return {
        "snapshot_id": snapshot.snapshot_id,
        "total": len(matched),
        "limit": limit,
        "offset": offset,
        "transactions": [serialize_transaction(txn) for txn in page],
    }
