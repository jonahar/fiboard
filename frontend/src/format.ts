/** Display formatting. Amounts arrive as decimal strings; parsing to
 * number happens only here, for presentation, never for math that feeds
 * back into totals. */

export function formatMoney(amount: string | null | undefined, currency: string | null): string {
  if (amount === null || amount === undefined) return "—";
  const value = Number(amount);
  if (!Number.isFinite(value)) return amount;
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: currency ?? "USD",
      currencyDisplay: "narrowSymbol",
      maximumFractionDigits: 2,
    }).format(value);
  } catch {
    return `${value.toLocaleString(undefined, { maximumFractionDigits: 2 })} ${currency ?? ""}`.trim();
  }
}

/** Compact money for chart axes, e.g. $1.2M, ₪340K. Some ICU builds
 * render whole compact values with a trailing ".0" ($340.0K); strip it
 * so axis labels are identical across environments. */
export function formatCompactMoney(amount: number, currency: string | null): string {
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: currency ?? "USD",
      currencyDisplay: "narrowSymbol",
      notation: "compact",
      maximumFractionDigits: 1,
    })
      .format(amount)
      .replace(/\.0(?=[A-Za-z])/, "");
  } catch {
    return `${amount.toLocaleString(undefined, { notation: "compact" })} ${currency ?? ""}`.trim();
  }
}

export function formatUnits(amount: string, commodity: string): string {
  const value = Number(amount);
  const text = Number.isFinite(value)
    ? value.toLocaleString(undefined, { maximumFractionDigits: 6 })
    : amount;
  return `${text} ${commodity}`;
}

export function formatPercent(amount: string | null | undefined): string {
  if (amount === null || amount === undefined) return "—";
  const value = Number(amount);
  if (!Number.isFinite(value)) return amount;
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

/** ISO date (YYYY-MM-DD) in local time. toISOString() is UTC, which
 * shifts the day in UTC+ timezones (local midnight Jan 1 -> Dec 31). */
export function localIsoDate(day: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
}

export function todayIso(): string {
  return localIsoDate(new Date());
}
