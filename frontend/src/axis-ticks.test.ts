import { describe, expect, it } from "vitest";
import { axisTickIndexes } from "./axis-ticks";

// Chart geometry from charts.tsx: W=720, PAD left=64, right=16.
const INNER_W = 720 - 64 - 16;
const lineX = (n: number) => (i: number) => 64 + (i / (n - 1)) * INNER_W;
const barX = (n: number) => (i: number) => 64 + (INNER_W / n) * i + INNER_W / n / 2;
const months = (n: number) =>
  Array.from({ length: n }, (_, i) => `Mmm ${2020 + Math.floor(i / 12)}`);

describe("axisTickIndexes", () => {
  it("spaces 60 monthly points evenly, last label included", () => {
    const indexes = axisTickIndexes(months(60), lineX(60));
    expect(indexes).toEqual([0, 8, 17, 25, 34, 42, 51, 59]);
  });

  it("does not crowd the last label on a 12-month bar chart", () => {
    const indexes = axisTickIndexes(months(12), barX(12));
    expect(indexes).toEqual([0, 2, 4, 7, 9, 11]);
  });

  it("labels every point when they all fit", () => {
    expect(axisTickIndexes(months(6), barX(6))).toEqual([0, 1, 2, 3, 4, 5]);
    expect(axisTickIndexes(["2022", "2023", "2024", "2025", "2026"], lineX(5))).toEqual([
      0, 1, 2, 3, 4,
    ]);
  });

  it("handles empty, single and two labels", () => {
    expect(axisTickIndexes([], lineX(1))).toEqual([]);
    expect(axisTickIndexes(["Jan 2026"], lineX(1))).toEqual([0]);
    expect(axisTickIndexes(months(2), lineX(2))).toEqual([0, 1]);
  });

  it("keeps a minimum pixel gap between neighbouring labels", () => {
    for (const n of [9, 12, 13, 24, 36, 60, 120]) {
      for (const xFor of [lineX(n), barX(n)]) {
        const indexes = axisTickIndexes(months(n), xFor);
        expect(indexes[0]).toBe(0);
        expect(indexes[indexes.length - 1]).toBe(n - 1);
        for (let i = 1; i < indexes.length; i++) {
          expect(xFor(indexes[i]) - xFor(indexes[i - 1])).toBeGreaterThan(64);
        }
      }
    }
  });
});
