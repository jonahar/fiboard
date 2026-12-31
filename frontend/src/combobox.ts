/**
 * Commit decisions for the filter comboboxes (account/tag fuzzy fields
 * and the currency selector), kept pure so the Enter/blur behavior is
 * testable without component tests.
 *
 * Rules: Enter on empty text never selects the first suggestion — it
 * clears a fuzzy filter and reverts the currency. Blur applies an
 * exact match (or an emptied fuzzy field) and reverts anything else,
 * so tabbing away no longer silently discards a fully typed value.
 */

export type FuzzyCommit =
  | { action: "clear" }
  | { action: "select"; value: string }
  | { action: "revert" };

/** Tag fields accept a leading '#'; the stored value never has one. */
function normalizeFuzzy(text: string): string {
  return text.trim().replace(/^#/, "");
}

export function fuzzyEnterCommit(
  text: string,
  highlighted: string | undefined,
): FuzzyCommit {
  const normalized = normalizeFuzzy(text);
  if (!normalized) return { action: "clear" };
  // A highlighted suggestion wins; otherwise apply the raw text as
  // typed (e.g. an account subtree that is not itself a suggestion).
  return { action: "select", value: highlighted ?? normalized };
}

export function fuzzyBlurCommit(
  text: string,
  value: string,
  items: string[],
): FuzzyCommit {
  const normalized = normalizeFuzzy(text);
  if (!normalized) return value ? { action: "clear" } : { action: "revert" };
  if (normalized === value) return { action: "revert" };
  if (items.includes(normalized)) return { action: "select", value: normalized };
  return { action: "revert" };
}

export type CurrencyCommit =
  | { action: "select"; value: string }
  | { action: "revert" };

export function currencyEnterCommit(
  text: string,
  highlighted: string | undefined,
): CurrencyCommit {
  if (!text.trim()) return { action: "revert" };
  return highlighted
    ? { action: "select", value: highlighted }
    : { action: "revert" };
}

export function currencyBlurCommit(
  text: string,
  value: string,
  currencies: string[],
): CurrencyCommit {
  const normalized = text.trim().toUpperCase();
  if (!normalized || normalized === value) return { action: "revert" };
  if (currencies.includes(normalized)) {
    return { action: "select", value: normalized };
  }
  return { action: "revert" };
}
