import { describe, expect, it } from "vitest";
import {
  currentMonthValue,
  monthLabel,
  presetRange,
  previousMonthValue,
  wholeMonthRange,
  wholeMonthValue,
} from "./presets";

describe("presetRange", () => {
  it("defaults to year to date", () => {
    expect(presetRange(undefined, new Date(2026, 11, 26))).toEqual({
      from: "2026-01-01",
      to: "2026-12-26",
    });
    expect(presetRange("ytd", new Date(2026, 11, 26))).toEqual({
      from: "2026-01-01",
      to: "2026-12-26",
    });
  });

  it("this month runs from the 1st to today", () => {
    expect(presetRange("month", new Date(2026, 11, 26))).toEqual({
      from: "2026-12-01",
      to: "2026-12-26",
    });
  });

  it("last month is the whole previous calendar month", () => {
    expect(presetRange("last-month", new Date(2026, 11, 26))).toEqual({
      from: "2026-11-01",
      to: "2026-11-30",
    });
  });

  it("last month crosses the year boundary in January", () => {
    expect(presetRange("last-month", new Date(2027, 0, 15))).toEqual({
      from: "2026-12-01",
      to: "2026-12-31",
    });
  });

  it("last month ends on Feb 29 in a leap year, Feb 28 otherwise", () => {
    expect(presetRange("last-month", new Date(2024, 2, 10))).toEqual({
      from: "2024-02-01",
      to: "2024-02-29",
    });
    expect(presetRange("last-month", new Date(2026, 2, 10))).toEqual({
      from: "2026-02-01",
      to: "2026-02-28",
    });
  });

  it("whole month covers the selected calendar month", () => {
    expect(presetRange("whole-month", new Date(2026, 11, 26), "2026-03")).toEqual({
      from: "2026-03-01",
      to: "2026-03-31",
    });
    expect(presetRange("whole-month", new Date(2026, 11, 26), "2024-02")).toEqual({
      from: "2024-02-01",
      to: "2024-02-29",
    });
  });

  it("whole month defaults to the previous month", () => {
    expect(presetRange("whole-month", new Date(2026, 11, 26))).toEqual({
      from: "2026-11-01",
      to: "2026-11-30",
    });
    expect(presetRange("whole-month", new Date(2027, 0, 15))).toEqual({
      from: "2026-12-01",
      to: "2026-12-31",
    });
  });

  it("whole month falls back on a malformed month value", () => {
    const now = new Date(2026, 11, 26);
    for (const bad of ["", "2026-13", "2026-00", "Nov 2026", "2026-1"]) {
      expect(wholeMonthRange(bad, now)).toEqual({
        from: "2026-11-01",
        to: "2026-11-30",
      });
    }
  });

  it("month values cross year boundaries", () => {
    expect(previousMonthValue(new Date(2027, 0, 15))).toBe("2026-12");
    expect(currentMonthValue(new Date(2026, 11, 26))).toBe("2026-12");
  });

  it("recognizes a range that is exactly one whole month", () => {
    expect(wholeMonthValue({ from: "2026-11-01", to: "2026-11-30" })).toBe("2026-11");
    expect(wholeMonthValue({ from: "2024-02-01", to: "2024-02-29" })).toBe("2024-02");
    expect(wholeMonthValue({ from: "2026-11-01", to: "2026-11-29" })).toBeUndefined();
    expect(wholeMonthValue({ from: "2026-11-02", to: "2026-11-30" })).toBeUndefined();
    expect(wholeMonthValue({ from: "2026-01-01", to: "2026-12-26" })).toBeUndefined();
    expect(wholeMonthValue({})).toBeUndefined();
  });

  it("labels a month value", () => {
    expect(monthLabel("2026-11")).toBe("Nov 2026");
    expect(monthLabel("2027-01")).toBe("Jan 2027");
  });

  it("last 12 months trails to today", () => {
    expect(presetRange("last-12-months", new Date(2026, 11, 26))).toEqual({
      from: "2025-12-27",
      to: "2026-12-26",
    });
  });
});
