import { describe, expect, it } from "vitest";
import { errorMessage, listKind, shouldRetry } from "./query-state";

describe("listKind", () => {
  it("shows ready when there are items, even if a refetch failed", () => {
    expect(
      listKind({ hasData: true, isLoading: false, isError: true, count: 3 }),
    ).toBe("ready");
  });

  it("shows error, not empty, when the fetch failed with no data", () => {
    expect(
      listKind({ hasData: false, isLoading: false, isError: true, count: 0 }),
    ).toBe("error");
  });

  it("shows loading while fetching or before the query has run", () => {
    expect(
      listKind({ hasData: false, isLoading: true, isError: false, count: 0 }),
    ).toBe("loading");
    // Disabled query (waiting on status): not loading-flagged, no data.
    expect(
      listKind({ hasData: false, isLoading: false, isError: false, count: 0 }),
    ).toBe("loading");
  });

  it("shows empty only for a successful empty result", () => {
    expect(
      listKind({ hasData: true, isLoading: false, isError: false, count: 0 }),
    ).toBe("empty");
  });
});

describe("errorMessage", () => {
  it("uses the Error message and falls back otherwise", () => {
    expect(errorMessage(new Error("500 Internal Server Error"))).toBe(
      "500 Internal Server Error",
    );
    expect(errorMessage("nope")).toBe("unknown error");
    expect(errorMessage(null)).toBe("unknown error");
  });
});

describe("shouldRetry", () => {
  it("never retries an aborted request", () => {
    const abort = new Error("aborted");
    abort.name = "AbortError";
    expect(shouldRetry(0, abort)).toBe(false);
  });

  it("retries real failures up to 3 times", () => {
    const error = new Error("500 Internal Server Error");
    expect(shouldRetry(0, error)).toBe(true);
    expect(shouldRetry(2, error)).toBe(true);
    expect(shouldRetry(3, error)).toBe(false);
  });
});
