import { describe, expect, it } from "vitest";
import {
  validateCommoditiesSearch,
  validateDashboardSearch,
  validateHoldingsSearch,
  validateIncomeSearch,
  validateJournalSearch,
  validateReportSearch,
} from "./search-params";

describe("search param validation", () => {
  it("coerces JSON-parsed scalars back to strings instead of crashing", () => {
    // The router parses ?q=123 as a number, ?q=true as a boolean.
    expect(validateCommoditiesSearch({ q: 123 })).toEqual({ q: "123" });
    expect(validateCommoditiesSearch({ q: true })).toEqual({ q: "true" });
    expect(validateJournalSearch({ account: 123, tag: 2024 })).toEqual({
      account: "123",
      tag: "2024",
      from: undefined,
      to: undefined,
      q: undefined,
    });
  });

  it("drops objects, arrays, and empty strings", () => {
    expect(validateCommoditiesSearch({ q: { a: 1 } })).toEqual({
      q: undefined,
    });
    expect(validateCommoditiesSearch({ q: ["x"] })).toEqual({ q: undefined });
    expect(validateCommoditiesSearch({ q: "" })).toEqual({ q: undefined });
    expect(validateJournalSearch({ account: "", q: null })).toEqual({
      account: undefined,
      tag: undefined,
      from: undefined,
      to: undefined,
      q: undefined,
    });
  });

  it("allowlists enums and drops invalid values to defaults", () => {
    expect(validateReportSearch({ conversion: "bogus" }).conversion).toBeUndefined();
    expect(validateReportSearch({ conversion: "cost" }).conversion).toBe("cost");
    expect(validateReportSearch({ conversion: 123 }).conversion).toBeUndefined();
    expect(validateDashboardSearch({ nw_period: "bogus" }).nw_period).toBeUndefined();
    expect(validateDashboardSearch({ nw_period: "12m" }).nw_period).toBe("12m");
    expect(
      validateDashboardSearch({ ie_granularity: "weekly" }).ie_granularity,
    ).toBeUndefined();
    expect(
      validateDashboardSearch({ ie_granularity: "yearly" }).ie_granularity,
    ).toBe("yearly");
    expect(validateIncomeSearch({ preset: "whole-month" }).preset).toBeUndefined();
    expect(validateIncomeSearch({ preset: "all" }).preset).toBe("all");
    expect(validateReportSearch({ sort: "amount-desc" }).sort).toBe("amount-desc");
    expect(validateReportSearch({ sort: "gain" }).sort).toBeUndefined();
    expect(validateHoldingsSearch({ sort: "gain" }).sort).toBe("gain");
    expect(validateHoldingsSearch({ sort: "amount-desc" }).sort).toBeUndefined();
    expect(validateHoldingsSearch({ dir: "sideways" }).dir).toBeUndefined();
    expect(validateHoldingsSearch({ dir: "asc" }).dir).toBe("asc");
  });

  it("keeps real dates and drops malformed or impossible ones", () => {
    expect(validateReportSearch({ as_of: "2024-02-29" }).as_of).toBe("2024-02-29");
    expect(validateReportSearch({ as_of: "2023-02-29" }).as_of).toBeUndefined();
    expect(validateReportSearch({ as_of: "2024-02-30" }).as_of).toBeUndefined();
    expect(validateReportSearch({ as_of: "2024-13-01" }).as_of).toBeUndefined();
    expect(validateReportSearch({ as_of: "31-12-2024" }).as_of).toBeUndefined();
    expect(validateReportSearch({ as_of: 20241231 }).as_of).toBeUndefined();
    expect(validateReportSearch({ as_of: "" }).as_of).toBeUndefined();
    expect(validateJournalSearch({ from: "2024-01-01", to: "bogus" })).toEqual({
      account: undefined,
      tag: undefined,
      from: "2024-01-01",
      to: undefined,
      q: undefined,
    });
  });

  it("keeps uppercase currencies and drops the rest", () => {
    expect(validateReportSearch({ currency: "USD" }).currency).toBe("USD");
    expect(validateReportSearch({ currency: "BRK.B" }).currency).toBe("BRK.B");
    expect(validateReportSearch({ currency: "usd" }).currency).toBeUndefined();
    expect(validateReportSearch({ currency: "" }).currency).toBeUndefined();
    expect(validateReportSearch({ currency: 123 }).currency).toBeUndefined();
  });

  it("drops unknown params", () => {
    expect(validateCommoditiesSearch({ q: "acme", bogus: "x" })).toEqual({
      q: "acme",
    });
    expect(validateDashboardSearch({ conversion: "cost" })).toEqual({
      nw_period: undefined,
      nw_granularity: undefined,
      ie_period: undefined,
      ie_granularity: undefined,
      currency: undefined,
      as_of: undefined,
    });
  });
});
