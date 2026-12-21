import { describe, expect, it } from "vitest";

import { searchAccounts } from "./account-search";

const ACCOUNTS = [
  "Assets:Bank:Checking",
  "Assets:Bank:Savings",
  "Assets:Investments:Brokerage",
  "Expenses:Food:Groceries",
  "Expenses:Food:Restaurants",
  "Expenses:Housing:Rent",
  "Income:Salary",
];

describe("searchAccounts", () => {
  it("matches multiple tokens in different components, any order", () => {
    expect(searchAccounts(ACCOUNTS, "bank check").map((m) => m.account)).toEqual([
      "Assets:Bank:Checking",
    ]);
    expect(searchAccounts(ACCOUNTS, "check bank").map((m) => m.account)).toEqual([
      "Assets:Bank:Checking",
    ]);
    expect(searchAccounts(ACCOUNTS, "exp food").map((m) => m.account)).toEqual([
      "Expenses:Food:Groceries",
      "Expenses:Food:Restaurants",
    ]);
  });

  it("matches subsequences, not only substrings", () => {
    expect(searchAccounts(ACCOUNTS, "astinvbrk").map((m) => m.account)).toEqual([
      "Assets:Investments:Brokerage",
    ]);
  });

  it("is case-insensitive and treats colons as separators", () => {
    expect(searchAccounts(ACCOUNTS, "ASSETS:BANK").map((m) => m.account)).toEqual([
      "Assets:Bank:Checking",
      "Assets:Bank:Savings",
    ]);
  });

  it("ranks exact components above scattered matches", () => {
    const results = searchAccounts(
      ["Expenses:Rentals", "Expenses:Housing:Rent"],
      "rent",
    );
    expect(results[0].account).toBe("Expenses:Housing:Rent");
  });

  it("returns highlight positions and respects the limit", () => {
    const [match] = searchAccounts(ACCOUNTS, "salary");
    expect(match.account).toBe("Income:Salary");
    expect(match.positions.length).toBe(6);
    expect(searchAccounts(ACCOUNTS, "", 3)).toHaveLength(3);
    expect(searchAccounts(ACCOUNTS, "zzz")).toEqual([]);
  });
});
