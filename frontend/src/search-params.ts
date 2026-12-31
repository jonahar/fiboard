/**
 * URL search-param validation for every route.
 *
 * The router JSON-parses search values, so `?q=123` arrives as a
 * number and `?q={...}` as an object; identity-cast validators let
 * those reach components that call string methods and crash, and let
 * invalid enums reach the API and strand the controls. These
 * validators coerce scalars to strings, allowlist enums, check date
 * shape, and drop everything else, so a hand-edited or stale link
 * falls back to defaults with usable controls.
 */
import { HOLDINGS_SORT_KEYS } from "./holdings-sort";

export type Conversion = "market" | "cost" | "units";

export interface ReportSearch {
  conversion?: Conversion;
  currency?: string;
  as_of?: string;
  from?: string;
  to?: string;
  preset?: string;
  sort?: string;
}
export interface IncomeSearch extends ReportSearch {
  tag?: string;
}
export interface HoldingsSearch extends ReportSearch {
  sort?: string;
  dir?: string;
}
export interface DashboardSearch {
  nw_period?: string;
  nw_granularity?: string;
  ie_period?: string;
  ie_granularity?: string;
  currency?: string;
  as_of?: string;
}
export interface CommoditiesSearch {
  q?: string;
}
export interface JournalSearch {
  account?: string;
  tag?: string;
  from?: string;
  to?: string;
  q?: string;
}

type RawSearch = Record<string, unknown>;

/** Scalars coerce to string (a typed "123" search must survive a
 * reload); objects/arrays/null drop. Empty strings drop too, so a
 * cleared field means "unset", not a blank value. */
function asString(value: unknown): string | undefined {
  if (typeof value === "string") return value || undefined;
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return undefined;
}

function asEnum<T extends string>(
  value: unknown,
  allowed: readonly T[],
): T | undefined {
  const text = asString(value);
  return allowed.includes(text as T) ? (text as T) : undefined;
}

/** A real calendar date in YYYY-MM-DD form (2024-02-30 drops). */
function asDate(value: unknown): string | undefined {
  const text = asString(value);
  const match = text?.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return undefined;
  const [year, month, day] = match.slice(1).map(Number);
  if (month < 1 || month > 12 || day < 1) return undefined;
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const daysInMonth = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return day <= daysInMonth[month - 1] ? text : undefined;
}

/** Uppercase commodity/currency name; anything else would only
 * produce an incomplete zero total, so fall back to the default. */
function asCurrency(value: unknown): string | undefined {
  const text = asString(value);
  return text && /^[A-Z][A-Z0-9'._-]*$/.test(text) ? text : undefined;
}

const CONVERSIONS = ["market", "cost", "units"] as const;
const PERIODS = ["6m", "12m", "2y", "5y", "all"] as const;
const GRANULARITIES = ["monthly", "yearly"] as const;
const TREE_SORTS = ["name", "amount-desc", "amount-asc"] as const;
const PRESETS = ["ytd", "last-12-months", "all"] as const;

export function validateDashboardSearch(s: RawSearch): DashboardSearch {
  return {
    nw_period: asEnum(s.nw_period, PERIODS),
    nw_granularity: asEnum(s.nw_granularity, GRANULARITIES),
    ie_period: asEnum(s.ie_period, PERIODS),
    ie_granularity: asEnum(s.ie_granularity, GRANULARITIES),
    currency: asCurrency(s.currency),
    as_of: asDate(s.as_of),
  };
}

export function validateReportSearch(s: RawSearch): ReportSearch {
  return {
    conversion: asEnum(s.conversion, CONVERSIONS),
    currency: asCurrency(s.currency),
    as_of: asDate(s.as_of),
    from: asDate(s.from),
    to: asDate(s.to),
    preset: asEnum(s.preset, PRESETS),
    sort: asEnum(s.sort, TREE_SORTS),
  };
}

export function validateIncomeSearch(s: RawSearch): IncomeSearch {
  return { ...validateReportSearch(s), tag: asString(s.tag) };
}

export function validateHoldingsSearch(s: RawSearch): HoldingsSearch {
  return {
    conversion: asEnum(s.conversion, CONVERSIONS),
    currency: asCurrency(s.currency),
    as_of: asDate(s.as_of),
    sort: asEnum(s.sort, HOLDINGS_SORT_KEYS),
    dir: asEnum(s.dir, ["asc", "desc"] as const),
  };
}

export function validateCommoditiesSearch(s: RawSearch): CommoditiesSearch {
  return { q: asString(s.q) };
}

export function validateJournalSearch(s: RawSearch): JournalSearch {
  return {
    account: asString(s.account),
    tag: asString(s.tag),
    from: asDate(s.from),
    to: asDate(s.to),
    q: asString(s.q),
  };
}
