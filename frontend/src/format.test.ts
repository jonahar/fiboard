import { describe, expect, it } from "vitest";
import { formatCompactMoney, formatMoney, formatPercent, formatUnits, localIsoDate } from "./format";

describe("formatMoney", () => {
  it("formats decimal strings with currency", () => {
    expect(formatMoney("1234.5", "USD")).toContain("1,234.5");
  });
  it("renders null as a dash", () => {
    expect(formatMoney(null, "USD")).toBe("—");
  });
});

describe("formatPercent", () => {
  it("signs gains, keeps losses, dashes null", () => {
    expect(formatPercent("32.92")).toBe("+32.9%");
    expect(formatPercent("-5")).toBe("-5.0%");
    expect(formatPercent(null)).toBe("—");
  });
});

describe("formatCompactMoney", () => {
  it("compacts large axis values", () => {
    expect(formatCompactMoney(1_200_000, "USD")).toContain("1.2M");
    expect(formatCompactMoney(340_000, "USD")).toContain("340K");
  });
});

describe("formatUnits", () => {
  it("keeps commodity units readable", () => {
    expect(formatUnits("11", "ACME")).toBe("11 ACME");
  });
});

describe("localIsoDate", () => {
  it("uses local calendar fields, not UTC", () => {
    // Local midnight: toISOString() would shift this to the previous
    // day in UTC+ timezones.
    expect(localIsoDate(new Date(2026, 0, 1))).toBe("2026-01-01");
    expect(localIsoDate(new Date(2026, 11, 31, 23, 59))).toBe("2026-12-31");
    expect(localIsoDate(new Date(2026, 5, 5))).toBe("2026-06-05");
  });
});
