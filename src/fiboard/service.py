"""Ledger service: owns the current snapshot, config, and staleness."""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .config import ConfigResult, load_config
from .core import Diagnostic, Snapshot, load_snapshot, serialize_transaction


class LedgerService:
    def __init__(
        self,
        ledger_path: Path,
        config_override: Path | None = None,
        python_paths: list[Path] | None = None,
    ) -> None:
        self.ledger_path = ledger_path.resolve()
        self.config_override = config_override
        self.python_paths = python_paths or []
        self._lock = threading.Lock()
        self.config: ConfigResult
        self.snapshot: Snapshot
        self.loaded_at: datetime
        self._signatures: dict[str, tuple[int, int]]
        self.reload()

    def reload(self) -> None:
        with self._lock:
            self.config = load_config(self.ledger_path, self.config_override)
            extra = [self.config.path] if self.config.path else []
            self.snapshot = load_snapshot(
                self.ledger_path, extra_files=extra, python_paths=self.python_paths
            )
            self.loaded_at = datetime.now(UTC)
            self._signatures = self.snapshot.file_signatures()

    def is_stale(self) -> bool:
        return self.snapshot.file_signatures() != self._signatures

    def diagnostics(self) -> list[Diagnostic]:
        result = list(self.snapshot.diagnostics())
        for error in self.config.errors:
            result.append(Diagnostic("error", "ConfigError", error))
        return result

    def status(self) -> dict[str, Any]:
        snapshot = self.snapshot
        dates = [txn.date for txn in snapshot.transactions]
        return {
            "snapshot_id": snapshot.snapshot_id,
            "title": snapshot.title,
            "ledger_file": str(self.ledger_path),
            "loaded_at": self.loaded_at.isoformat(),
            "stale": self.is_stale(),
            "operating_currencies": snapshot.operating_currencies,
            "default_currency": snapshot.default_currency,
            # Only operating currencies are offered as conversion targets:
            # every priced commodity would also "work" via cross rates, but
            # net worth in a stock ticker is not a meaningful choice.
            "conversion_currencies": snapshot.operating_currencies
            or [snapshot.default_currency],
            "settings": self.config.settings.as_dict(),
            "config_file": str(self.config.path) if self.config.path else None,
            "diagnostics_count": len(self.diagnostics()),
            "account_roots": snapshot.roots.as_dict(),
            "transaction_count": len(snapshot.transactions),
            "tags": snapshot.tags,
            "first_date": min(dates).isoformat() if dates else None,
            "last_date": max(dates).isoformat() if dates else None,
            "today": date.today().isoformat(),
        }

    def accounts(self) -> list[dict[str, Any]]:
        snapshot = self.snapshot
        names = set(snapshot.accounts_open)
        for txn in snapshot.transactions:
            for posting in txn.postings:
                names.add(posting.account)
        return [
            {
                "account": name,
                "opened": snapshot.accounts_open[name].isoformat()
                if name in snapshot.accounts_open
                else None,
                "closed": snapshot.accounts_closed[name].isoformat()
                if name in snapshot.accounts_closed
                else None,
            }
            for name in sorted(names)
        ]

    def transaction_detail(self, txn_id: str) -> dict[str, Any] | None:
        for txn in self.snapshot.transactions:
            detail = serialize_transaction(txn, detail=True)
            if detail["id"] == txn_id:
                detail["snapshot_id"] = self.snapshot.snapshot_id
                return detail
        return None
