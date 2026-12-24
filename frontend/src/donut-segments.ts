import { donutPercents } from "./donut-percent";

/** Segment geometry for the Donut chart, including the optional
 * outer ring of sub-accounts (variant B): the outer ring is present
 * for every row when any row has positive children — leaf rows and
 * "Other" get one solid segment in the parent color, rows with
 * children get one shaded segment per positive child. Fractions are
 * shares of the full circle, renormalized over positive rows (a
 * negative row cannot be a slice, matching donutPercents).
 *
 * A row's outer segments always fill exactly the row's inner sweep:
 * when positive children sum to less than the parent (direct
 * postings to the category itself, or negative children offsetting),
 * the remainder is a solid segment labelled "(direct)"; when they
 * sum to more, they scale down proportionally. Tooltip amounts stay
 * exact either way. Negative children are never drawn; the caller
 * notes them via `hasNegativeChildren`. */
export interface DonutChild {
  label: string;
  amount: string;
}

export interface DonutRow {
  label: string;
  amount: string;
  percent: string | null;
  children?: DonutChild[];
  /** Aggregated tail row ("Other"); rendered neutral. */
  other?: boolean;
}

export interface OuterSegment {
  label: string;
  amount: number;
  fraction: number;
  start: number;
  /** Index into the shade pattern; null = solid parent color. */
  shade: number | null;
  /** leaf = row has no children (outer segment is the row itself);
   * direct = remainder not covered by positive children. */
  kind: "sub" | "leaf" | "direct";
}

export interface DonutSegment {
  row: DonutRow;
  percent: number | null;
  fraction: number;
  start: number;
  outer: OuterSegment[];
}

export function donutSegments(rows: DonutRow[]): {
  segments: DonutSegment[];
  hasNegativeChildren: boolean;
} {
  const positive = rows.map((r) => Math.max(0, Number(r.amount)));
  const sum = positive.reduce((a, b) => a + b, 0);
  const percents = donutPercents(rows);
  const twoRing = rows.some((r) =>
    (r.children ?? []).some((c) => Number(c.amount) > 0),
  );
  const hasNegativeChildren = rows.some((r) =>
    (r.children ?? []).some((c) => Number(c.amount) < 0),
  );
  let offset = 0;
  const segments = rows.map((row, i) => {
    const fraction = sum > 0 ? positive[i] / sum : 0;
    const segment: DonutSegment = {
      row,
      percent: percents[i],
      fraction,
      start: offset,
      outer: [],
    };
    if (twoRing && fraction > 0) {
      const parent = Number(row.amount);
      const subs = (row.children ?? []).filter((c) => Number(c.amount) > 0);
      if (subs.length === 0) {
        segment.outer = [
          { label: row.label, amount: parent, fraction, start: offset, shade: null, kind: "leaf" },
        ];
      } else {
        const subSum = subs.reduce((acc, c) => acc + Number(c.amount), 0);
        const denom = Math.max(parent, subSum);
        let subOffset = offset;
        segment.outer = subs.map((sub, j) => {
          const subFraction = fraction * (Number(sub.amount) / denom);
          const outer: OuterSegment = {
            label: sub.label,
            amount: Number(sub.amount),
            fraction: subFraction,
            start: subOffset,
            shade: j,
            kind: "sub",
          };
          subOffset += subFraction;
          return outer;
        });
        if (denom > subSum) {
          segment.outer.push({
            label: "(direct)",
            amount: parent - subSum,
            fraction: fraction - (subOffset - offset),
            start: subOffset,
            shade: null,
            kind: "direct",
          });
        }
      }
    }
    offset += fraction;
    return segment;
  });
  return { segments, hasNegativeChildren };
}

/** Shade of a chart color for the j-th sub-account segment: alternate
 * lightening and darkening so neighbouring segments differ even when
 * amounts are similar. Uses color-mix so it works with the CSS
 * variable palette of every theme. */
export function shadeColor(base: string, j: number): string {
  if (j % 2 === 0) {
    const lighten = 5 + 22 * (j % 3);
    return `color-mix(in srgb, ${base} ${100 - lighten}%, white)`;
  }
  const darken = 15 + 13 * (j % 3);
  return `color-mix(in srgb, ${base} ${100 - darken}%, black)`;
}
