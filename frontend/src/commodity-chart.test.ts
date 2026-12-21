import { describe, expect, it } from "vitest";
import { priceChartSeries } from "./commodity-chart";

describe("priceChartSeries", () => {
  it("aligns series on the union of dates, carrying prices forward", () => {
    const series = priceChartSeries([
      {
        currency: "USD",
        points: [
          { date: "2024-01-31", amount: "110" },
          { date: "2024-03-31", amount: "130" },
        ],
      },
      {
        currency: "EUR",
        points: [{ date: "2024-02-29", amount: "111" }],
      },
    ]);
    expect(series).toHaveLength(2);
    expect(series[0].label).toBe("USD");
    expect(series[0].currency).toBe("USD");
    expect(series[0].points.map((p) => p.label)).toEqual([
      "2024-01-31",
      "2024-02-29",
      "2024-03-31",
    ]);
    // February carries January's USD price forward.
    expect(series[0].points.map((p) => p.value)).toEqual([110, 110, 130]);
    // EUR has no price before its first directive.
    expect(series[1].points.map((p) => p.value)).toEqual([null, 111, 111]);
  });

  it("handles empty history", () => {
    expect(priceChartSeries([])).toEqual([]);
  });
});
