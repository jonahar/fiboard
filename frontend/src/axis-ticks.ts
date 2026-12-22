/** Pick which x-axis labels to draw: at most 8, evenly spaced from the
 * first to the last point, so the final label never crowds its
 * neighbour (the old every-Nth-plus-forced-last scheme overlapped the
 * two rightmost labels whenever the last point fell just after a tick).
 * The label count drops further when even spacing would be tighter
 * than the labels are wide — the last label is end-anchored, so it
 * needs roughly 1.5 label widths of clearance. */
export function axisTickIndexes(
  labels: string[],
  xFor: (index: number) => number,
): number[] {
  const n = labels.length;
  if (n <= 2) return labels.map((_, i) => i);
  // ~5.6px per character at the axis font size (11px).
  const maxLabelWidth =
    labels.reduce((max, label) => Math.max(max, label.length), 0) * 5.6;
  const minSpacing = 1.5 * maxLabelWidth + 6;
  const perIndex = (xFor(n - 1) - xFor(0)) / (n - 1);
  let count = Math.min(n, 8);
  while (
    count > 2 &&
    Math.floor((n - 1) / (count - 1)) * perIndex < minSpacing
  ) {
    count -= 1;
  }
  return Array.from({ length: count }, (_, i) =>
    Math.round((i * (n - 1)) / (count - 1)),
  );
}
