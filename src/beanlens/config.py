"""Sidecar `beanlens.toml` settings.

Exactly three keys are supported in the MVP. Unknown keys or wrong types
are diagnostics, never silently ignored.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_PAGES = ("balance-sheet", "income-statement", "journal")


@dataclass
class Settings:
    default_page: str = "balance-sheet"
    show_zero_balance_accounts: bool = False
    show_closed_accounts: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "default_page": self.default_page,
            "show_zero_balance_accounts": self.show_zero_balance_accounts,
            "show_closed_accounts": self.show_closed_accounts,
        }


@dataclass
class ConfigResult:
    settings: Settings = field(default_factory=Settings)
    path: Path | None = None
    errors: list[str] = field(default_factory=list)


def discover_config(ledger_path: Path, override: Path | None) -> Path | None:
    if override is not None:
        return override
    candidate = ledger_path.parent / "beanlens.toml"
    return candidate if candidate.exists() else None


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

    known = {"default_page", "show_zero_balance_accounts", "show_closed_accounts"}
    for key in sorted(set(raw) - known):
        result.errors.append(f"Unknown setting in {path.name}: {key!r} (ignored)")

    page = raw.get("default_page", result.settings.default_page)
    if page not in DEFAULT_PAGES:
        result.errors.append(
            f"default_page must be one of {', '.join(DEFAULT_PAGES)}; got {page!r} (using default)"
        )
    else:
        result.settings.default_page = page

    for key in ("show_zero_balance_accounts", "show_closed_accounts"):
        value = raw.get(key, getattr(result.settings, key))
        if not isinstance(value, bool):
            result.errors.append(f"{key} must be true or false; got {value!r} (using default)")
        else:
            setattr(result.settings, key, value)
    return result
