import { describe, expect, it } from "vitest";
import type { HoldingRow } from "./api";
import {
  defaultDirection,
  isHoldingsSortKey,
  sortHoldings,
} from "./holdings-sort";

function row(partial: Partial<HoldingRow>): HoldingRow {
  return {
    account: "Assets:Broker",
    commodity: "AAA",
    units: "10",
    cost_currency: "USD",
    average_cost: "5",
    price: "6",
    price_date: "2026-12-15",
    cost_basis: "50",
    market_value: "60",
    gain: "10",
    gain_percent: "20",
    lots: [],
    ...partial,
  };
}

const rows = [
  row({ commodity: "BBB", market_value: "300", gain: "30", gain_percent: "10" }),
  row({ commodity: "AAA", market_value: "100", gain: "50", gain_percent: "100" }),
  row({
    commodity: "CCC",
    market_value: null,
    gain: null,
    gain_percent: null,
    price: null,
  }),
  row({ commodity: "DDD", market_value: "200", gain: "-20", gain_percent: "-5" }),
];

const names = (sorted: HoldingRow[]) => sorted.map((r) => r.commodity);

describe("sortHoldings", () => {
  it("sorts market value descending by default direction", () => {
    expect(names(sortHoldings(rows, "market_value", "desc"))).toEqual([
      "BBB",
      "DDD",
      "AAA",
      "CCC",
    ]);
  });

  it("keeps unvaluable rows last when ascending too", () => {
    expect(names(sortHoldings(rows, "market_value", "asc"))).toEqual([
      "AAA",
      "DDD",
      "BBB",
      "CCC",
    ]);
  });

  it("sorts gain and gain % independently", () => {
    expect(names(sortHoldings(rows, "gain", "desc"))).toEqual([
      "AAA",
      "BBB",
      "DDD",
      "CCC",
    ]);
    expect(names(sortHoldings(rows, "gain_percent", "desc"))).toEqual([
      "AAA",
      "BBB",
      "DDD",
      "CCC",
    ]);
    expect(names(sortHoldings(rows, "gain_percent", "asc"))).toEqual([
      "DDD",
      "BBB",
      "AAA",
      "CCC",
    ]);
  });

  it("sorts holdings alphabetically, reversible", () => {
    expect(names(sortHoldings(rows, "holding", "asc"))).toEqual([
      "AAA",
      "BBB",
      "CCC",
      "DDD",
    ]);
    expect(names(sortHoldings(rows, "holding", "desc"))).toEqual([
      "DDD",
      "CCC",
      "BBB",
      "AAA",
    ]);
  });

  it("does not mutate the input", () => {
    const before = names(rows);
    sortHoldings(rows, "gain", "asc");
    expect(names(rows)).toEqual(before);
  });
});

describe("sort key helpers", () => {
  it("validates URL sort keys", () => {
    expect(isHoldingsSortKey("gain_percent")).toBe(true);
    expect(isHoldingsSortKey("bogus")).toBe(false);
    expect(isHoldingsSortKey(undefined)).toBe(false);
  });

  it("defaults numbers to descending and names to ascending", () => {
    expect(defaultDirection("market_value")).toBe("desc");
    expect(defaultDirection("holding")).toBe("asc");
  });
});
