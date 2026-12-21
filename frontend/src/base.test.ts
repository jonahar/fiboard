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
    expect(normalizeBase("/beanlens")).toBe("/beanlens");
    expect(normalizeBase("beanlens")).toBe("/beanlens");
    expect(normalizeBase("/beanlens/")).toBe("/beanlens");
    expect(normalizeBase("/apps/beanlens")).toBe("/apps/beanlens");
  });

  it("rejects anything that is not a plain path", () => {
    expect(normalizeBase("//beanlens")).toBe("");
    expect(normalizeBase("/a//b")).toBe("");
    expect(normalizeBase("/../etc")).toBe("");
    expect(normalizeBase("/bean lens")).toBe("");
    expect(normalizeBase("/beanlens?x=1")).toBe("");
    expect(normalizeBase("https://example.com/beanlens")).toBe("");
  });
});

describe("withBase", () => {
  it("prefixes absolute app paths", () => {
    expect(withBase("/api/v1/status", "/beanlens")).toBe("/beanlens/api/v1/status");
    expect(withBase("/api/v1/status", "")).toBe("/api/v1/status");
  });
});
