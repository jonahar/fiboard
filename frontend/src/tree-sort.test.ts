import { describe, expect, it } from "vitest";
import type { TreeNode } from "./api";
import { parseTreeSort, sortSections, sortTreeNodes } from "./tree-sort";

function node(
  account: string,
  total: string | null,
  children: TreeNode[] = [],
): TreeNode {
  return {
    account,
    name: account.split(":").at(-1) ?? account,
    total,
    currency: total === null ? null : "USD",
    units: [],
    residuals: [],
    incomplete: false,
    children,
  };
}

const tree = [
  node("Assets:Bank", "300", [
    node("Assets:Bank:Checking", "100"),
    node("Assets:Bank:Savings", "200"),
  ]),
  node("Assets:Broker", "900", [
    node("Assets:Broker:Stocks", "700"),
    node("Assets:Broker:Bonds", "200"),
  ]),
  node("Assets:Cash", "50"),
];

describe("sortTreeNodes", () => {
  it("name keeps the backend order untouched", () => {
    expect(sortTreeNodes(tree, "name")).toBe(tree);
  });

  it("amount-desc sorts siblings at every level, structure preserved", () => {
    const sorted = sortTreeNodes(tree, "amount-desc");
    expect(sorted.map((n) => n.name)).toEqual(["Broker", "Bank", "Cash"]);
    expect(sorted[0].children.map((n) => n.name)).toEqual(["Stocks", "Bonds"]);
    expect(sorted[1].children.map((n) => n.name)).toEqual(["Savings", "Checking"]);
    // Input not mutated.
    expect(tree.map((n) => n.name)).toEqual(["Bank", "Broker", "Cash"]);
    expect(tree[0].children.map((n) => n.name)).toEqual(["Checking", "Savings"]);
  });

  it("amount-asc puts smallest first, contra (negative) before positive", () => {
    const nodes = [node("Expenses:Food", "100"), node("Expenses:Refunds", "-5000")];
    expect(sortTreeNodes(nodes, "amount-asc").map((n) => n.name)).toEqual([
      "Refunds",
      "Food",
    ]);
    expect(sortTreeNodes(nodes, "amount-desc").map((n) => n.name)).toEqual([
      "Food",
      "Refunds",
    ]);
  });

  it("ties break by account name", () => {
    const nodes = [node("Assets:Zeta", "100"), node("Assets:Alpha", "100")];
    expect(sortTreeNodes(nodes, "amount-desc").map((n) => n.name)).toEqual([
      "Alpha",
      "Zeta",
    ]);
  });

  it("nodes without an amount (units mode) sink in name order", () => {
    const nodes = [
      node("Assets:Zeta", null),
      node("Assets:Bank", "10"),
      node("Assets:Alpha", null),
    ];
    for (const sort of ["amount-desc", "amount-asc"] as const) {
      expect(sortTreeNodes(nodes, sort).map((n) => n.name)).toEqual([
        "Bank",
        "Alpha",
        "Zeta",
      ]);
    }
  });
});

describe("sortSections", () => {
  it("section order is fixed; only within-section siblings sort", () => {
    const sections = [
      node("Liabilities", "10", [node("Liabilities:Card", "10")]),
      node("Assets", "9999", [
        node("Assets:Cash", "1"),
        node("Assets:Bank", "9998"),
      ]),
    ];
    const sorted = sortSections(sections, "amount-desc");
    expect(sorted.map((n) => n.name)).toEqual(["Liabilities", "Assets"]);
    expect(sorted[1].children.map((n) => n.name)).toEqual(["Bank", "Cash"]);
  });
});

describe("parseTreeSort", () => {
  it("accepts amount sorts, everything else is name", () => {
    expect(parseTreeSort("amount-desc")).toBe("amount-desc");
    expect(parseTreeSort("amount-asc")).toBe("amount-asc");
    expect(parseTreeSort(undefined)).toBe("name");
    expect(parseTreeSort("bogus")).toBe("name");
  });
});
