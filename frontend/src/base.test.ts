import { describe, expect, it } from "vitest";
import { normalizeBase, withBase } from "./base";

describe("normalizeBase", () => {
  it("treats missing/empty/root as no base", () => {
    expect(normalizeBase(undefined)).toBe("");
    expect(normalizeBase(null)).toBe("");
    expect(normalizeBase("")).toBe("");
    expect(normalizeBase("/")).toBe("");
    expect(normalizeBase(42)).toBe("");
  });

  it("normalizes leading and trailing slashes", () => {
    expect(normalizeBase("/fiboard")).toBe("/fiboard");
    expect(normalizeBase("fiboard")).toBe("/fiboard");
    expect(normalizeBase("/fiboard/")).toBe("/fiboard");
    expect(normalizeBase("/apps/fiboard")).toBe("/apps/fiboard");
  });

  it("rejects anything that is not a plain path", () => {
    expect(normalizeBase("//fiboard")).toBe("");
    expect(normalizeBase("/a//b")).toBe("");
    expect(normalizeBase("/../etc")).toBe("");
    expect(normalizeBase("/bean lens")).toBe("");
    expect(normalizeBase("/fiboard?x=1")).toBe("");
    expect(normalizeBase("https://example.com/fiboard")).toBe("");
  });
});

describe("withBase", () => {
  it("prefixes absolute app paths", () => {
    expect(withBase("/api/v1/status", "/fiboard")).toBe("/fiboard/api/v1/status");
    expect(withBase("/api/v1/status", "")).toBe("/api/v1/status");
  });
});
