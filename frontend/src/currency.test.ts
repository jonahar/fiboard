import { describe, expect, it } from "vitest";
import { filterCurrencies } from "./currency";

const ALL = ["AAPL", "EUR", "ILS", "MSFT", "USD", "USDC", "VTI"];

describe("filterCurrencies", () => {
  it("pins operating currencies first on empty query", () => {
    expect(filterCurrencies(ALL, "", ["ILS", "USD"])).toEqual([
      "ILS",
      "USD",
      "AAPL",
      "EUR",
      "MSFT",
      "USDC",
      "VTI",
    ]);
  });

  it("matches case-insensitively, prefix before substring", () => {
    expect(filterCurrencies(ALL, "us")).toEqual(["USD", "USDC"]);
    expect(filterCurrencies(ALL, "MS")).toEqual(["MSFT"]);
    // "t": prefix none... MSFT/VTI contain it; alphabetical within group.
    expect(filterCurrencies(ALL, "t")).toEqual(["MSFT", "VTI"]);
  });

  it("ranks exact match first and pinned before unpinned in a group", () => {
    expect(filterCurrencies(ALL, "usd")).toEqual(["USD", "USDC"]);
    expect(filterCurrencies(["XUSD", "USDX"], "usd", ["XUSD"])).toEqual(["USDX", "XUSD"]);
    // Same group (both prefix): pinned wins even if alphabetically later.
    expect(filterCurrencies(["USDA", "USDZ"], "usd", ["USDZ"])).toEqual(["USDZ", "USDA"]);
  });

  it("returns empty for no matches and dedupes", () => {
    expect(filterCurrencies(ALL, "zzz")).toEqual([]);
    expect(filterCurrencies(["USD", "USD"], "")).toEqual(["USD"]);
  });
});
