"""Command-line entry point: `fiboard <ledger>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .app import create_app, is_localhost, normalize_prefix
from .demo import demo_directory, write_demo_files
from .service import LedgerService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fiboard",
        description="A modern, local-first web UI for Beancount ledgers (read-only).",
    )
    parser.add_argument(
        "ledger", type=Path, nargs="?", help="Path to the main Beancount ledger file"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Serve a generated sample ledger instead of your own, "
        "to see what FiBoard looks like (no ledger argument needed)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument("--config", type=Path, default=None, help="Path to fiboard.toml")
    parser.add_argument(
        "--prefix",
        default="",
        metavar="/fiboard",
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
        "--allowed-host",
        action="append",
        default=[],
        metavar="HOST",
        help="Allow this Host header in addition to localhost and IP "
        "literals (repeatable; '*.example.com' matches subdomains). "
        "Required behind a reverse proxy that forwards a domain Host. "
        "FIBOARD_ALLOWED_HOSTS (comma-separated) does the same.",
    )
    parser.add_argument(
        "--allow-insecure-remote",
        action="store_true",
        help="Allow binding to a non-localhost interface without authentication. "
        "FiBoard has no login yet; anyone who can reach the port can read your ledger.",
    )
    parser.add_argument("--version", action="version", version=f"fiboard {__version__}")
    args = parser.parse_args(argv)
    try:
        prefix = normalize_prefix(args.prefix)
    except ValueError as error:
        parser.error(str(error))

    demo_dir = None
    if args.demo:
        if args.ledger is not None:
            parser.error("--demo serves a sample ledger; do not also pass a ledger file")
        if args.config is not None:
            parser.error("--demo includes its own config; do not also pass --config")
        demo_dir = demo_directory()
        args.ledger = write_demo_files(Path(demo_dir.name))
    elif args.ledger is None:
        parser.error("a ledger file is required (or pass --demo for a sample ledger)")

    if not args.ledger.exists():
        print(f"fiboard: ledger file not found: {args.ledger}", file=sys.stderr)
        return 2
    if not is_localhost(args.host) and not args.allow_insecure_remote:
        print(
            f"fiboard: refusing to bind {args.host} without authentication.\n"
            "FiBoard does not have a login yet. Bind localhost and use a reverse "
            "proxy / SSH tunnel / Tailscale, or pass --allow-insecure-remote if you "
            "understand that anyone who can reach the port can read your ledger.",
            file=sys.stderr,
        )
        return 2

    service = LedgerService(args.ledger, config_override=args.config, python_paths=args.python_path)
    status = service.status()
    print(f"FiBoard serving {status['title']} ({status['transaction_count']} transactions)")
    if demo_dir is not None:
        print("  Demo mode: generated sample data, not a real ledger")
    if status["diagnostics_count"]:
        print(f"  {status['diagnostics_count']} diagnostic(s) — see the Diagnostics page in the UI")
    print(f"  http://{args.host}:{args.port}{prefix}/")

    import uvicorn

    uvicorn.run(
        create_app(service, prefix=prefix, allowed_hosts=args.allowed_host),
        host=args.host,
        port=args.port,
        log_level="warning",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
