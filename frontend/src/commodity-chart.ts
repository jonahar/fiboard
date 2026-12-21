/** Align per-quote-currency price histories onto one shared date axis
 * for the line chart. Each series carries its last known price forward
 * (a price holds until superseded — the same as-of semantics conversion
 * uses) and is null before its first price. */

import type { ChartSeries } from "./charts";

export interface PriceHistorySeries {
  currency: string;
  points: { date: string; amount: string }[];
}

export function priceChartSeries(history: PriceHistorySeries[]): ChartSeries[] {
  const dates = [
    ...new Set(history.flatMap((series) => series.points.map((p) => p.date))),
  ].sort();
  return history.map((series) => {
    const byDate = new Map(series.points.map((p) => [p.date, Number(p.amount)]));
    let last: number | null = null;
    return {
      label: series.currency,
      currency: series.currency,
      points: dates.map((date) => {
        const value = byDate.get(date);
        if (value !== undefined) last = value;
        return { label: date, value: last };
      }),
    };
  });
}
