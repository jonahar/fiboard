import type { HoldingRow } from "./api";

/** Client-side sorting for the holdings table. All rows are already in
 * the browser, so sorting needs no API round-trip; the choice lives in
 * the URL (?sort=…&dir=…) like the other report controls. */

export type HoldingsSortKey =
  | "holding"
  | "units"
  | "average_cost"
  | "price"
  | "cost_basis"
  | "market_value"
  | "gain"
  | "gain_percent";

export type SortDirection = "asc" | "desc";

export const HOLDINGS_SORT_KEYS: HoldingsSortKey[] = [
  "holding",
  "units",
  "average_cost",
  "price",
  "cost_basis",
  "market_value",
  "gain",
  "gain_percent",
];

export function isHoldingsSortKey(
  value: string | undefined,
): value is HoldingsSortKey {
  return HOLDINGS_SORT_KEYS.includes(value as HoldingsSortKey);
}

/** First click on a column: largest first for numbers, A–Z for names. */
export function defaultDirection(key: HoldingsSortKey): SortDirection {
  return key === "holding" ? "asc" : "desc";
}

function numericValue(row: HoldingRow, key: HoldingsSortKey): number | null {
  if (key === "holding") return null;
  const raw = row[key];
  if (raw === null) return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

function tiebreak(a: HoldingRow, b: HoldingRow): number {
  return (
    a.commodity.localeCompare(b.commodity) || a.account.localeCompare(b.account)
  );
}

export function sortHoldings(
  rows: HoldingRow[],
  key: HoldingsSortKey,
  direction: SortDirection,
): HoldingRow[] {
  const sign = direction === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    if (key === "holding") return sign * tiebreak(a, b);
    const av = numericValue(a, key);
    const bv = numericValue(b, key);
    // Rows that could not be valued (missing price) always sink to the
    // bottom, whichever way the column is sorted.
    if (av === null && bv === null) return tiebreak(a, b);
    if (av === null) return 1;
    if (bv === null) return -1;
    if (av !== bv) return sign * (av - bv);
    return tiebreak(a, b);
  });
}
