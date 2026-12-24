/** Category breakdown rows for a donut, derived from one report
 * section (Income or Expenses): its level-2 children, largest first.
 *
 * Selection is threshold-based, not a count cap: every positive
 * category whose share of the positive total is at least
 * `minShare` (1.5%) gets its own slice; smaller positive categories
 * collapse into a single "Other" row (omitted when nothing folds).
 * The share denominator is the positive total — the same one
 * donutPercents uses for displayed percents when a negative row
 * exists — so a category's slice, its percent, and its inclusion
 * all agree. Exactly 1.5% is included.
 *
 * Negative categories are never folded into "Other" (that would
 * distort its amount and hide the negative-group note): they stay
 * as their own rows, listed after "Other", not drawn as slices.
 * If no positive category reaches the threshold (many tiny
 * categories), the largest nine are shown plus "Other", so the
 * chart never degenerates to a single "Other" slice.
 *
 * Each kept row carries its level-3 sub-accounts as `children` for
 * the donut's outer ring; "Other" has none. Zero rows are dropped
 * (they have no slice), and children without a total (unpriceable
 * in this currency) are excluded; the caller surfaces the
 * section's incomplete flag. Amounts arrive already sign-flipped
 * for credit roots, so income categories are positive here.
 * Percents are shares of the signed total; donutPercents
 * renormalizes when a row is negative. */
export interface BreakdownChild {
  label: string;
  amount: string;
}

export interface BreakdownRow {
  label: string;
  amount: string;
  percent: string | null;
  children?: BreakdownChild[];
  /** The aggregated tail row; rendered in a neutral color. */
  other?: boolean;
}

interface SectionChild {
  name: string;
  total: string | null;
  children?: { name: string; total: string | null }[];
}

/** Minimum share of the positive total for a category to get its
 * own slice instead of folding into "Other". */
export const MIN_SLICE_SHARE = 0.015;

/** Rows shown when no category reaches the threshold. */
const FALLBACK_ROWS = 9;

export function categoryBreakdown(
  children: SectionChild[],
  minShare = MIN_SLICE_SHARE,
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
  const positiveTotal = entries.reduce(
    (sum, entry) => sum + Math.max(0, entry.amount),
    0,
  );
  const positives = entries.filter((entry) => entry.amount > 0);
  const negatives = entries.filter((entry) => entry.amount < 0);
  // Tiny epsilon so a category at exactly the threshold is kept
  // despite binary floating-point representation.
  const passing = positives.filter(
    (entry) => entry.amount / positiveTotal >= minShare - 1e-12,
  );
  const keptPositives =
    passing.length > 0 ? passing : positives.slice(0, FALLBACK_ROWS);
  const folded = positives.slice(keptPositives.length);
  const kept: (typeof entries)[number][] = [...keptPositives];
  if (folded.length > 0) {
    kept.push({
      label: "Other",
      amount: folded.reduce((sum, entry) => sum + entry.amount, 0),
      children: [],
    });
  }
  kept.push(...negatives);
  return {
    rows: kept.map((entry, index) => ({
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
      ...(folded.length > 0 && index === keptPositives.length
        ? { other: true }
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
