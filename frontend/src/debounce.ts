import { useEffect, useRef, useState } from "react";

/** Trailing-edge debouncer for search inputs: each keystroke resets
 * the timer, so a burst of typing commits once, after the pause. */
export class Debouncer<T> {
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private readonly delayMs: number,
    private readonly commit: (value: T) => void,
  ) {}

  input(value: T): void {
    this.cancel();
    this.timer = setTimeout(() => {
      this.timer = null;
      this.commit(value);
    }, this.delayMs);
  }

  /** Commit now (clearing a search, pressing Enter). */
  immediate(value: T): void {
    this.cancel();
    this.commit(value);
  }

  cancel(): void {
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
  }

  get pending(): boolean {
    return this.timer !== null;
  }
}

export const SEARCH_DEBOUNCE_MS = 200;

/**
 * Local text state for a URL-backed search box. Typing updates the
 * box immediately; the URL (and therefore the fetch) updates after a
 * short pause, immediately on clear/Enter, and never mid-IME-
 * composition. External changes (back/forward, Clear filters) sync
 * the box and cancel any pending commit.
 */
export function useDebouncedSearchText(
  value: string | undefined,
  commit: (value: string | undefined) => void,
) {
  const [text, setText] = useState(value ?? "");
  const composing = useRef(false);
  const committed = useRef(value ?? "");
  const commitRef = useRef(commit);
  commitRef.current = commit;
  const debouncer = useRef<Debouncer<string> | null>(null);
  if (debouncer.current === null) {
    debouncer.current = new Debouncer<string>(SEARCH_DEBOUNCE_MS, (next) => {
      committed.current = next;
      commitRef.current(next || undefined);
    });
  }

  // External change (navigation, Clear): adopt it, drop pending work.
  useEffect(() => {
    const external = value ?? "";
    if (external !== committed.current) {
      committed.current = external;
      debouncer.current?.cancel();
      setText(external);
    }
  }, [value]);

  useEffect(() => () => debouncer.current?.cancel(), []);

  return {
    text,
    onChange: (next: string) => {
      setText(next);
      if (composing.current) return;
      if (next === "") debouncer.current?.immediate(next);
      else debouncer.current?.input(next);
    },
    onCompositionStart: () => {
      composing.current = true;
      debouncer.current?.cancel();
    },
    onCompositionEnd: (next: string) => {
      composing.current = false;
      setText(next);
      if (next === "") debouncer.current?.immediate(next);
      else debouncer.current?.input(next);
    },
    commitNow: () => debouncer.current?.immediate(text),
  };
}
