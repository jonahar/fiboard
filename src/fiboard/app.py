"""FastAPI application: versioned JSON API + static SPA serving."""

from __future__ import annotations

import ipaddress
import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from . import __version__
from .core import balance_sheet, commodities, commodity_detail, holdings, income_statement, journal
from .dashboard import dashboard
from .models import (
    AccountsModel,
    BalanceSheetModel,
    CommoditiesModel,
    CommodityDetailModel,
    DashboardModel,
    DiagnosticsModel,
    HoldingsModel,
    IncomeStatementModel,
    JournalModel,
    StatusModel,
    TransactionModel,
)
from .service import LedgerService

Conversion = Literal["market", "cost", "units"]
Period = Literal["6m", "12m", "2y", "5y", "all"]
Granularity = Literal["monthly", "yearly"]
# Beancount commodity/currency names are uppercase (USD, ACME, BRK.B).
# A well-formed but unknown currency is not an error: it may have
# prices in the ledger, and without them conversion reports the
# totals incomplete. A malformed one (lowercase, blank) is a 422.
CurrencyParam = Annotated[
    str | None, Query(pattern=r"^[A-Z][A-Z0-9'._-]*$")
]


def only_query_params(*allowed: str):  # type: ignore[no-untyped-def]
    """Dependency rejecting unknown query params with a 422 naming
    them, so a typo (``?curreny=EUR``) fails loudly instead of
    silently falling back to defaults."""
    allowed_set = frozenset(allowed)

    def check(request: Request) -> None:
        unknown = sorted(set(request.query_params) - allowed_set)
        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown query parameter(s): {', '.join(unknown)}",
            )

    return Depends(check)

STATIC_DIR = Path(__file__).parent / "static"

_PREFIX_SEGMENT = re.compile(r"^[A-Za-z0-9._~-]+$")


def normalize_prefix(raw: str | None) -> str:
    """Normalize a reverse-proxy sub-path prefix.

    "" (or "/") means no prefix. Otherwise the result has a leading
    slash and no trailing slash, e.g. "/fiboard" or "/apps/fiboard".
    Raises ValueError for anything that is not a plain URL path.
    """
    if raw is None:
        return ""
    prefix = raw.strip()
    if prefix in ("", "/"):
        return ""
    if not prefix.startswith("/"):
        prefix = "/" + prefix
    prefix = prefix.rstrip("/")
    segments = prefix[1:].split("/")
    if any(
        segment in ("", ".", "..") or not _PREFIX_SEGMENT.match(segment)
        for segment in segments
    ):
        raise ValueError(
            f"invalid --prefix {raw!r}: expected a plain URL path like "
            "/fiboard (letters, digits, '-', '_', '.', '~' per segment; "
            "no spaces, query string, or '..')"
        )
    return prefix


def _normalize_host(raw: str) -> str:
    """Hostname from a Host header or allowlist entry: lowercased, port
    and trailing dot stripped, IPv6 brackets removed."""
    host = raw.strip().lower()
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    return host.rstrip(".").split("%", 1)[0]


def parse_allowed_hosts(raw: str | None) -> list[str]:
    """Comma-separated allowlist entries (FIBOARD_ALLOWED_HOSTS)."""
    if not raw:
        return []
    return [entry.strip().lower() for entry in raw.split(",") if entry.strip()]


def _host_allowed(host: str, allowed: list[str]) -> bool:
    # Default: localhost names and IP literals. DNS rebinding needs a
    # domain Host, so IP access (LAN, Tailscale) stays working while a
    # rebinding site's domain is rejected. A proxied domain must be
    # allowlisted explicitly.
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    for entry in allowed:
        if entry.startswith("*."):
            if host.endswith(entry[1:]) and host != entry[2:]:
                return True
        elif _normalize_host(entry) == host:
            return True
    return False


