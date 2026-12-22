/** Percent shown next to a donut slice.
 *
 * Slices are drawn renormalized over the positive rows only (a
 * negative group cannot be a slice). With all-positive rows the
 * backend percent (share of the signed total) already matches the
 * slice, so it is used as-is. When a negative row exists, the
 * displayed percent is recomputed as share of the positive total —
 * for negative rows too, so every percent shares one denominator
 * and slice size agrees with the number next to it. */
export function donutPercents(
  rows: { amount: string; percent: string | null }[],
): (number | null)[] {
  const amounts = rows.map((r) => Number(r.amount));
  const hasNegative = amounts.some((a) => a < 0);
  const positiveTotal = amounts.reduce((sum, a) => sum + Math.max(0, a), 0);
  if (!hasNegative || positiveTotal <= 0) {
    return rows.map((r) => (r.percent === null ? null : Number(r.percent)));
  }
  return amounts.map((a) => (a / positiveTotal) * 100);
}
