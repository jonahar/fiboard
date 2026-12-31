import { localIsoDate } from "./format";

const MONTH_VALUE = /^\d{4}-(0[1-9]|1[0-2])$/;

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

/** Inclusive range covering one whole calendar month. */
export function wholeMonthRange(month: string): { from: string; to: string } {
  const [year, monthNumber] = month.split("-").map(Number);
  return {
    from: localIsoDate(new Date(year, monthNumber - 1, 1)),
    // Day 0 of the next month is this month's last day.
    to: localIsoDate(new Date(year, monthNumber, 0)),
  };
}

/** Date range for an income-statement period preset, inclusive at
 * both ends. Whole month is not a preset: its button opens a
 * month picker and sets the
 * From/To range directly. Unknown presets fall back to year to
 * date, the page default. */
/** Patch for editing one bound of the displayed range. Both bounds
 * are written, so leaving a preset by editing one date keeps the
 * other bound exactly as displayed instead of silently dropping it
 * (the preset range lives only in the display, not the URL). An
 * emptied bound becomes unbounded. */
export function rangeEditPatch(
  range: { from?: string; to?: string },
  bound: "from" | "to",
  value: string,
): { from?: string; to?: string; preset: undefined } {
  return {
    from: bound === "from" ? value || undefined : range.from,
    to: bound === "to" ? value || undefined : range.to,
    preset: undefined,
  };
}

/** The preset to highlight, or undefined when explicit bounds are
 * set (a preset is only active while neither bound is in the URL). */
export function activePreset(search: {
  preset?: string;
  from?: string;
  to?: string;
}): string | undefined {
  if (search.from || search.to) return undefined;
  return search.preset ?? "ytd";
}

export function presetRange(
  preset: string | undefined,
  now: Date = new Date(),
): { from?: string; to?: string } {
  const iso = localIsoDate;
  switch (preset) {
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
