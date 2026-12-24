import { describe, expect, it } from "vitest";
import { donutSegments, shadeColor } from "./donut-segments";

const row = (
  label: string,
  amount: string,
  children?: { label: string; amount: string }[],
) => ({ label, amount, percent: null, children });

describe("donutSegments", () => {
  it("has no outer ring when no row has children", () => {
    const { segments } = donutSegments([row("A", "75"), row("B", "25")]);
    expect(segments.map((s) => s.outer)).toEqual([[], []]);
    expect(segments.map((s) => s.fraction)).toEqual([0.75, 0.25]);
  });

  it("gives leaf rows a solid outer segment beside subdivided rows", () => {
    const { segments } = donutSegments([
      row("Rent", "60"),
      row("Car", "40", [
        { label: "Lease", amount: "30" },
        { label: "Fuel", amount: "10" },
      ]),
    ]);
    expect(segments[0].outer).toEqual([
      { label: "Rent", amount: 60, fraction: 0.6, start: 0, shade: null, kind: "leaf" },
    ]);
    expect(
      segments[1].outer.map((o) => [
        o.label,
        Number(o.fraction.toFixed(6)),
        Number(o.start.toFixed(6)),
      ]),
    ).toEqual([
      ["Lease", 0.3, 0.6],
      ["Fuel", 0.1, 0.9],
    ]);
  });

  it("adds a (direct) remainder when children sum below the parent", () => {
    const { segments } = donutSegments([
      row("Car", "100", [{ label: "Lease", amount: "70" }]),
    ]);
    expect(segments[0].outer.map((o) => [o.label, o.amount])).toEqual([
      ["Lease", 70],
      ["(direct)", 30],
    ]);
    const outerSum = segments[0].outer.reduce((acc, o) => acc + o.fraction, 0);
    expect(outerSum).toBeCloseTo(segments[0].fraction);
  });

  it("scales children down when they exceed the parent", () => {
    // A negative child offsets the parent: positive children sum to
    // more than the parent total, so they share the parent sweep
    // proportionally instead of overflowing into the next row.
    const { segments, hasNegativeChildren } = donutSegments([
      row("Car", "80", [
        { label: "Lease", amount: "90" },
        { label: "Fuel", amount: "30" },
        { label: "Refund", amount: "-40" },
      ]),
      row("Rent", "20"),
    ]);
    expect(hasNegativeChildren).toBe(true);
    expect(segments[0].outer.map((o) => o.label)).toEqual(["Lease", "Fuel"]);
    expect(segments[0].outer[0].fraction).toBeCloseTo(0.8 * (90 / 120));
    expect(segments[0].outer[1].fraction).toBeCloseTo(0.8 * (30 / 120));
  });
});

describe("shadeColor", () => {
  it("alternates lightening and darkening via color-mix", () => {
    expect(shadeColor("var(--chart-1)", 0)).toContain("white");
    expect(shadeColor("var(--chart-1)", 1)).toContain("black");
    expect(shadeColor("var(--chart-1)", 2)).not.toBe(shadeColor("var(--chart-1)", 0));
  });
});
