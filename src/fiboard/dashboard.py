"""Dashboard computation: built-in Overview + Tier 1 declarative widgets.

Semantics match the rest of FiBoard: conversion via core.Converter
(latest price on or before the valuation date, cross-rates allowed),
unconvertible amounts excluded and flagged incomplete, never silently
zeroed. Money leaves as decimal strings.
"""

from __future__ import annotations

import calendar
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from .config import WidgetConfig
from .core import ZERO, Converter, LotBook, Position, Snapshot, dec_str

_PERIOD_MONTHS = {"6m": 6, "12m": 12, "2y": 24, "5y": 60}
_BUCKET_MONTHS = {"monthly": 1, "yearly": 12}

# Custom series/bars widgets without their own range/granularity.
_WIDGET_DEFAULT_PERIOD = "12m"
_WIDGET_DEFAULT_GRANULARITY = "monthly"


def default_granularity(period: str) -> str:
    """Bucket size when the caller doesn't pick one: monthly up to 2y,
    yearly beyond (a bar chart of 60+ monthly buckets is unreadable)."""
    return "monthly" if period in ("6m", "12m", "2y") else "yearly"


@dataclass
class Bucket:
    start: date
    end: date
    label: str


def _add_months(day: date, months: int) -> date | None:
    """``day`` shifted by ``months``, or None when the result falls
    outside the representable date range (year 1..9999) — extreme
    as_of values must degrade gracefully, not 500."""
    total = day.year * 12 + (day.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    if not 1 <= year <= 9999:
        return None
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _bucket_start(day: date, granularity: str) -> date:
    if granularity == "monthly":
        return date(day.year, day.month, 1)
    return date(day.year, 1, 1)


def _bucket_label(start: date, granularity: str) -> str:
    if granularity == "monthly":
        return start.strftime("%b %Y")
    return str(start.year)


def make_buckets(
    period: str, granularity: str, as_of: date, first_date: date | None
) -> list[Bucket]:
    """Calendar-aligned buckets ending at as_of (last bucket is partial).

    A trailing period starts the day after the same date N months
    earlier (12m as of 2026-06-15 starts 2025-06-16). The first bucket
    is the calendar bucket containing that start, clipped to it, so
    flow totals cover exactly the trailing period at either
    granularity: monthly 12m has 13 buckets mid-month (a partial first
    month, 11 whole months, a partial last month), and its total
    matches yearly. Bucket ends (net-worth points) are calendar
    bucket ends, so the extra first bucket only adds an earlier
    balance point."""
    if period == "all":
        anchor = first_date or as_of
        period_start = None
    else:
        shifted = _add_months(as_of, -_PERIOD_MONTHS[period])
        # as_of near year 1: the trailing period starts before the
        # representable range, so it effectively starts at date.min.
        period_start = date.min if shifted is None else shifted + timedelta(days=1)
        anchor = period_start
    step = _BUCKET_MONTHS[granularity]
    buckets: list[Bucket] = []
    start = _bucket_start(anchor, granularity)
    while start <= as_of:
        next_start = _add_months(start, step)
        bucket_start = start
        if period_start is not None and not buckets:
            bucket_start = max(start, period_start)
        buckets.append(
            Bucket(
                start=bucket_start,
                end=as_of
                if next_start is None
                else min(next_start - timedelta(days=1), as_of),
                label=_bucket_label(start, granularity),
            )
        )
        if next_start is None:
            break
        start = next_start
    return buckets


def account_matches(pattern: str, account: str) -> bool:
    """Exact/subtree match, or glob where `*` matches one component
    (a trailing `*` matches the rest of the subtree)."""
    if "*" not in pattern:
        return account == pattern or account.startswith(pattern + ":")
    pattern_parts = pattern.split(":")
    account_parts = account.split(":")
    for index, part in enumerate(pattern_parts):
        if part == "*" and index == len(pattern_parts) - 1:
            return len(account_parts) >= len(pattern_parts)
        if index >= len(account_parts):
            return False
        if part != "*" and part != account_parts[index]:
            return False
    return len(account_parts) == len(pattern_parts)


def _meta_label(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    return text or None


def _resolve_source(
    source: str, snapshot: Snapshot, account: str, commodity: str, tag: str | None
) -> str | None:
    if source == "account":
        return account
    if source == "commodity":
        return commodity
    if source == "tag":
        return tag
    if source.startswith("account-metadata:"):
        key = source.removeprefix("account-metadata:")
        return _meta_label(snapshot.account_meta.get(account, {}).get(key))
    if source.startswith("commodity-metadata:"):
        key = source.removeprefix("commodity-metadata:")
        return _meta_label(snapshot.commodity_meta.get(commodity, {}).get(key))
    if source.startswith("account:"):
        spec = source.removeprefix("account:")
        parts = account.split(":")
        if "-" in spec:
            start, end = (int(part) for part in spec.split("-"))
            if start > len(parts):
                return None
            return ":".join(parts[start - 1 : end])
        index = int(spec)
        return parts[index - 1] if index <= len(parts) else None
    return None


def group_label(
    widget: WidgetConfig, snapshot: Snapshot, account: str, commodity: str, tag: str | None
) -> str:
    """Derived group label: explicit groups, else the group_by fallback
    chain (first non-empty source wins), else default_label. The labels
    map renames raw values to display values."""
    if widget.groups:
        for group in widget.groups:
            if any(account_matches(pattern, account) for pattern in group.accounts):
                return group.label
        return widget.default_label
    for source in widget.group_by:
        raw = _resolve_source(source, snapshot, account, commodity, tag)
        if raw:
            return widget.labels.get(raw, raw)
    return widget.default_label


# Aggregation key: (account, commodity, cost_number, cost_currency, tag).
# Tag is populated only when the tag source actually decides the group
# or filter label for this posting (group_by/filter_by are coalesce
# chains: an earlier non-empty source wins, and expanding by tag then
# would count the posting once per tag under the same label). When tag
# does decide grouping, a posting counts once per tag it carries —
# restricted to the widget's `tags` selection when one is set, and
# deduplicated when several tags map to the same display label.
_AggKey = tuple[str, str, Decimal | None, str | None, str | None]


def _selected(
    widget: WidgetConfig, snapshot: Snapshot, account: str, commodity: str, txn_tags: set[str]
) -> bool:
    patterns = widget.accounts if widget.accounts is not None else [snapshot.roots.assets]
    if not any(account_matches(pattern, account) for pattern in patterns):
        return False
    if widget.commodities and commodity not in widget.commodities:
        return False
    return not widget.tags or bool(txn_tags.intersection(widget.tags))


def _tag_decides(
    chain: list[str] | None, snapshot: Snapshot, account: str, commodity: str
) -> bool:
    """True when `tag` is in the source chain and every earlier source
    resolves empty for this posting, so the tag value is what the
    chain's label depends on."""
    if not chain or "tag" not in chain:
        return False
    earlier = chain[: chain.index("tag")]
    return all(
        not _resolve_source(source, snapshot, account, commodity, None)
        for source in earlier
    )


def _posting_keys(
    widget: WidgetConfig,
    snapshot: Snapshot,
    account: str,
    posting: Any,
    txn_tags: set[str],
) -> list[_AggKey]:
    commodity = posting.units.currency
    cost_number = posting.cost.number if posting.cost else None
    cost_currency = posting.cost.currency if posting.cost else None
    grouping_by_tag = not widget.groups and _tag_decides(
        widget.group_by, snapshot, account, commodity
    )
    filtering_by_tag = widget.filter_group is not None and _tag_decides(
        widget.filter_by, snapshot, account, commodity
    )
    if not grouping_by_tag and not filtering_by_tag:
        return [(account, commodity, cost_number, cost_currency, None)]
    tags: list[str | None] = list(sorted(txn_tags)) or [None]
    if grouping_by_tag and widget.tags:
        # The `tags` selection chose this posting; only the selected
        # tags may become groups, not every tag it happens to carry.
        tags = [tag for tag in tags if tag in widget.tags] or [None]
    # Several tags can collapse to one outcome (labels mapping, or a
    # filter that more than one tag passes while grouping elsewhere);
    # the posting must then count once, not once per tag. Keys that
    # fail the filter are kept as-is: they contribute nothing, and
    # dropping them would change balance lot matching.
    seen: set[str] = set()
    keys: list[_AggKey] = []
    for tag in tags:
        if _passes_filter(widget, snapshot, account, commodity, tag):
            label = group_label(widget, snapshot, account, commodity, tag)
            if label in seen:
                continue
            seen.add(label)
        keys.append((account, commodity, cost_number, cost_currency, tag))
    return keys


def _passes_filter(
    widget: WidgetConfig, snapshot: Snapshot, account: str, commodity: str, tag: str | None
) -> bool:
    if widget.filter_group is None or widget.filter_by is None:
        return True
    for source in widget.filter_by:
        raw = _resolve_source(source, snapshot, account, commodity, tag)
        if raw:
            return widget.labels.get(raw, raw) == widget.filter_group
    return widget.default_label == widget.filter_group


def _grouped_values(
    widget: WidgetConfig,
    snapshot: Snapshot,
    positions: dict[_AggKey, Decimal],
    converter: Converter,
) -> tuple[dict[str, Decimal], bool]:
    grouped: dict[str, Decimal] = defaultdict(Decimal)
    incomplete = False
    for (account, commodity, cost_number, cost_currency, tag), units in positions.items():
        if units == 0:
            continue
        if not _passes_filter(widget, snapshot, account, commodity, tag):
            continue
        value = converter.value(
            Position(units, commodity, cost_number, cost_currency), account
        )
        if value is None:
            incomplete = True
            continue
        if widget.value == "absolute":
            value = abs(value)
        grouped[group_label(widget, snapshot, account, commodity, tag)] += value
    return dict(grouped), incomplete


def _rows(
    widget: WidgetConfig, grouped: dict[str, Decimal]
) -> tuple[list[dict[str, Any]], Decimal]:
    items = [(label, amount) for label, amount in grouped.items() if amount != 0]
    if widget.filter_group is not None and widget.filter_by is None:
        items = [(label, amount) for label, amount in items if label == widget.filter_group]
    total = sum((amount for _, amount in items), ZERO)
    items.sort(key=lambda item: (-abs(item[1]), item[0]))
    if widget.limit is not None:
        items = items[: widget.limit]
    rows = [
        {
            "label": label,
            "amount": dec_str(amount),
            "percent": dec_str((amount / total * 100).quantize(Decimal("0.01")))
            if total != 0
            else None,
        }
        for label, amount in items
    ]
    return rows, total


class _BalanceBook:
    """Balance positions with the same lot matching as the reports
    (core.LotBook), so a cost-less reduction closes lots here too instead
    of leaving a phantom position in book-value totals. The tag is part
    of the book key: a posting counted under several tags matches lots
    within each tag separately, mirroring plain per-tag aggregation.
    Flow accounts aggregate plainly."""

    def __init__(self, balance_roots: tuple[str, str]) -> None:
        self._balance_roots = balance_roots
        self._book = LotBook()
        self._plain: dict[_AggKey, Decimal] = defaultdict(Decimal)

    def add_posting(
        self, account: str, tag: str | None, posting: Any, on: date
    ) -> None:
        cost_number = posting.cost.number if posting.cost else None
        cost_currency = posting.cost.currency if posting.cost else None
        if account.split(":", 1)[0] in self._balance_roots:
            self._book.add(
                (account, tag),
                posting.units.currency,
                posting.units.number,
                cost_number=cost_number,
                cost_currency=cost_currency,
                lot_date=posting.cost.date if posting.cost else None,
                on=on,
            )
        else:
            key: _AggKey = (
                account,
                posting.units.currency,
                cost_number,
                cost_currency,
                tag,
            )
            self._plain[key] += posting.units.number

    def positions(self) -> dict[_AggKey, Decimal]:
        result: dict[_AggKey, Decimal] = defaultdict(Decimal, self._plain)
        for ((account, tag), commodity, cost_number, cost_currency), units in (
            self._book.positions().items()
        ):
            result[(account, commodity, cost_number, cost_currency, tag)] += units
        return dict(result)


def _balance_positions(
    widget: WidgetConfig, snapshot: Snapshot, as_of: date
) -> dict[_AggKey, Decimal]:
    book = _BalanceBook(snapshot.roots.balance)
    for txn in snapshot.transactions:
        if txn.date > as_of:
            break
        txn_tags = set(txn.tags or set())
        for posting in txn.postings:
            if posting.units is None or posting.units.number is None:
                continue
            if not _selected(widget, snapshot, posting.account, posting.units.currency, txn_tags):
                continue
            for key in _posting_keys(widget, snapshot, posting.account, posting, txn_tags):
                book.add_posting(posting.account, key[4], posting, txn.date)
    return book.positions()


def _widget_buckets(
    widget: WidgetConfig,
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    as_of: date,
) -> list[Bucket]:
    first = snapshot.transactions[0].date if snapshot.transactions else None
    return make_buckets(widget.range or period, widget.granularity or granularity, as_of, first)


def _series_widget(
    widget: WidgetConfig,
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    currency: str,
    as_of: date,
) -> dict[str, Any]:
    buckets = _widget_buckets(
        widget, snapshot, period=period, granularity=granularity, as_of=as_of
    )
    per_bucket: list[tuple[dict[str, Decimal], bool]] = []
    warnings: dict[tuple[str, str, str, str], Any] = {}
    if widget.measure == "balance":
        book = _BalanceBook(snapshot.roots.balance)
        txns = snapshot.transactions
        index = 0
        for bucket in buckets:
            while index < len(txns) and txns[index].date <= bucket.end:
                txn = txns[index]
                index += 1
                txn_tags = set(txn.tags or set())
                for posting in txn.postings:
                    if posting.units is None or posting.units.number is None:
                        continue
                    if not _selected(
                        widget, snapshot, posting.account, posting.units.currency, txn_tags
                    ):
                        continue
                    for key in _posting_keys(widget, snapshot, posting.account, posting, txn_tags):
                        book.add_posting(posting.account, key[4], posting, txn.date)
            converter = Converter(snapshot.prices, widget.conversion, currency, bucket.end,
                face_value_currencies=snapshot.face_value_currencies)
            per_bucket.append(
                _grouped_values(widget, snapshot, book.positions(), converter)
            )
            warnings.update(converter.warnings)
    else:
        per_bucket = _flow_buckets(widget, snapshot, buckets, currency, warnings)

    labels = sorted(
        {label for grouped, _ in per_bucket for label in grouped},
        key=lambda label: (
            -abs(per_bucket[-1][0].get(label, ZERO)) if per_bucket else ZERO,
            label,
        ),
    )
    if widget.filter_group is not None and widget.filter_by is None:
        labels = [label for label in labels if label == widget.filter_group]
    series = [
        {
            "label": label,
            "points": [
                {
                    "date": bucket.end.isoformat(),
                    "label": bucket.label,
                    "value": dec_str(grouped.get(label, ZERO)),
                    "incomplete": incomplete,
                }
                for bucket, (grouped, incomplete) in zip(buckets, per_bucket, strict=True)
            ],
        }
        for label in labels
    ]
    return {"series": series, "warnings": [w.as_dict() for w in warnings.values()]}


def _flow_buckets(
    widget: WidgetConfig,
    snapshot: Snapshot,
    buckets: list[Bucket],
    currency: str,
    warnings: dict[tuple[str, str, str, str], Any],
) -> list[tuple[dict[str, Decimal], bool]]:
    converters = [
        Converter(snapshot.prices, widget.conversion, currency, bucket.end,
            face_value_currencies=snapshot.face_value_currencies)
        for bucket in buckets
    ]
    grouped: list[dict[str, Decimal]] = [defaultdict(Decimal) for _ in buckets]
    incomplete = [False] * len(buckets)
    starts = [bucket.start for bucket in buckets]
    for txn in snapshot.transactions:
        if not buckets or txn.date < buckets[0].start or txn.date > buckets[-1].end:
            continue
        index = bisect_right(starts, txn.date) - 1
        txn_tags = set(txn.tags or set())
        for posting in txn.postings:
            if posting.units is None or posting.units.number is None:
                continue
            if not _selected(widget, snapshot, posting.account, posting.units.currency, txn_tags):
                continue
            keys = [
                key
                for key in _posting_keys(widget, snapshot, posting.account, posting, txn_tags)
                if _passes_filter(widget, snapshot, key[0], key[1], key[4])
            ]
            if not keys:
                continue
            cost_number = posting.cost.number if posting.cost else None
            cost_currency = posting.cost.currency if posting.cost else None
            value = converters[index].value(
                Position(
                    posting.units.number, posting.units.currency, cost_number, cost_currency
                ),
                posting.account,
            )
            if value is None:
                incomplete[index] = True
                continue
            if widget.value == "absolute":
                value = abs(value)
            for key in keys:
                grouped[index][
                    group_label(widget, snapshot, key[0], key[1], key[4])
                ] += value
    for converter in converters:
        warnings.update(converter.warnings)
    return [(dict(group), flag) for group, flag in zip(grouped, incomplete, strict=True)]


def _bars_widget(
    widget: WidgetConfig,
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    currency: str,
    as_of: date,
) -> dict[str, Any]:
    buckets = _widget_buckets(
        widget, snapshot, period=period, granularity=granularity, as_of=as_of
    )
    warnings: dict[tuple[str, str, str, str], Any] = {}
    per_bucket = _flow_buckets(widget, snapshot, buckets, currency, warnings)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for grouped, _ in per_bucket:
        for label, amount in grouped.items():
            totals[label] += amount
    labels = sorted(totals, key=lambda label: (-abs(totals[label]), label))
    if widget.filter_group is not None and widget.filter_by is None:
        labels = [label for label in labels if label == widget.filter_group]
    return {
        "buckets": [
            {
                "label": bucket.label,
                "start": bucket.start.isoformat(),
                "end": bucket.end.isoformat(),
                "values": [
                    {"label": label, "value": dec_str(grouped.get(label, ZERO))}
                    for label in labels
                ],
                "incomplete": incomplete,
            }
            for bucket, (grouped, incomplete) in zip(buckets, per_bucket, strict=True)
        ],
        "warnings": [w.as_dict() for w in warnings.values()],
    }


def _compute_widget(
    widget: WidgetConfig,
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    currency: str,
    as_of: date,
) -> dict[str, Any]:
    widget_currency = widget.currency or currency
    base: dict[str, Any] = {
        "title": widget.title,
        "type": widget.type,
        "currency": widget_currency,
        "error": widget.error,
        "rows": [],
        "series": [],
        "buckets": [],
        "total": None,
        "incomplete": False,
        "warnings": [],
    }
    if widget.error:
        return base
    try:
        if widget.type in ("allocation", "table", "top"):
            converter = Converter(snapshot.prices, widget.conversion, widget_currency, as_of,
                face_value_currencies=snapshot.face_value_currencies)
            positions = _balance_positions(widget, snapshot, as_of)
            grouped, incomplete = _grouped_values(widget, snapshot, positions, converter)
            rows, total = _rows(widget, grouped)
            base.update(
                rows=rows,
                total=dec_str(total),
                incomplete=incomplete,
                warnings=[w.as_dict() for w in converter.warnings.values()],
            )
        elif widget.type == "series":
            base.update(
                _series_widget(
                    widget,
                    snapshot,
                    period=period,
                    granularity=granularity,
                    currency=widget_currency,
                    as_of=as_of,
                )
            )
        elif widget.type == "bars":
            base.update(
                _bars_widget(
                    widget,
                    snapshot,
                    period=period,
                    granularity=granularity,
                    currency=widget_currency,
                    as_of=as_of,
                )
            )
    except Exception as exc:  # one bad widget must not break the page
        base["error"] = f"Widget {widget.title!r} failed: {exc}"
    return base


def _net_worth(
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    currency: str,
    as_of: date,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str, str], Any]]:
    """Net worth (assets + liabilities roots, signed) at each bucket end,
    market and book (cost), computed incrementally."""
    first = snapshot.transactions[0].date if snapshot.transactions else None
    buckets = make_buckets(period, granularity, as_of, first)
    warnings: dict[tuple[str, str, str, str], Any] = {}
    book = _BalanceBook(snapshot.roots.balance)
    txns = snapshot.transactions
    index = 0
    points: list[dict[str, Any]] = []
    for bucket in buckets:
        while index < len(txns) and txns[index].date <= bucket.end:
            txn = txns[index]
            index += 1
            for posting in txn.postings:
                if posting.account.split(":", 1)[0] not in snapshot.roots.balance:
                    continue
                if posting.units is None or posting.units.number is None:
                    continue
                book.add_posting(posting.account, None, posting, txn.date)
        positions = book.positions()
        totals: dict[str, Decimal] = {}
        incomplete = False
        for mode in ("market", "cost"):
            converter = Converter(snapshot.prices, mode, currency, bucket.end,
                face_value_currencies=snapshot.face_value_currencies)
            total = ZERO
            for (account, commodity, cost_number, cost_currency, _tag), units in (
                positions.items()
            ):
                if units == 0:
                    continue
                value = converter.value(
                    Position(units, commodity, cost_number, cost_currency), account
                )
                if value is None:
                    incomplete = True
                else:
                    total += value
            totals[mode] = total
            warnings.update(converter.warnings)
        points.append(
            {
                "date": bucket.end.isoformat(),
                "label": bucket.label,
                "market": dec_str(totals["market"]),
                "book": dec_str(totals["cost"]),
                # Market excludes unpriced positions while book includes
                # their cost, so the difference is meaningless (null)
                # when the point is incomplete.
                "gain": (
                    None if incomplete else dec_str(totals["market"] - totals["cost"])
                ),
                "incomplete": incomplete,
            }
        )
    return points, warnings


