"""Ledger service: owns the current snapshot, config, and staleness."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from .config import ConfigResult, load_config
from .core import Diagnostic, Snapshot, load_snapshot, serialize_transaction


@dataclass(frozen=True)
class _State:
    """One consistent (config, snapshot) pair. Reload builds a new
    state and swaps it in atomically; readers capture the state once
    per request, so a response never mixes one snapshot's ID with
    another's diagnostics or settings."""

    config: ConfigResult
    snapshot: Snapshot
    loaded_at: datetime
    signatures: dict[str, tuple[int, int]]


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
        self._state: _State
        self.reload()

    @property
    def config_candidate(self) -> Path:
        """Where fiboard.toml would live, whether or not it exists yet.
        Always watched, so creating or deleting it marks stale."""
        return self.config_override or self.ledger_path.parent / "fiboard.toml"

    @property
    def config(self) -> ConfigResult:
        return self._state.config

    @property
    def snapshot(self) -> Snapshot:
        return self._state.snapshot

    @property
    def loaded_at(self) -> datetime:
        return self._state.loaded_at

    def current(self) -> tuple[Snapshot, ConfigResult]:
        state = self._state
        return state.snapshot, state.config

    def reload(self) -> None:
        with self._lock:
            # Build into locals first: if loading raises, the previous
            # config+snapshot pair stays intact and the caller sees the
            # error. A load that succeeds with diagnostics swaps in, so
            # ledger errors are surfaced, never masked by last-good.
            config = load_config(self.ledger_path, self.config_override)
            snapshot = load_snapshot(
                self.ledger_path,
                extra_files=[self.config_candidate],
                python_paths=self.python_paths,
            )
            self._state = _State(
                config=config,
                snapshot=snapshot,
                loaded_at=datetime.now(UTC),
                signatures=snapshot.file_signatures(),
            )

    def is_stale(self) -> bool:
        state = self._state
        return state.snapshot.file_signatures() != state.signatures

    def _diagnostics(self, state: _State) -> list[Diagnostic]:
        result = list(state.snapshot.diagnostics())
        for error in state.config.errors:
            result.append(Diagnostic("error", "ConfigError", error))
        return result

    def diagnostics(self) -> list[Diagnostic]:
        return self._diagnostics(self._state)

    def status(self) -> dict[str, Any]:
        state = self._state
        snapshot = state.snapshot
        dates = [txn.date for txn in snapshot.transactions]
        return {
            "snapshot_id": snapshot.snapshot_id,
            "title": snapshot.title,
            "ledger_file": str(self.ledger_path),
            "loaded_at": state.loaded_at.isoformat(),
            "stale": snapshot.file_signatures() != state.signatures,
            "operating_currencies": snapshot.operating_currencies,
            "default_currency": snapshot.default_currency,
            # Only operating currencies are offered as conversion targets:
            # every priced commodity would also "work" via cross rates, but
            # net worth in a stock ticker is not a meaningful choice.
            "conversion_currencies": snapshot.operating_currencies
            or [snapshot.default_currency],
            "settings": state.config.settings.as_dict(),
            "config_file": str(state.config.path) if state.config.path else None,
            "diagnostics_count": len(self._diagnostics(state)),
            "account_roots": snapshot.roots.as_dict(),
            "transaction_count": len(snapshot.transactions),
            "tags": snapshot.tags,
            "first_date": min(dates).isoformat() if dates else None,
            "last_date": max(dates).isoformat() if dates else None,
            "today": date.today().isoformat(),
        }

    def accounts(self) -> list[dict[str, Any]]:
        snapshot = self._state.snapshot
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
        snapshot = self._state.snapshot
        for txn in snapshot.transactions:
            detail = serialize_transaction(txn, detail=True)
            if detail["id"] == txn_id:
                detail["snapshot_id"] = snapshot.snapshot_id
                return detail
        return None
