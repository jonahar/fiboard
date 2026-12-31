"""Pydantic API models. Money is always a decimal string."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class SettingsModel(BaseModel):
    default_page: str
    theme: str
    show_zero_balance_accounts: bool
    show_closed_accounts: bool


class AccountRootsModel(BaseModel):
    assets: str
    liabilities: str
    equity: str
    income: str
    expenses: str


class StatusModel(BaseModel):
    snapshot_id: str
    title: str
    ledger_file: str
    loaded_at: str
    stale: bool
    operating_currencies: list[str]
    default_currency: str
    conversion_currencies: list[str]
    settings: SettingsModel
    config_file: str | None
    diagnostics_count: int
    account_roots: AccountRootsModel
    transaction_count: int
    tags: list[str]
    first_date: str | None
    last_date: str | None
    today: str


class DiagnosticModel(BaseModel):
    severity: str
    kind: str
    message: str
    filename: str | None
    lineno: int | None
    detail: str | None


class DiagnosticsModel(BaseModel):
    snapshot_id: str
    diagnostics: list[DiagnosticModel]


class WarningModel(BaseModel):
    kind: str
    severity: str
    commodity: str
    target: str
    message: str
    account: str | None = None


class UnitAmountModel(BaseModel):
    commodity: str
    amount: str


class TreeNodeModel(BaseModel):
    account: str
    name: str
    total: str | None
    currency: str | None
    incomplete: bool
    units: list[UnitAmountModel]
    residuals: list[UnitAmountModel]
    children: list[TreeNodeModel]


class BalanceSheetModel(BaseModel):
    snapshot_id: str
    as_of: str
    conversion: str
    currency: str
    sections: list[TreeNodeModel]
    totals: dict[str, Any]
    warnings: list[WarningModel]


class IncomeStatementModel(BaseModel):
    snapshot_id: str
    from_: str
    to: str
    tag: str | None = None
    conversion: str
    currency: str
    sections: list[TreeNodeModel]
    totals: dict[str, Any]
    warnings: list[WarningModel]

    model_config = {"populate_by_name": True}


class HoldingLotModel(BaseModel):
    units: str
    cost_per_unit: str


class HoldingRowModel(BaseModel):
    account: str
    commodity: str
    units: str
    cost_currency: str
    average_cost: str
    price: str | None
    price_date: str | None
    cost_basis: str | None
    market_value: str | None
    gain: str | None
    gain_percent: str | None
    lots: list[HoldingLotModel]


class HoldingsModel(BaseModel):
    snapshot_id: str
    as_of: str
    currency: str
    rows: list[HoldingRowModel]
    totals: dict[str, Any]
    warnings: list[WarningModel]


class CostModel(BaseModel):
    amount: str
    currency: str
    date: str | None = None
    label: str | None = None


class PriceModel(BaseModel):
    amount: str
    currency: str


class PostingModel(BaseModel):
    account: str
    amount: str | None
    currency: str | None
    cost: CostModel | None
    price: PriceModel | None
    flag: str | None
    meta: dict[str, Any] | None = None


class TransactionModel(BaseModel):
    id: str
    date: str
    flag: str | None
    payee: str | None
    narration: str | None
    tags: list[str]
    links: list[str]
    meta: dict[str, Any]
    postings: list[PostingModel]
    filename: str | None
    lineno: int | None
    snapshot_id: str | None = None


class JournalModel(BaseModel):
    snapshot_id: str
    total: int
    limit: int
    offset: int
    transactions: list[TransactionModel]


class AccountModel(BaseModel):
    account: str
    opened: str | None
    closed: str | None


class AccountsModel(BaseModel):
    snapshot_id: str
    accounts: list[AccountModel]


class NetWorthPointModel(BaseModel):
    date: str
    label: str
    market: str
    book: str
    gain: str | None
    incomplete: bool


class IncomeExpensesBucketModel(BaseModel):
    label: str
    start: str
    end: str
    income: str
    expenses: str
    incomplete: bool


class OverviewModel(BaseModel):
    net_worth: list[NetWorthPointModel]
    income_expenses: list[IncomeExpensesBucketModel]
    warnings: list[WarningModel]


class WidgetRowModel(BaseModel):
    label: str
    amount: str
    percent: str | None


class WidgetPointModel(BaseModel):
    date: str
    label: str
    value: str
    incomplete: bool


class WidgetSeriesModel(BaseModel):
    label: str
    points: list[WidgetPointModel]


class WidgetBucketValueModel(BaseModel):
    label: str
    value: str


class WidgetBucketModel(BaseModel):
    label: str
    start: str
    end: str
    values: list[WidgetBucketValueModel]
    incomplete: bool


class WidgetModel(BaseModel):
    title: str
    type: str
    currency: str
    error: str | None
    rows: list[WidgetRowModel]
    series: list[WidgetSeriesModel]
    buckets: list[WidgetBucketModel]
    total: str | None
    incomplete: bool
    warnings: list[WarningModel]


class DashboardModel(BaseModel):
    snapshot_id: str
    currency: str
    as_of: str
    nw_period: str
    nw_granularity: str
    ie_period: str
    ie_granularity: str
    overview: OverviewModel
    widgets: list[WidgetModel]


class LatestPriceModel(BaseModel):
    currency: str
    amount: str
    date: str


class CommodityModel(BaseModel):
    commodity: str
    meta: dict[str, Any]
    held_units: str | None
    latest_prices: list[LatestPriceModel]
    price_count: int
    first_price_date: str | None
    last_price_date: str | None


class CommoditiesModel(BaseModel):
    snapshot_id: str
    commodities: list[CommodityModel]


class CommodityPositionModel(BaseModel):
    account: str
    units: str
    cost_currency: str | None
    average_cost: str | None


class PricePointModel(BaseModel):
    date: str
    amount: str


class PriceHistoryModel(BaseModel):
    currency: str
    points: list[PricePointModel]


class CommodityDetailModel(CommodityModel):
    snapshot_id: str
    positions: list[CommodityPositionModel]
    price_history: list[PriceHistoryModel]