def _income_expenses(
    snapshot: Snapshot,
    *,
    period: str,
    granularity: str,
    currency: str,
    as_of: date,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str, str], Any]]:
    """Income vs expenses flow per bucket, converted at bucket-end
    rates (same convention as the income statement)."""
    first = snapshot.transactions[0].date if snapshot.transactions else None
    buckets = make_buckets(period, granularity, as_of, first)
    warnings: dict[tuple[str, str, str, str], Any] = {}
    converters = [
        Converter(
            snapshot.prices,
            "market",
            currency,
            bucket.end,
            face_value_currencies=snapshot.face_value_currencies,
        )
        for bucket in buckets
    ]
    income = [ZERO] * len(buckets)
    expenses = [ZERO] * len(buckets)
    flow_incomplete = [False] * len(buckets)
    starts = [bucket.start for bucket in buckets]
    for txn in snapshot.transactions:
        if not buckets or txn.date < buckets[0].start or txn.date > buckets[-1].end:
            continue
        bucket_index = bisect_right(starts, txn.date) - 1
        for posting in txn.postings:
            root = posting.account.split(":", 1)[0]
            if root not in (snapshot.roots.income, snapshot.roots.expenses):
                continue
            if posting.units is None or posting.units.number is None:
                continue
            cost_number = posting.cost.number if posting.cost else None
            cost_currency = posting.cost.currency if posting.cost else None
            value = converters[bucket_index].value(
                Position(
                    posting.units.number, posting.units.currency, cost_number, cost_currency
                ),
                posting.account,
            )
            if value is None:
                flow_incomplete[bucket_index] = True
            elif root == snapshot.roots.income:
                income[bucket_index] -= value
            else:
                expenses[bucket_index] += value
    for converter in converters:
        warnings.update(converter.warnings)
    buckets_out = [
        {
            "label": bucket.label,
            "start": bucket.start.isoformat(),
            "end": bucket.end.isoformat(),
            "income": dec_str(income[i]),
            "expenses": dec_str(expenses[i]),
            "incomplete": flow_incomplete[i],
        }
        for i, bucket in enumerate(buckets)
    ]
    return buckets_out, warnings


