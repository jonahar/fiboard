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

  it("collapses the tail into Other beyond ten categories", () => {
    const children = Array.from({ length: 12 }, (_, i) =>
      child(`Cat${i}`, String(120 - i * 10)),
    );
    const { rows, total } = categoryBreakdown(children);
    expect(rows).toHaveLength(10);
    expect(rows[9].label).toBe("Other");
    // Cat9 (30) + Cat10 (20) + Cat11 (10)
    expect(rows[9].amount).toBe("60");
    expect(total).toBe("780");
    const percentSum = rows.reduce((sum, row) => sum + Number(row.percent), 0);
    expect(percentSum).toBeCloseTo(100);
  });

  it("shows all ten categories without an Other row", () => {
    const children = Array.from({ length: 10 }, (_, i) => child(`Cat${i}`, "10"));
    const { rows } = categoryBreakdown(children);
    expect(rows).toHaveLength(10);
    expect(rows.some((row) => row.label === "Other")).toBe(false);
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

  it("carries level-3 sub-accounts on kept rows, sorted, none on Other", () => {
    const children = [
      {
        name: "Car",
        total: "100",
        children: [child("Fuel", "30"), child("Lease", "70"), child("Empty", "0")],
      },
      ...Array.from({ length: 11 }, (_, i) => ({
        name: `Cat${i}`,
        total: String(50 - i),
        children: [child("Sub", "1")],
      })),
    ];
    const { rows } = categoryBreakdown(children);
    expect(rows[0].label).toBe("Car");
    expect(rows[0].children).toEqual([
      { label: "Lease", amount: "70" },
      { label: "Fuel", amount: "30" },
    ]);
    const other = rows[rows.length - 1];
    expect(other.label).toBe("Other");
    expect(other.children).toBeUndefined();
  });

  it("returns no rows and a zero total for an empty section", () => {
    expect(categoryBreakdown([])).toEqual({ rows: [], total: "0" });
  });
});
