import { localIsoDate } from "./format";

/** Date range for an income-statement period preset, inclusive at
 * both ends. "This month" and "Last month" are calendar months:
 * this month runs from the 1st to today, last month is the whole
 * previous calendar month. Unknown presets fall back to year to
 * date, which is also the page default. */
export function presetRange(
  preset: string | undefined,
  now: Date = new Date(),
): { from?: string; to?: string } {
  const iso = localIsoDate;
  switch (preset) {
    case "month":
      return { from: iso(new Date(now.getFullYear(), now.getMonth(), 1)), to: iso(now) };
    case "last-month":
      return {
        from: iso(new Date(now.getFullYear(), now.getMonth() - 1, 1)),
        // Day 0 of this month is the last day of the previous month.
        to: iso(new Date(now.getFullYear(), now.getMonth(), 0)),
      };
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