def dashboard(
    snapshot: Snapshot,
    widgets: list[WidgetConfig],
    *,
    nw_period: str,
    nw_granularity: str | None,
    ie_period: str,
    ie_granularity: str | None,
    currency: str,
    as_of: date,
) -> dict[str, Any]:
    # The two Overview charts are independent: net worth defaults to
    # monthly points even over long periods (a line handles 60+ points
    # fine), income vs expenses falls back to yearly bars beyond 2y.
    effective_nw_granularity = nw_granularity or "monthly"
    effective_ie_granularity = ie_granularity or default_granularity(ie_period)
    net_worth, nw_warnings = _net_worth(
        snapshot,
        period=nw_period,
        granularity=effective_nw_granularity,
        currency=currency,
        as_of=as_of,
    )
    income_expenses, ie_warnings = _income_expenses(
        snapshot,
        period=ie_period,
        granularity=effective_ie_granularity,
        currency=currency,
        as_of=as_of,
    )
    warnings = {**nw_warnings, **ie_warnings}
    return {
        "snapshot_id": snapshot.snapshot_id,
        "currency": currency,
        "as_of": as_of.isoformat(),
        "nw_period": nw_period,
        "nw_granularity": effective_nw_granularity,
        "ie_period": ie_period,
        "ie_granularity": effective_ie_granularity,
        "overview": {
            "net_worth": net_worth,
            "income_expenses": income_expenses,
            "warnings": [w.as_dict() for w in warnings.values()],
        },
        "widgets": [
            _compute_widget(
                widget,
                snapshot,
                period=_WIDGET_DEFAULT_PERIOD,
                granularity=_WIDGET_DEFAULT_GRANULARITY,
                currency=currency,
                as_of=as_of,
            )
            for widget in widgets
        ],
    }
