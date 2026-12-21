/**
 * Filter/rank currencies for the searchable selector.
 *
 * Empty query: pinned currencies (the ledger's operating currencies) first,
 * then the rest in their given order. With a query: case-insensitive match,
 * exact matches first, then prefix matches, then substring matches; pinned
 * currencies win ties within each group, then alphabetical.
 */
export function filterCurrencies(
  currencies: string[],
  query: string,
  pinned: string[] = [],
): string[] {
  const unique = [...new Set(currencies)];
  const pinnedSet = new Set(pinned);
  const q = query.trim().toLowerCase();

  if (!q) {
    const head = pinned.filter((c) => unique.includes(c));
    return [...head, ...unique.filter((c) => !pinnedSet.has(c))];
  }

  const rank = (c: string): number => {
    const lower = c.toLowerCase();
    if (lower === q) return 0;
    if (lower.startsWith(q)) return 1;
    if (lower.includes(q)) return 2;
    return -1;
  };

  return unique
    .map((c) => ({ c, r: rank(c) }))
    .filter(({ r }) => r >= 0)
    .sort(
      (a, b) =>
        a.r - b.r ||
        Number(pinnedSet.has(b.c)) - Number(pinnedSet.has(a.c)) ||
        a.c.localeCompare(b.c),
    )
    .map(({ c }) => c);
}
