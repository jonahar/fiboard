"""Sidecar `fiboard.toml` settings and declarative dashboard widgets.

Supported top-level keys: the three settings below plus a `[dashboard]`
table holding `[[dashboard.widgets]]` (Tier 1 declarative dashboards;
see docs/extensions.md). Unknown keys or wrong types are diagnostics,
never silently ignored. An invalid widget is kept as an error card so
one bad widget never breaks the rest of the dashboard.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_PAGES = ("dashboard", "balance-sheet", "income-statement", "holdings", "journal")

# Closed set of preset themes; no user color overrides.
THEMES = ("calm", "terminal", "editorial")

WIDGET_TYPES = ("allocation", "table", "top", "series", "bars")
PERIODS = ("6m", "12m", "2y", "5y", "all")
GRANULARITIES = ("monthly", "yearly")

# group_by sources: a closed vocabulary. A list is a fallback chain —
# the first source yielding a non-empty label wins.
_GROUP_SOURCE_RE = re.compile(
    r"^(account|commodity|tag"
    r"|account-metadata:[A-Za-z0-9_-]+"
    r"|commodity-metadata:[A-Za-z0-9_-]+"
    r"|account:[1-9][0-9]*(-[1-9][0-9]*)?)$"
)

_WIDGET_FIELDS = {
    "type",
    "title",
    "accounts",
    "group_by",
    "groups",
    "default_label",
    "labels",
    "value",
    "conversion",
    "currency",
    "filter_group",
    "filter_by",
    "limit",
    "range",
    "granularity",
    "measure",
    "tags",
    "commodities",
}


@dataclass
class Settings:
    default_page: str = "dashboard"
    theme: str = "calm"
    show_zero_balance_accounts: bool = False
    show_closed_accounts: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "default_page": self.default_page,
            "theme": self.theme,
            "show_zero_balance_accounts": self.show_zero_balance_accounts,
            "show_closed_accounts": self.show_closed_accounts,
        }


@dataclass
class WidgetGroup:
    label: str
    accounts: list[str]


@dataclass
class WidgetConfig:
    """One declarative dashboard widget, validated.

    `error` is set when validation failed; the widget then renders as an
    error card and the same message appears as a config diagnostic.
    """

    type: str
    title: str
    accounts: list[str] = field(default_factory=lambda: ["Assets"])
    group_by: list[str] = field(default_factory=lambda: ["account:2"])
    groups: list[WidgetGroup] = field(default_factory=list)
    default_label: str = "Other"
    labels: dict[str, str] = field(default_factory=dict)
    value: str = "signed"  # "signed" | "absolute"
    conversion: str = "market"  # "market" | "cost"
    currency: str | None = None
    filter_group: str | None = None
    # Sources for the filter_group test; None = test the group label itself.
    filter_by: list[str] | None = None
    limit: int | None = None
    range: str | None = None  # period preset; None = 12m
    granularity: str | None = None  # None = monthly
    measure: str = "balance"  # series: "balance" | "flow"
    tags: list[str] = field(default_factory=list)
    commodities: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class ConfigResult:
    settings: Settings = field(default_factory=Settings)
    widgets: list[WidgetConfig] = field(default_factory=list)
    path: Path | None = None
    errors: list[str] = field(default_factory=list)


def discover_config(ledger_path: Path, override: Path | None) -> Path | None:
    if override is not None:
        return override
    candidate = ledger_path.parent / "fiboard.toml"
    return candidate if candidate.exists() else None


def _str_list(value: Any) -> list[str] | None:
    if isinstance(value, list) and all(isinstance(item, str) and item for item in value):
        return list(value)
    return None


def _parse_widget(raw: Any, index: int, errors: list[str]) -> WidgetConfig:
    """Validate one [[dashboard.widgets]] entry; never raises."""
    where = f"dashboard widget #{index + 1}"
    if not isinstance(raw, dict):
        message = f"{where} must be a table; got {raw!r}"
        errors.append(message)
        return WidgetConfig(type="allocation", title=f"Widget {index + 1}", error=message)

    title = raw.get("title")
    if not isinstance(title, str) or not title:
        title = f"Widget {index + 1}"
    where = f"dashboard widget {title!r}"
    widget = WidgetConfig(type=str(raw.get("type", "")), title=title)
    problems: list[str] = []

    for key in sorted(set(raw) - _WIDGET_FIELDS):
        problems.append(f"unknown field {key!r}")
    if "title" in raw and (not isinstance(raw["title"], str) or not raw["title"]):
        problems.append("title must be a non-empty string")
    if widget.type not in WIDGET_TYPES:
        problems.append(f"type must be one of {', '.join(WIDGET_TYPES)}; got {widget.type!r}")

    if "accounts" in raw:
        accounts = _str_list(raw["accounts"])
        if not accounts:
            problems.append("accounts must be a non-empty list of account patterns")
        else:
            widget.accounts = accounts
    if "group_by" in raw:
        group_by = raw["group_by"]
        sources = [group_by] if isinstance(group_by, str) else _str_list(group_by)
        if not sources:
            problems.append("group_by must be a source string or a list of sources")
        else:
            for source in sources:
                if not _GROUP_SOURCE_RE.match(source):
                    problems.append(f"unknown group_by source {source!r}")
                elif source.startswith("account:") and "-" in source:
                    start, end = source.removeprefix("account:").split("-")
                    if int(end) < int(start):
                        problems.append(f"group_by range {source!r} ends before it starts")
            widget.group_by = sources
    if "filter_by" in raw:
        filter_by = raw["filter_by"]
        sources = [filter_by] if isinstance(filter_by, str) else _str_list(filter_by)
        if not sources:
            problems.append("filter_by must be a source string or a list of sources")
        else:
            for source in sources:
                if not _GROUP_SOURCE_RE.match(source):
                    problems.append(f"unknown filter_by source {source!r}")
            widget.filter_by = sources
    if "groups" in raw:
        groups_raw = raw["groups"]
        if not isinstance(groups_raw, list) or not groups_raw:
            problems.append("groups must be a non-empty list of {label, accounts} tables")
        else:
            for entry in groups_raw:
                if not isinstance(entry, dict) or set(entry) - {"label", "accounts"}:
                    problems.append("each group must be a table with only label and accounts")
                    continue
                label = entry.get("label")
                patterns = _str_list(entry.get("accounts"))
                if not isinstance(label, str) or not label or not patterns:
                    problems.append("each group needs a label and a non-empty accounts list")
                    continue
                widget.groups.append(WidgetGroup(label=label, accounts=patterns))
    if "default_label" in raw:
        if not isinstance(raw["default_label"], str) or not raw["default_label"]:
            problems.append("default_label must be a non-empty string")
        else:
            widget.default_label = raw["default_label"]
    if "labels" in raw:
        labels = raw["labels"]
        if not isinstance(labels, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in labels.items()
        ):
            problems.append("labels must be a table mapping strings to strings")
        else:
            widget.labels = dict(labels)
    for field_name, allowed in (
        ("value", ("signed", "absolute")),
        ("conversion", ("market", "cost")),
        ("measure", ("balance", "flow")),
        ("range", PERIODS),
        ("granularity", GRANULARITIES),
    ):
        if field_name in raw:
            if raw[field_name] not in allowed:
                problems.append(
                    f"{field_name} must be one of {', '.join(allowed)}; got {raw[field_name]!r}"
                )
            else:
                setattr(widget, field_name, raw[field_name])
    for field_name in ("currency", "filter_group"):
        if field_name in raw:
            if not isinstance(raw[field_name], str) or not raw[field_name]:
                problems.append(f"{field_name} must be a non-empty string")
            else:
                setattr(widget, field_name, raw[field_name])
    if "limit" in raw:
        limit = raw["limit"]
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            problems.append("limit must be a positive integer")
        else:
            widget.limit = limit
    for field_name in ("tags", "commodities"):
        if field_name in raw:
            values = _str_list(raw[field_name])
            if values is None:
                problems.append(f"{field_name} must be a list of strings")
            else:
                setattr(widget, field_name, values)
    if widget.type == "top" and widget.limit is None:
        widget.limit = 10

    if problems:
        widget.error = f"Invalid {where}: " + "; ".join(problems)
        errors.append(widget.error)
    return widget


def load_config(ledger_path: Path, override: Path | None = None) -> ConfigResult:
    path = discover_config(ledger_path, override)
    result = ConfigResult(path=path)
    if path is None:
        return result
    if not path.exists():
        result.errors.append(f"Config file not found: {path}")
        return result
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        result.errors.append(f"Could not parse {path.name}: {exc}")
        return result

    known = {
        "default_page",
        "theme",
        "show_zero_balance_accounts",
        "show_closed_accounts",
        "dashboard",
    }
    for key in sorted(set(raw) - known):
        result.errors.append(f"Unknown setting in {path.name}: {key!r} (ignored)")

    page = raw.get("default_page", result.settings.default_page)
    if page not in DEFAULT_PAGES:
        result.errors.append(
            f"default_page must be one of {', '.join(DEFAULT_PAGES)}; got {page!r} (using default)"
        )
    else:
        result.settings.default_page = page

    theme = raw.get("theme", result.settings.theme)
    if theme not in THEMES:
        result.errors.append(
            f"theme must be one of {', '.join(THEMES)}; got {theme!r} (using default)"
        )
    else:
        result.settings.theme = theme

    for key in ("show_zero_balance_accounts", "show_closed_accounts"):
        value = raw.get(key, getattr(result.settings, key))
        if not isinstance(value, bool):
            result.errors.append(f"{key} must be true or false; got {value!r} (using default)")
        else:
            setattr(result.settings, key, value)

    dashboard_raw = raw.get("dashboard", {})
    if not isinstance(dashboard_raw, dict):
        result.errors.append(f"dashboard in {path.name} must be a table (ignored)")
    else:
        for key in sorted(set(dashboard_raw) - {"widgets"}):
            result.errors.append(f"Unknown dashboard setting in {path.name}: {key!r} (ignored)")
        widgets_raw = dashboard_raw.get("widgets", [])
        if not isinstance(widgets_raw, list):
            result.errors.append(f"dashboard.widgets in {path.name} must be a list (ignored)")
        else:
            result.widgets = [
                _parse_widget(entry, index, result.errors)
                for index, entry in enumerate(widgets_raw)
            ]
    return result
