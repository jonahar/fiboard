/**
 * What a list-like view should show. The point is that a failed fetch
 * is never rendered as an empty result, and a query that has not run
 * yet (disabled while status loads) is loading, not empty.
 */
export type ListKind = "loading" | "error" | "empty" | "ready";

export function listKind(args: {
  hasData: boolean;
  isLoading: boolean;
  isError: boolean;
  count: number;
}): ListKind {
  if (args.count > 0) return "ready";
  if (args.isError && !args.hasData) return "error";
  if (args.isLoading || !args.hasData) return "loading";
  return "empty";
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message;
  return "unknown error";
}
