import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Debouncer } from "./debounce";

describe("Debouncer", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("commits once after the pause, with the last value", () => {
    const commit = vi.fn();
    const debouncer = new Debouncer<string>(200, commit);
    for (const text of ["c", "co", "cof", "coffee"]) {
      debouncer.input(text);
      vi.advanceTimersByTime(50);
    }
    expect(commit).not.toHaveBeenCalled();
    vi.advanceTimersByTime(200);
    expect(commit).toHaveBeenCalledTimes(1);
    expect(commit).toHaveBeenCalledWith("coffee");
  });

  it("immediate commits now and cancels the pending value", () => {
    const commit = vi.fn();
    const debouncer = new Debouncer<string>(200, commit);
    debouncer.input("coffee");
    debouncer.immediate("");
    expect(commit).toHaveBeenCalledTimes(1);
    expect(commit).toHaveBeenCalledWith("");
    vi.advanceTimersByTime(500);
    expect(commit).toHaveBeenCalledTimes(1);
  });

  it("cancel drops the pending commit", () => {
    const commit = vi.fn();
    const debouncer = new Debouncer<string>(200, commit);
    debouncer.input("coffee");
    expect(debouncer.pending).toBe(true);
    debouncer.cancel();
    expect(debouncer.pending).toBe(false);
    vi.advanceTimersByTime(500);
    expect(commit).not.toHaveBeenCalled();
  });
});
