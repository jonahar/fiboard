import { describe, expect, it } from "vitest";
import {
  activePreset,
  monthLabel,
  presetRange,
  rangeEditPatch,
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

  it("whole month range covers the calendar month end to end", () => {
    expect(wholeMonthRange("2026-11")).toEqual({
      from: "2026-11-01",
      to: "2026-11-30",
    });
    expect(wholeMonthRange("2026-12")).toEqual({
      from: "2026-12-01",
      to: "2026-12-31",
    });
  });

  it("whole month range ends on Feb 29 in a leap year, Feb 28 otherwise", () => {
    expect(wholeMonthRange("2024-02")).toEqual({
      from: "2024-02-01",
      to: "2024-02-29",
    });
    expect(wholeMonthRange("2026-02")).toEqual({
      from: "2026-02-01",
      to: "2026-02-28",
    });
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

  it("editing one bound keeps the other displayed bound", () => {
    // Year-to-date displayed range; the URL itself has no bounds yet.
    const displayed = { from: "2026-01-01", to: "2026-12-26" };
    expect(rangeEditPatch(displayed, "to", "2026-06-30")).toEqual({
      from: "2026-01-01",
      to: "2026-06-30",
      preset: undefined,
    });
    expect(rangeEditPatch(displayed, "from", "2026-03-01")).toEqual({
      from: "2026-03-01",
      to: "2026-12-26",
      preset: undefined,
    });
  });

  it("clearing one bound unbounds only that side", () => {
    const displayed = { from: "2026-01-01", to: "2026-12-26" };
    expect(rangeEditPatch(displayed, "from", "")).toEqual({
      from: undefined,
      to: "2026-12-26",
      preset: undefined,
    });
    expect(rangeEditPatch(displayed, "to", "")).toEqual({
      from: "2026-01-01",
      to: undefined,
      preset: undefined,
    });
  });

  it("a preset is active only with no explicit bounds", () => {
    expect(activePreset({})).toBe("ytd");
    expect(activePreset({ preset: "all" })).toBe("all");
    expect(activePreset({ preset: "ytd", from: "2026-01-01" })).toBeUndefined();
    expect(activePreset({ preset: "ytd", to: "2026-06-30" })).toBeUndefined();
    expect(activePreset({ from: "2026-01-01", to: "2026-06-30" })).toBeUndefined();
  });

  it("last 12 months trails to today", () => {
    expect(presetRange("last-12-months", new Date(2026, 11, 26))).toEqual({
      from: "2025-12-27",
      to: "2026-12-26",
    });
  });
});
