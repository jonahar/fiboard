import { describe, expect, it } from "vitest";
import { categoryBreakdown } from "./breakdown";

const child = (name: string, total: string | null) => ({ name, total });

describe("categoryBreakdown", () => {
  it("sorts largest first with percents of the total", () => {
    const { rows, total } = categoryBreakdown([
      child("Groceries", "25"),
      child("Rent", "75"),
    ]);
    expect(total).toBe("100");
    expect(rows).toEqual([
      { label: "Rent", amount: "75", percent: "75" },
      { label: "Groceries", amount: "25", percent: "25" },
    ]);
  });

  it("folds categories below 1.5% into Other, however many pass", () => {
    // 20 categories at 4.9% each pass; two at 1% fold.
    const children = [
      ...Array.from({ length: 20 }, (_, i) => child(`Cat${i}`, "49")),
      child("TinyA", "10"),
      child("TinyB", "10"),
    ];
    const { rows, total } = categoryBreakdown(children);
    expect(total).toBe("1000");
    expect(rows).toHaveLength(21);
    expect(rows[20]).toEqual({
      label: "Other",
      amount: "20",
      percent: "2",
      other: true,
    });
    const percentSum = rows.reduce((sum, row) => sum + Number(row.percent), 0);
    expect(percentSum).toBeCloseTo(100);
  });

  it("includes a category at exactly 1.5%", () => {
    const { rows } = categoryBreakdown([
      child("Rent", "985"),
      child("Boundary", "15"),
    ]);
    expect(rows.map((row) => row.label)).toEqual(["Rent", "Boundary"]);
    expect(rows.some((row) => row.other)).toBe(false);
  });

  it("omits Other when every category passes", () => {
    const children = Array.from({ length: 12 }, (_, i) =>
      child(`Cat${i}`, String(120 - i * 10)),
    );
    const { rows } = categoryBreakdown(children);
    // Smallest is 10/780 = 1.28% — folds; use equal shares instead.
    expect(rows[rows.length - 1].label).toBe("Other");
    const equal = categoryBreakdown(
      Array.from({ length: 12 }, (_, i) => child(`Cat${i}`, "10")),
    );
    expect(equal.rows).toHaveLength(12);
    expect(equal.rows.some((row) => row.other)).toBe(false);
  });

  it("falls back to the largest nine when none reaches 1.5%", () => {
    // 100 categories at 1% each: threshold alone would leave only
    // "Other", so the largest nine show instead.
    const children = Array.from({ length: 100 }, (_, i) =>
      child(`Cat${String(i).padStart(2, "0")}`, "10"),
    );
    const { rows, total } = categoryBreakdown(children);
    expect(total).toBe("1000");
    expect(rows).toHaveLength(10);
    expect(rows[9].label).toBe("Other");
    expect(rows[9].amount).toBe("910");
    expect(rows[9].other).toBe(true);
  });

  it("drops zero and unpriceable children, keeps negatives last", () => {
    const { rows, total } = categoryBreakdown([
      child("Refund", "-20"),
      child("Empty", "0"),
      child("Unpriced", null),
      child("Rent", "100"),
    ]);
    expect(total).toBe("80");
    expect(rows.map((row) => row.label)).toEqual(["Rent", "Refund"]);
    expect(rows[1].percent).toBe("-25");
  });

  it("never folds negatives into Other; share uses the positive total", () => {
    // Positive total 1000: Small is 1% of it and folds; the -5
    // refund stays its own row after Other.
    const { rows } = categoryBreakdown([
      child("Rent", "990"),
      child("Small", "10"),
      child("Refund", "-5"),
    ]);
    expect(rows.map((row) => row.label)).toEqual(["Rent", "Other", "Refund"]);
    expect(rows[1].amount).toBe("10");
    expect(rows[2].amount).toBe("-5");
  });

  it("carries level-3 sub-accounts on kept rows, sorted, none on Other", () => {
    const children = [
      {
        name: "Car",
        total: "1000",
        children: [child("Fuel", "300"), child("Lease", "700"), child("Empty", "0")],
      },
      { name: "Tiny", total: "10", children: [child("Sub", "10")] },
    ];
    const { rows } = categoryBreakdown(children);
    expect(rows[0].label).toBe("Car");
    expect(rows[0].children).toEqual([
      { label: "Lease", amount: "700" },
      { label: "Fuel", amount: "300" },
    ]);
    const other = rows[rows.length - 1];
    expect(other.label).toBe("Other");
    expect(other.children).toBeUndefined();
  });

  it("returns no rows and a zero total for an empty section", () => {
    expect(categoryBreakdown([])).toEqual({ rows: [], total: "0" });
  });
});