class HostGuardMiddleware(BaseHTTPMiddleware):
    """DNS-rebinding / CSRF guard for a no-login local app.

    - The Host header must be localhost, an IP literal, or allowlisted
      (``--allowed-host`` / ``FIBOARD_ALLOWED_HOSTS``; required when a
      reverse proxy forwards a domain Host).
    - API writes (POST /api/v1/reload is the only one today) require
      the ``X-FiBoard-Request`` header, which cross-site simple
      requests cannot set, and an Origin, when present, matching Host.
    """

    def __init__(self, app, prefix: str = "", allowed_hosts: list[str] | None = None):  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.prefix = prefix
        self.allowed_hosts = allowed_hosts or []

    def _with_headers(self, request: Request, response: Response) -> Response:
        response.headers["X-FiBoard-Auth"] = "disabled-local"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        if request.url.path.startswith(f"{self.prefix}/api/"):
            # Ledger JSON must never sit in a shared proxy cache.
            response.headers["Cache-Control"] = "no-store"
        return response

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        host = _normalize_host(request.headers.get("host", ""))
        if not host or not _host_allowed(host, self.allowed_hosts):
            return self._with_headers(request, JSONResponse(
                {
                    "detail": (
                        f"Host {host or '(missing)'!r} is not allowed. FiBoard "
                        "accepts localhost and IP-literal hosts by default; "
                        "behind a reverse proxy, allowlist the proxied domain "
                        "with --allowed-host <domain> or "
                        "FIBOARD_ALLOWED_HOSTS=<domain>."
                    )
                },
                status_code=400,
            ))
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith(
            f"{self.prefix}/api/"
        ):
            origin = request.headers.get("origin")
            origin_host = _normalize_host(urlsplit(origin).hostname or "") if origin else None
            if origin is not None and origin_host != host:
                return self._with_headers(request, JSONResponse(
                    {"detail": "Cross-origin API writes are not allowed."},
                    status_code=403,
                ))
            if not request.headers.get("x-fiboard-request"):
                return self._with_headers(request, JSONResponse(
                    {
                        "detail": (
                            "API writes require the X-FiBoard-Request header "
                            "(CSRF protection)."
                        )
                    },
                    status_code=403,
                ))
        response = await call_next(request)
        return self._with_headers(request, response)


