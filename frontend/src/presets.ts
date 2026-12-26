import { localIsoDate } from "./format";

const MONTH_VALUE = /^\d{4}-(0[1-9]|1[0-2])$/;

function monthValue(year: number, monthIndex: number): string {
  return `${year}-${String(monthIndex + 1).padStart(2, "0")}`;
}

/** "YYYY-MM" for the previous calendar month, the whole-month
 * preset's default selection. */
export function previousMonthValue(now: Date = new Date()): string {
  const prev = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  return monthValue(prev.getFullYear(), prev.getMonth());
}

/** "YYYY-MM" for the current calendar month. */
export function currentMonthValue(now: Date = new Date()): string {
  return monthValue(now.getFullYear(), now.getMonth());
}

/** The "YYYY-MM" month a range covers exactly, end to end, or
 * undefined when the range is not precisely one whole month. */
export function wholeMonthValue(range: {
  from?: string;
  to?: string;
}): string | undefined {
  const match = range.from?.match(/^(\d{4}-\d{2})-01$/);
  if (!match || !MONTH_VALUE.test(match[1])) return undefined;
  return wholeMonthRange(match[1]).to === range.to ? match[1] : undefined;
}

/** Short label for a "YYYY-MM" month value, e.g. "Nov 2026". */
export function monthLabel(value: string): string {
  const [year, month] = value.split("-").map(Number);
  return new Date(year, month - 1, 1).toLocaleDateString("en-US", {
    month: "short",
    year: "numeric",
  });
}

/** Inclusive range covering one whole calendar month. An absent or
 * malformed month value falls back to the previous month. */
export function wholeMonthRange(
  month: string | undefined,
  now: Date = new Date(),
): { from: string; to: string } {
  const value = month && MONTH_VALUE.test(month) ? month : previousMonthValue(now);
  const [year, monthNumber] = value.split("-").map(Number);
  return {
    from: localIsoDate(new Date(year, monthNumber - 1, 1)),
    // Day 0 of the next month is this month's last day.
    to: localIsoDate(new Date(year, monthNumber, 0)),
  };
}

/** Date range for an income-statement period preset, inclusive at
 * both ends. "This month" runs from the 1st to today; "Whole month"
 * covers the selected calendar month end to end (default: the
 * previous month; "last-month" is its old name, kept working).
 * Unknown presets fall back to year to date, the page default. */
export function presetRange(
  preset: string | undefined,
  now: Date = new Date(),
  month?: string,
): { from?: string; to?: string } {
  const iso = localIsoDate;
  switch (preset) {
    case "month":
      return { from: iso(new Date(now.getFullYear(), now.getMonth(), 1)), to: iso(now) };
    case "whole-month":
    case "last-month":
      return wholeMonthRange(month, now);
    case "last-12-months": {
      const start = new Date(now);
      start.setFullYear(start.getFullYear() - 1);
      start.setDate(start.getDate() + 1);
      return { from: iso(start), to: iso(now) };
    }
    case "all":
      return { from: "1970-01-01", to: iso(now) };
    default:
      return { from: `${now.getFullYear()}-01-01`, to: iso(now) };
  }
}
