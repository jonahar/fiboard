import { describe, expect, it } from "vitest";
import { presetRange } from "./presets";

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

  it("last 12 months trails to today", () => {
    expect(presetRange("last-12-months", new Date(2026, 11, 26))).toEqual({
      from: "2025-12-27",
      to: "2026-12-26",
    });
  });
});