def is_localhost(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def create_app(
    service: LedgerService,
    prefix: str = "",
    allowed_hosts: list[str] | None = None,
) -> FastAPI:
    # With a prefix, the whole app (API, SPA, assets, redirects) lives
    # under it, so an authenticating reverse proxy can mount FiBoard on
    # a sub-path of a shared origin and forward the path unchanged.
    prefix = normalize_prefix(prefix)
    app = FastAPI(
        title="FiBoard API",
        version=__version__,
        docs_url=f"{prefix}/docs",
        redoc_url=f"{prefix}/redoc",
        openapi_url=f"{prefix}/openapi.json",
    )
    hosts = parse_allowed_hosts(os.environ.get("FIBOARD_ALLOWED_HOSTS"))
    hosts.extend(entry.strip().lower() for entry in (allowed_hosts or []) if entry.strip())
    app.add_middleware(HostGuardMiddleware, prefix=prefix, allowed_hosts=hosts)

    @app.get(f"{prefix}/api/v1/status", response_model=StatusModel,
             dependencies=[only_query_params()])
    def status() -> dict:
        return service.status()

    @app.post(f"{prefix}/api/v1/reload", response_model=StatusModel,
              dependencies=[only_query_params()])
    def reload() -> dict:
        service.reload()
        return service.status()

    @app.get(f"{prefix}/api/v1/diagnostics", response_model=DiagnosticsModel,
             dependencies=[only_query_params()])
    def diagnostics() -> dict:
        snapshot, _config = service.current()
        return {
            "snapshot_id": snapshot.snapshot_id,
            "diagnostics": [d.as_dict() for d in service.diagnostics()],
        }

    @app.get(f"{prefix}/api/v1/accounts", response_model=AccountsModel,
             dependencies=[only_query_params()])
    def accounts() -> dict:
        snapshot, _config = service.current()
        return {
            "snapshot_id": snapshot.snapshot_id,
            "accounts": service.accounts(),
        }

    @app.get(f"{prefix}/api/v1/dashboard", response_model=DashboardModel,
             dependencies=[only_query_params(
                 "nw_period", "nw_granularity", "ie_period", "ie_granularity",
                 "currency", "as_of")])
    def get_dashboard(
        nw_period: Period = "5y",
        nw_granularity: Granularity | None = None,
        ie_period: Period = "12m",
        ie_granularity: Granularity | None = None,
        currency: CurrencyParam = None,
        as_of: date | None = None,
    ) -> dict:
        snapshot, config = service.current()
        return dashboard(
            snapshot,
            config.widgets,
            nw_period=nw_period,
            nw_granularity=nw_granularity,
            ie_period=ie_period,
            ie_granularity=ie_granularity,
            currency=currency or snapshot.default_currency,
            as_of=as_of or date.today(),
        )

    @app.get(f"{prefix}/api/v1/reports/balance-sheet", response_model=BalanceSheetModel,
             dependencies=[only_query_params(
                 "as_of", "conversion", "currency", "show_zero", "show_closed")])
    def get_balance_sheet(
        as_of: date | None = None,
        conversion: Conversion = "market",
        currency: CurrencyParam = None,
        show_zero: bool | None = None,
        show_closed: bool | None = None,
    ) -> dict:
        snapshot, config = service.current()
        settings = config.settings
        return balance_sheet(
            snapshot,
            as_of=as_of or date.today(),
            mode=conversion,
            currency=currency or snapshot.default_currency,
            show_zero=settings.show_zero_balance_accounts if show_zero is None else show_zero,
            show_closed=settings.show_closed_accounts if show_closed is None else show_closed,
        )

    @app.get(f"{prefix}/api/v1/reports/income-statement",
             response_model=IncomeStatementModel,
             dependencies=[only_query_params(
                 "from", "to", "conversion", "currency", "tag",
                 "show_zero", "show_closed")])
    def get_income_statement(
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        conversion: Conversion = "market",
        currency: CurrencyParam = None,
        tag: str | None = None,
        show_zero: bool | None = None,
        show_closed: bool | None = None,
    ) -> dict:
        snapshot, config = service.current()
        settings = config.settings
        end = to or date.today()
        start = from_ or date(end.year, 1, 1)
        if start > end:
            raise HTTPException(
                status_code=422,
                detail=f"'from' ({start}) must not be after 'to' ({end})",
            )
        result = income_statement(
            snapshot,
            date_from=start,
            date_to=end,
            mode=conversion,
            currency=currency or snapshot.default_currency,
            show_zero=settings.show_zero_balance_accounts if show_zero is None else show_zero,
            show_closed=settings.show_closed_accounts if show_closed is None else show_closed,
            tag=tag,
        )
        result["from_"] = result.pop("from")
        return result

    @app.get(f"{prefix}/api/v1/reports/holdings", response_model=HoldingsModel,
             dependencies=[only_query_params("as_of", "currency")])
    def get_holdings(
        as_of: date | None = None,
        currency: CurrencyParam = None,
    ) -> dict:
        snapshot, _config = service.current()
        return holdings(
            snapshot,
            as_of=as_of or date.today(),
            currency=currency or snapshot.default_currency,
        )

    @app.get(f"{prefix}/api/v1/commodities", response_model=CommoditiesModel,
             dependencies=[only_query_params()])
    def get_commodities() -> dict:
        return commodities(service.current()[0])

    @app.get(
        f"{prefix}/api/v1/commodities/{{commodity}}",
        response_model=CommodityDetailModel,
        dependencies=[only_query_params()],
    )
    def get_commodity(commodity: str) -> dict:
        detail = commodity_detail(service.current()[0], commodity)
        if detail is None:
            raise HTTPException(status_code=404, detail="Unknown commodity")
        return detail

    @app.get(f"{prefix}/api/v1/journal", response_model=JournalModel,
             dependencies=[only_query_params(
                 "account", "tag", "from", "to", "q", "limit", "offset")])
    def get_journal(
        account: str | None = None,
        tag: str | None = None,
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        q: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict:
        if from_ is not None and to is not None and from_ > to:
            raise HTTPException(
                status_code=422,
                detail=f"'from' ({from_}) must not be after 'to' ({to})",
            )
        return journal(
            service.current()[0],
            account=account,
            tag=tag,
            date_from=from_,
            date_to=to,
            query=q,
            limit=limit,
            offset=offset,
        )

    @app.get(f"{prefix}/api/v1/journal/{{txn_id}}", response_model=TransactionModel,
             dependencies=[only_query_params()])
    def get_transaction(txn_id: str) -> dict:
        detail = service.transaction_detail(txn_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Transaction not found in snapshot")
        return detail

    # Unknown API paths are a JSON 404, never the SPA. Registered
    # after every real API route (first match wins) and before the
    # SPA catch-all.
    def api_not_found() -> JSONResponse:
        return JSONResponse({"detail": "Not found"}, status_code=404)

    def api_root() -> JSONResponse:
        # Bare /api: a pointer when the frontend is not built (dev),
        # otherwise just another unknown API path.
        if (STATIC_DIR / "index.html").exists():
            return api_not_found()
        return JSONResponse(
            {
                "fiboard": __version__,
                "message": "Frontend not built. Run ./scripts/build-frontend.sh "
                "or use the Vite dev server.",
                "api": f"{prefix}/api/v1/status",
            }
        )

    app.api_route(
        f"{prefix}/api",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )(api_root)
    app.api_route(
        f"{prefix}/api/{{path:path}}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )(api_not_found)

    def root_redirect() -> RedirectResponse:
        # Server-side redirect so the app root lands on the default page
        # immediately, without depending on the SPA booting or fetching
        # status first. default_page defaults to dashboard when no config
        # exists. The Location is path-only, so it stays correct behind a
        # TLS-terminating proxy regardless of forwarded host/proto.
        _snapshot, config = service.current()
        return RedirectResponse(
            f"{prefix}/{config.settings.default_page}", status_code=307
        )

    app.get("/", include_in_schema=False)(root_redirect)
    if prefix:
        # The bare prefix and prefix-with-slash both land on the app.
        app.get(prefix, include_in_schema=False)(root_redirect)
        app.get(f"{prefix}/", include_in_schema=False)(root_redirect)

    static_dir = STATIC_DIR
    if static_dir.is_dir() and (static_dir / "index.html").exists():
        assets = static_dir / "assets"
        if assets.is_dir():
            app.mount(f"{prefix}/assets", StaticFiles(directory=assets), name="assets")

        def index_response() -> Response:
            index = static_dir / "index.html"
            html = index.read_text(encoding="utf-8")
            # Theme before first paint: no flash of the wrong theme.
            # The toml theme (validated closed set) is the default; a
            # stored picker choice in localStorage wins over it.
            theme = service.current()[1].settings.theme
            html = html.replace("<html", f'<html data-theme="{theme}"', 1)
            theme_script = (
                "<script>try{var t=localStorage.getItem('fiboard-theme');"
                "if(['calm','terminal','editorial'].includes(t))"
                "document.documentElement.dataset.theme=t}catch(e){}</script>"
            )
            html = html.replace("<head>", f"<head>{theme_script}", 1)
            if prefix:
                # Tell the SPA its base path and point built asset URLs
                # under the prefix; the bundle itself is prefix-agnostic.
                html = html.replace('="/assets/', f'="{prefix}/assets/')
                # Root-level static files referenced from index.html
                # (favicon, touch icon, web app manifest). The manifest's
                # own URLs are relative, so its start_url/scope/icons
                # resolve under the prefix once it is served from there.
                for name in ("favicon.svg", "icon-192.png", "manifest.webmanifest"):
                    html = html.replace(f'="/{name}"', f'="{prefix}/{name}"')
                injection = (
                    f"<script>window.__FIBOARD_BASE__={json.dumps(prefix)};</script>"
                )
                html = html.replace("</head>", f"{injection}</head>", 1)
            return HTMLResponse(html, headers={"Cache-Control": "no-cache"})

        @app.get(f"{prefix}/{{path:path}}", include_in_schema=False)
        def spa(path: str) -> Response:
            candidate = (static_dir / path).resolve()
            if (
                path
                and candidate.is_file()
                and candidate.is_relative_to(static_dir.resolve())
                and candidate.name != "index.html"
            ):
                return FileResponse(candidate)
            return index_response()

    return app
