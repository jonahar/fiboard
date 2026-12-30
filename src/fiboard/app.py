"""FastAPI application: versioned JSON API + static SPA serving."""

from __future__ import annotations

import ipaddress
import json
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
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


class AuthSeamMiddleware(BaseHTTPMiddleware):
    """Placeholder for the future single-password login.

    Today it only marks responses; the CLI refuses non-localhost binds
    without an explicit insecure override, so nothing is exposed
    unauthenticated by accident.
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["X-FiBoard-Auth"] = "disabled-local"
        return response


def is_localhost(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def create_app(service: LedgerService, prefix: str = "") -> FastAPI:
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
    app.add_middleware(AuthSeamMiddleware)

    @app.get(f"{prefix}/api/v1/status", response_model=StatusModel)
    def status() -> dict:
        return service.status()

    @app.post(f"{prefix}/api/v1/reload", response_model=StatusModel)
    def reload() -> dict:
        service.reload()
        return service.status()

    @app.get(f"{prefix}/api/v1/diagnostics", response_model=DiagnosticsModel)
    def diagnostics() -> dict:
        return {
            "snapshot_id": service.snapshot.snapshot_id,
            "diagnostics": [d.as_dict() for d in service.diagnostics()],
        }

    @app.get(f"{prefix}/api/v1/accounts", response_model=AccountsModel)
    def accounts() -> dict:
        return {
            "snapshot_id": service.snapshot.snapshot_id,
            "accounts": service.accounts(),
        }

    @app.get(f"{prefix}/api/v1/dashboard", response_model=DashboardModel)
    def get_dashboard(
        nw_period: Period = "5y",
        nw_granularity: Granularity | None = None,
        ie_period: Period = "12m",
        ie_granularity: Granularity | None = None,
        currency: str | None = None,
        as_of: date | None = None,
    ) -> dict:
        return dashboard(
            service.snapshot,
            service.config.widgets,
            nw_period=nw_period,
            nw_granularity=nw_granularity,
            ie_period=ie_period,
            ie_granularity=ie_granularity,
            currency=currency or service.snapshot.default_currency,
            as_of=as_of or date.today(),
        )

    @app.get(f"{prefix}/api/v1/reports/balance-sheet", response_model=BalanceSheetModel)
    def get_balance_sheet(
        as_of: date | None = None,
        conversion: Conversion = "market",
        currency: str | None = None,
        show_zero: bool | None = None,
        show_closed: bool | None = None,
    ) -> dict:
        settings = service.config.settings
        return balance_sheet(
            service.snapshot,
            as_of=as_of or date.today(),
            mode=conversion,
            currency=currency or service.snapshot.default_currency,
            show_zero=settings.show_zero_balance_accounts if show_zero is None else show_zero,
            show_closed=settings.show_closed_accounts if show_closed is None else show_closed,
        )

    @app.get(f"{prefix}/api/v1/reports/income-statement", response_model=IncomeStatementModel)
    def get_income_statement(
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        conversion: Conversion = "market",
        currency: str | None = None,
        tag: str | None = None,
        show_zero: bool | None = None,
        show_closed: bool | None = None,
    ) -> dict:
        settings = service.config.settings
        end = to or date.today()
        start = from_ or date(end.year, 1, 1)
        result = income_statement(
            service.snapshot,
            date_from=start,
            date_to=end,
            mode=conversion,
            currency=currency or service.snapshot.default_currency,
            show_zero=settings.show_zero_balance_accounts if show_zero is None else show_zero,
            show_closed=settings.show_closed_accounts if show_closed is None else show_closed,
            tag=tag,
        )
        result["from_"] = result.pop("from")
        return result

    @app.get(f"{prefix}/api/v1/reports/holdings", response_model=HoldingsModel)
    def get_holdings(
        as_of: date | None = None,
        currency: str | None = None,
    ) -> dict:
        return holdings(
            service.snapshot,
            as_of=as_of or date.today(),
            currency=currency or service.snapshot.default_currency,
        )

    @app.get(f"{prefix}/api/v1/commodities", response_model=CommoditiesModel)
    def get_commodities() -> dict:
        return commodities(service.snapshot)

    @app.get(
        f"{prefix}/api/v1/commodities/{{commodity}}",
        response_model=CommodityDetailModel,
    )
    def get_commodity(commodity: str) -> dict:
        detail = commodity_detail(service.snapshot, commodity)
        if detail is None:
            raise HTTPException(status_code=404, detail="Unknown commodity")
        return detail

    @app.get(f"{prefix}/api/v1/journal", response_model=JournalModel)
    def get_journal(
        account: str | None = None,
        tag: str | None = None,
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        q: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict:
        return journal(
            service.snapshot,
            account=account,
            tag=tag,
            date_from=from_,
            date_to=to,
            query=q,
            limit=limit,
            offset=offset,
        )

    @app.get(f"{prefix}/api/v1/journal/{{txn_id}}", response_model=TransactionModel)
    def get_transaction(txn_id: str) -> dict:
        detail = service.transaction_detail(txn_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Transaction not found in snapshot")
        return detail

    def root_redirect() -> RedirectResponse:
        # Server-side redirect so the app root lands on the default page
        # immediately, without depending on the SPA booting or fetching
        # status first. default_page defaults to dashboard when no config
        # exists. The Location is path-only, so it stays correct behind a
        # TLS-terminating proxy regardless of forwarded host/proto.
        return RedirectResponse(
            f"{prefix}/{service.config.settings.default_page}", status_code=307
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
            theme = service.config.settings.theme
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

    else:

        @app.get(f"{prefix}/api", include_in_schema=False)
        def api_root() -> JSONResponse:
            return JSONResponse(
                {
                    "fiboard": __version__,
                    "message": "Frontend not built. Run ./scripts/build-frontend.sh "
                    "or use the Vite dev server.",
                    "api": f"{prefix}/api/v1/status",
                }
            )

    return app
