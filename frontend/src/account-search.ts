/**
 * Fuzzy account search for the journal autocomplete, in the spirit of
 * Fava's fuzzy filter: the query is split into tokens (whitespace or
 * colons), every token must match as a case-insensitive subsequence of
 * the account name, and matches are ranked so exact components and
 * substrings come before scattered subsequence matches.
 */

export interface AccountMatch {
  account: string;
  /** Indices into `account` that matched, for highlighting. */
  positions: number[];
}

/** Greedy subsequence match; returns matched indices or null. */
function subsequencePositions(token: string, lower: string): number[] | null {
  const positions: number[] = [];
  let from = 0;
  for (const ch of token) {
    const at = lower.indexOf(ch, from);
    if (at === -1) return null;
    positions.push(at);
    from = at + 1;
  }
  return positions;
}

function tokenScore(token: string, account: string, lower: string): number | null {
  const positions = subsequencePositions(token, lower);
  if (positions === null) return null;
  const components = lower.split(":");
  let score = 0;
  if (components.includes(token)) score += 100;
  else if (components.some((c) => c.startsWith(token))) score += 60;
  else if (lower.includes(token)) score += 40;
  // Prefer matches at component starts and compact matches.
  for (const pos of positions) {
    if (pos === 0 || account[pos - 1] === ":") score += 5;
  }
  const span = positions[positions.length - 1] - positions[0] + 1;
  score -= (span - token.length) * 2;
  score -= positions[0] * 0.1;
  return score;
}

export function searchAccounts(
  accounts: string[],
  query: string,
  limit = 30,
): AccountMatch[] {
  const tokens = query.toLowerCase().split(/[\s:]+/).filter(Boolean);
  if (tokens.length === 0) {
    return accounts.slice(0, limit).map((account) => ({ account, positions: [] }));
  }
  const scored: { match: AccountMatch; score: number }[] = [];
  for (const account of accounts) {
    const lower = account.toLowerCase();
    let total = 0;
    const positions = new Set<number>();
    let ok = true;
    for (const token of tokens) {
      const score = tokenScore(token, account, lower);
      if (score === null) {
        ok = false;
        break;
      }
      total += score;
      for (const pos of subsequencePositions(token, lower) ?? []) positions.add(pos);
    }
    if (ok) {
      scored.push({
        match: { account, positions: [...positions].sort((a, b) => a - b) },
        score: total,
      });
    }
  }
  return scored
    .sort((a, b) => b.score - a.score || a.match.account.localeCompare(b.match.account))
    .slice(0, limit)
    .map(({ match }) => match);
}
