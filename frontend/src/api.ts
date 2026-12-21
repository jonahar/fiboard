import type { components } from "./api-types";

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
  status: () => getJson<Status>("/api/v1/status"),
  reload: async (): Promise<Status> => {
    const response = await fetch("/api/v1/reload", { method: "POST" });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    return (await response.json()) as Status;
  },
  diagnostics: () => getJson<Diagnostics>("/api/v1/diagnostics"),
  dashboard: (p: {
    period?: string;
    granularity?: string;
    currency?: string;
    as_of?: string;
  }) => getJson<Dashboard>(`/api/v1/dashboard${qs(p)}`),
  accounts: () => getJson<Accounts>("/api/v1/accounts"),
  balanceSheet: (p: { as_of?: string; conversion: string; currency?: string }) =>
    getJson<BalanceSheet>(`/api/v1/reports/balance-sheet${qs(p)}`),
  incomeStatement: (p: { from?: string; to?: string; conversion: string; currency?: string }) =>
    getJson<IncomeStatement>(`/api/v1/reports/income-statement${qs(p)}`),
  holdings: (p: { as_of?: string; currency?: string }) =>
    getJson<Holdings>(`/api/v1/reports/holdings${qs(p)}`),
  journal: (p: {
    account?: string;
    tag?: string;
    from?: string;
    to?: string;
    q?: string;
    limit: number;
    offset: number;
  }) => getJson<Journal>(`/api/v1/journal${qs(p)}`),
  transaction: (id: string) => getJson<Transaction>(`/api/v1/journal/${id}`),
};
