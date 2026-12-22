import { describe, expect, it } from "vitest";
import { donutPercents } from "./donut-percent";

describe("donutPercents", () => {
  it("uses backend percents when all rows are positive", () => {
    expect(
      donutPercents([
        { amount: "75", percent: "75" },
        { amount: "25", percent: "25" },
      ]),
    ).toEqual([75, 25]);
  });

  it("renormalizes over positives when a row is negative", () => {
    // Backend percents are of the signed total (50): 200 / -100, but
    // the +100 slice is drawn as the full circle. Displayed percents
    // must match the drawing: 100 / -50 (share of positives).
    expect(
      donutPercents([
        { amount: "100", percent: "200" },
        { amount: "-50", percent: "-100" },
      ]),
    ).toEqual([100, -50]);
  });

  it("keeps null backend percents null in the all-positive case", () => {
    expect(donutPercents([{ amount: "0", percent: null }])).toEqual([null]);
  });
});
