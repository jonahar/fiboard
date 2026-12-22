import type { TreeNode } from "./api";

/** Client-side sorting for the balance-sheet / income-statement account
 * trees. The whole tree is already in the browser, so sorting needs no
 * API round-trip; the choice lives in the URL (?sort=…) like the other
 * report controls, with the default (name) omitted.
 *
 * Sorting applies at every level: siblings under the same parent are
 * ordered among themselves, recursively, and the tree structure is
 * preserved. Top-level sections (Assets, Liabilities, …) keep their
 * fixed order — only within-section siblings sort.
 *
 * Amount is the node's displayed converted total, signed as shown
 * (income/liabilities already flipped positive), so descending puts
 * the largest displayed number first and contra accounts last — what
 * you see is what you sort by. Ties break by account name. Nodes with
 * no single amount (units mode) sink to the bottom in name order. */

export type TreeSort = "name" | "amount-desc" | "amount-asc";

export function parseTreeSort(value: string | undefined): TreeSort {
  return value === "amount-desc" || value === "amount-asc" ? value : "name";
}

function amount(node: TreeNode): number | null {
  if (node.total === null) return null;
  const value = Number(node.total);
  return Number.isFinite(value) ? value : null;
}

function compare(a: TreeNode, b: TreeNode, sign: 1 | -1): number {
  const av = amount(a);
  const bv = amount(b);
  if (av === null || bv === null) {
    if (av !== bv) return av === null ? 1 : -1; // no amount: sink
  } else if (av !== bv) {
    return sign * (av - bv);
  }
  return a.name.localeCompare(b.name) || a.account.localeCompare(b.account);
}

/** Sort siblings (and, recursively, their children) by amount.
 * "name" returns the nodes untouched: the backend already sends them
 * in account-name order. Input is never mutated. */
export function sortTreeNodes(nodes: TreeNode[], sort: TreeSort): TreeNode[] {
  if (sort === "name") return nodes;
  const sign = sort === "amount-asc" ? 1 : -1;
  return [...nodes]
    .sort((a, b) => compare(a, b, sign))
    .map((node) => ({ ...node, children: sortTreeNodes(node.children, sort) }));
}

/** Sort within each section; the sections themselves stay put. */
export function sortSections(sections: TreeNode[], sort: TreeSort): TreeNode[] {
  if (sort === "name") return sections;
  return sections.map((section) => ({
    ...section,
    children: sortTreeNodes(section.children, sort),
  }));
}
