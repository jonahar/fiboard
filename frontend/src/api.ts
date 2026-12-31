import type { components } from "./api-types";
import { withBase } from "./base";

export type Status = components["schemas"]["StatusModel"];
export type BalanceSheet = components["schemas"]["BalanceSheetModel"];
export type IncomeStatement = components["schemas"]["IncomeStatementModel"];
export type Holdings = components["schemas"]["HoldingsModel"];
export type HoldingRow = components["schemas"]["HoldingRowModel"];
export type Journal = components["schemas"]["JournalModel"];
export type Transaction = components["schemas"]["TransactionModel"];
export type TreeNode = components["schemas"]["TreeNodeModel"];
export type Diagnostics = components["schemas"]["DiagnosticsModel"];
export type Accounts = components["schemas"]["AccountsModel"];
export type Dashboard = components["schemas"]["DashboardModel"];
export type DashboardWidget = components["schemas"]["WidgetModel"];
export type Commodities = components["schemas"]["CommoditiesModel"];
export type Commodity = components["schemas"]["CommodityModel"];
export type CommodityDetail = components["schemas"]["CommodityDetailModel"];

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return (await response.json()) as T;
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  status: () => getJson<Status>(withBase("/api/v1/status")),
  reload: async (): Promise<Status> => {
    // Custom header: cross-site simple requests cannot set it, which
    // is the server's CSRF check for API writes.
    const response = await fetch(withBase("/api/v1/reload"), {
      method: "POST",
      headers: { "X-FiBoard-Request": "1" },
    });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return (await response.json()) as Status;
  },
  diagnostics: () => getJson<Diagnostics>(withBase("/api/v1/diagnostics")),
  dashboard: (p: {
    nw_period?: string;
    nw_granularity?: string;
    ie_period?: string;
    ie_granularity?: string;
    currency?: string;
    as_of?: string;
  }) => getJson<Dashboard>(withBase(`/api/v1/dashboard${qs(p)}`)),
  accounts: () => getJson<Accounts>(withBase("/api/v1/accounts")),
  balanceSheet: (p: { as_of?: string; conversion: string; currency?: string }) =>
    getJson<BalanceSheet>(withBase(`/api/v1/reports/balance-sheet${qs(p)}`)),
  incomeStatement: (p: {
    from?: string;
    to?: string;
    conversion: string;
    currency?: string;
    tag?: string;
  }) =>
    getJson<IncomeStatement>(withBase(`/api/v1/reports/income-statement${qs(p)}`)),
  holdings: (p: { as_of?: string; currency?: string }) =>
    getJson<Holdings>(withBase(`/api/v1/reports/holdings${qs(p)}`)),
  commodities: () => getJson<Commodities>(withBase("/api/v1/commodities")),
  commodity: (commodity: string) =>
    getJson<CommodityDetail>(
      withBase(`/api/v1/commodities/${encodeURIComponent(commodity)}`),
    ),
  journal: (p: {
    account?: string;
    tag?: string;
    from?: string;
    to?: string;
    q?: string;
    limit: number;
    offset: number;
  }) => getJson<Journal>(withBase(`/api/v1/journal${qs(p)}`)),
  transaction: (id: string) => getJson<Transaction>(withBase(`/api/v1/journal/${id}`)),
};
