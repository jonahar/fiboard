/** Category breakdown rows for a donut, derived from one report
 * section (Income or Expenses): its level-2 children, largest first.
 *
 * At most `maxRows` rows are returned — the chart palette has ten
 * colors, so beyond that the tail collapses into a single "Other"
 * row instead of reusing colors. Each kept row carries its level-3
 * sub-accounts as `children` for the donut's outer ring; "Other"
 * has none. Zero rows are dropped (they have no slice), and
 * children without a total (unpriceable in this currency) are
 * excluded; the caller surfaces the section's incomplete flag.
 * Amounts arrive already sign-flipped for credit roots, so income
 * categories are positive here. Percents are shares of the signed
 * total; donutPercents renormalizes when a row is negative. */
export interface BreakdownChild {
  label: string;
  amount: string;
}

export interface BreakdownRow {
  label: string;
  amount: string;
  percent: string | null;
  children?: BreakdownChild[];
}

interface SectionChild {
  name: string;
  total: string | null;
  children?: { name: string; total: string | null }[];
}

export function categoryBreakdown(
  children: SectionChild[],
  maxRows = 10,
): { rows: BreakdownRow[]; total: string } {
  const entries = children
    .filter((child) => child.total !== null && Number(child.total) !== 0)
    .map((child) => ({
      label: child.name,
      amount: Number(child.total),
      children: (child.children ?? [])
        .filter((sub) => sub.total !== null && Number(sub.total) !== 0)
        .map((sub) => ({ label: sub.name, amount: Number(sub.total) }))
        .sort((a, b) => b.amount - a.amount || a.label.localeCompare(b.label)),
    }))
    .sort((a, b) => b.amount - a.amount || a.label.localeCompare(b.label));
  const total = entries.reduce((sum, entry) => sum + entry.amount, 0);
  const kept =
    entries.length <= maxRows
      ? entries
      : [
          ...entries.slice(0, maxRows - 1),
          {
            label: "Other",
            amount: entries
              .slice(maxRows - 1)
              .reduce((sum, entry) => sum + entry.amount, 0),
            children: [],
          },
        ];
  return {
    rows: kept.map((entry) => ({
      label: entry.label,
      amount: decimalString(entry.amount),
      percent: total !== 0 ? decimalString((entry.amount / total) * 100) : null,
      ...(entry.children.length > 0
        ? {
            children: entry.children.map((sub) => ({
              label: sub.label,
              amount: decimalString(sub.amount),
            })),
          }
        : {}),
    })),
    total: decimalString(total),
  };
}

/** Float sums like 0.1 + 0.2 print as 0.30000000000000004; amounts
 * only need display precision, so trim to 6 decimal places. */
function decimalString(value: number): string {
  return String(Number(value.toFixed(6)));
}
