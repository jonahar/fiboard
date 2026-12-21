"""Command-line entry point: `beanlens <ledger>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .app import create_app, is_localhost, normalize_prefix
from .service import LedgerService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="beanlens",
        description="A modern, local-first web UI for Beancount ledgers (read-only).",
    )
    parser.add_argument("ledger", type=Path, help="Path to the main Beancount ledger file")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument("--config", type=Path, default=None, help="Path to beanlens.toml")
    parser.add_argument(
        "--prefix",
        default="",
        metavar="/beanlens",
        help="Serve the whole app under this URL sub-path, for mounting "
        "behind a reverse proxy on a shared origin (the proxy forwards "
        "the path unchanged and handles authentication). Default: serve "
        "at the root.",
    )
    parser.add_argument(
        "--python-path",
        type=Path,
        action="append",
        default=[],
        metavar="DIR",
        help="Directory to add to sys.path so Beancount plugins import "
        "(repeatable). The ledger file's directory is added automatically; "
        "use this when plugins live elsewhere, e.g. a plugins/ package at "
        "your ledger repo root. PYTHONPATH works too.",
    )
    parser.add_argument(
        "--allow-insecure-remote",
        action="store_true",
        help="Allow binding to a non-localhost interface without authentication. "
        "Beanlens has no login yet; anyone who can reach the port can read your ledger.",
    )
    parser.add_argument("--version", action="version", version=f"beanlens {__version__}")
    args = parser.parse_args(argv)
    try:
        prefix = normalize_prefix(args.prefix)
    except ValueError as error:
        parser.error(str(error))

    if not args.ledger.exists():
        print(f"beanlens: ledger file not found: {args.ledger}", file=sys.stderr)
        return 2
    if not is_localhost(args.host) and not args.allow_insecure_remote:
        print(
            f"beanlens: refusing to bind {args.host} without authentication.\n"
            "Beanlens does not have a login yet. Bind localhost and use a reverse "
            "proxy / SSH tunnel / Tailscale, or pass --allow-insecure-remote if you "
            "understand that anyone who can reach the port can read your ledger.",
            file=sys.stderr,
        )
        return 2

    service = LedgerService(args.ledger, config_override=args.config, python_paths=args.python_path)
    status = service.status()
    print(f"Beanlens serving {status['title']} ({status['transaction_count']} transactions)")
    if status["diagnostics_count"]:
        print(f"  {status['diagnostics_count']} diagnostic(s) — see the warnings page in the UI")
    print(f"  http://{args.host}:{args.port}{prefix}/")

    import uvicorn

    uvicorn.run(
        create_app(service, prefix=prefix), host=args.host, port=args.port, log_level="warning"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
