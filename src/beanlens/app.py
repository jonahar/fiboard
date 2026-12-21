"""FastAPI application: versioned JSON API + static SPA serving."""

from __future__ import annotations

import ipaddress
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from . import __version__
from .core import balance_sheet, holdings, income_statement, journal
from .dashboard import dashboard
from .models import (
    AccountsModel,
    BalanceSheetModel,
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
Granularity = Literal["monthly", "quarterly", "yearly"]


class AuthSeamMiddleware(BaseHTTPMiddleware):
    """Placeholder for the future single-password login.

    Today it only marks responses; the CLI refuses non-localhost binds
    without an explicit insecure override, so nothing is exposed
    unauthenticated by accident.
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["X-Beanlens-Auth"] = "disabled-local"
        return response


def is_localhost(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def create_app(service: LedgerService) -> FastAPI:
    app = FastAPI(title="Beanlens API", version=__version__)
    app.add_middleware(AuthSeamMiddleware)

    @app.get("/api/v1/status", response_model=StatusModel)
    def status() -> dict:
        return service.status()

    @app.post("/api/v1/reload", response_model=StatusModel)
    def reload() -> dict:
        service.reload()
        return service.status()

    @app.get("/api/v1/diagnostics", response_model=DiagnosticsModel)
    def diagnostics() -> dict:
        return {
            "snapshot_id": service.snapshot.snapshot_id,
            "diagnostics": [d.as_dict() for d in service.diagnostics()],
        }

    @app.get("/api/v1/accounts", response_model=AccountsModel)
    def accounts() -> dict:
        return {
            "snapshot_id": service.snapshot.snapshot_id,
            "accounts": service.accounts(),
        }

    @app.get("/api/v1/dashboard", response_model=DashboardModel)
    def get_dashboard(
        period: Period = "12m",
        granularity: Granularity | None = None,
        currency: str | None = None,
        as_of: date | None = None,
    ) -> dict:
        return dashboard(
            service.snapshot,
            service.config.widgets,
            period=period,
            granularity=granularity,
            currency=currency or service.snapshot.default_currency,
            as_of=as_of or date.today(),
        )

    @app.get("/api/v1/reports/balance-sheet", response_model=BalanceSheetModel)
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

    @app.get("/api/v1/reports/income-statement", response_model=IncomeStatementModel)
    def get_income_statement(
        from_: Annotated[date | None, Query(alias="from")] = None,
        to: date | None = None,
        conversion: Conversion = "market",
        currency: str | None = None,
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
        )
        result["from_"] = result.pop("from")
        return result

    @app.get("/api/v1/reports/holdings", response_model=HoldingsModel)
    def get_holdings(
        as_of: date | None = None,
        currency: str | None = None,
    ) -> dict:
        return holdings(
            service.snapshot,
            as_of=as_of or date.today(),
            currency=currency or service.snapshot.default_currency,
        )

    @app.get("/api/v1/journal", response_model=JournalModel)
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

    @app.get("/api/v1/journal/{txn_id}", response_model=TransactionModel)
    def get_transaction(txn_id: str) -> dict:
        detail = service.transaction_detail(txn_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Transaction not found in snapshot")
        return detail

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        # Server-side redirect so / lands on the default page immediately,
        # without depending on the SPA booting or fetching status first.
        # default_page defaults to balance-sheet when no config exists.
        return RedirectResponse(f"/{service.config.settings.default_page}", status_code=307)

    static_dir = Path(__file__).parent / "static"
    if static_dir.is_dir() and (static_dir / "index.html").exists():
        assets = static_dir / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            candidate = static_dir / path
            if path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(
                static_dir / "index.html", headers={"Cache-Control": "no-cache"}
            )

    else:

        @app.get("/api", include_in_schema=False)
        def api_root() -> JSONResponse:
            return JSONResponse(
                {
                    "beanlens": __version__,
                    "message": "Frontend not built. Run ./scripts/build-frontend.sh "
                    "or use the Vite dev server.",
                    "api": "/api/v1/status",
                }
            )

    return app
