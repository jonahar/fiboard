import { describe, expect, it } from "vitest";
import {
  currencyBlurCommit,
  currencyEnterCommit,
  fuzzyBlurCommit,
  fuzzyEnterCommit,
} from "./combobox";

describe("fuzzyEnterCommit", () => {
  it("clears on empty text instead of selecting the first suggestion", () => {
    expect(fuzzyEnterCommit("", "Assets:Cash")).toEqual({ action: "clear" });
    expect(fuzzyEnterCommit("  ", "Assets:Cash")).toEqual({ action: "clear" });
    expect(fuzzyEnterCommit("#", "groceries")).toEqual({ action: "clear" });
  });

  it("selects the highlighted suggestion", () => {
    expect(fuzzyEnterCommit("cash", "Assets:Cash")).toEqual({
      action: "select",
      value: "Assets:Cash",
    });
  });

  it("applies raw text when nothing is highlighted", () => {
    expect(fuzzyEnterCommit("Assets:Bank", undefined)).toEqual({
      action: "select",
      value: "Assets:Bank",
    });
    expect(fuzzyEnterCommit("#groceries", undefined)).toEqual({
      action: "select",
      value: "groceries",
    });
  });
});

describe("fuzzyBlurCommit", () => {
  const items = ["Assets:Cash", "Assets:Bank:Checking", "groceries"];

  it("applies an exact match on blur", () => {
    expect(fuzzyBlurCommit("Assets:Cash", "", items)).toEqual({
      action: "select",
      value: "Assets:Cash",
    });
    expect(fuzzyBlurCommit("#groceries", "", items)).toEqual({
      action: "select",
      value: "groceries",
    });
  });

  it("clears when the field was emptied", () => {
    expect(fuzzyBlurCommit("", "Assets:Cash", items)).toEqual({
      action: "clear",
    });
    expect(fuzzyBlurCommit("", "", items)).toEqual({ action: "revert" });
  });

  it("reverts partial or unknown text", () => {
    expect(fuzzyBlurCommit("cash", "", items)).toEqual({ action: "revert" });
    expect(fuzzyBlurCommit("Assets:Nope", "Assets:Cash", items)).toEqual({
      action: "revert",
    });
  });

  it("reverts when unchanged", () => {
    expect(fuzzyBlurCommit("Assets:Cash", "Assets:Cash", items)).toEqual({
      action: "revert",
    });
  });
});

describe("currencyEnterCommit", () => {
  it("reverts on empty text instead of selecting the first currency", () => {
    expect(currencyEnterCommit("", "USD")).toEqual({ action: "revert" });
    expect(currencyEnterCommit(" ", "USD")).toEqual({ action: "revert" });
  });

  it("selects the highlighted currency", () => {
    expect(currencyEnterCommit("eu", "EUR")).toEqual({
      action: "select",
      value: "EUR",
    });
    expect(currencyEnterCommit("zz", undefined)).toEqual({ action: "revert" });
  });
});

describe("currencyBlurCommit", () => {
  const currencies = ["USD", "EUR", "ILS"];

  it("applies an exact code on blur, case-insensitively", () => {
    expect(currencyBlurCommit("EUR", "USD", currencies)).toEqual({
      action: "select",
      value: "EUR",
    });
    expect(currencyBlurCommit("eur", "USD", currencies)).toEqual({
      action: "select",
      value: "EUR",
    });
  });

  it("reverts empty, partial, unknown, or unchanged text", () => {
    expect(currencyBlurCommit("", "USD", currencies)).toEqual({
      action: "revert",
    });
    expect(currencyBlurCommit("EU", "USD", currencies)).toEqual({
      action: "revert",
    });
    expect(currencyBlurCommit("ZZZ", "USD", currencies)).toEqual({
      action: "revert",
    });
    expect(currencyBlurCommit("USD", "USD", currencies)).toEqual({
      action: "revert",
    });
  });
});
