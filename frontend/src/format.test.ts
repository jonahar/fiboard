import { describe, expect, it } from "vitest";
import { formatMoney, formatUnits } from "./format";

describe("formatMoney", () => {
  it("formats decimal strings with currency", () => {
    expect(formatMoney("1234.5", "USD")).toContain("1,234.5");
  });
  it("renders null as a dash", () => {
    expect(formatMoney(null, "USD")).toBe("—");
  });
});

describe("formatUnits", () => {
  it("keeps commodity units readable", () => {
    expect(formatUnits("11", "ACME")).toBe("11 ACME");
  });
});
