/** Small custom SVG charts in the Calm style — no charting library.
 * Values arrive as numbers parsed from decimal strings, for display only. */

import { useState } from "react";
import { axisTickIndexes } from "./axis-ticks";
import { donutSegments, shadeColor, type DonutRow } from "./donut-segments";
import { formatCompactMoney, formatMoney } from "./format";

// Palette lives in index.css as --chart-1..24 so themes can restyle it.
export const CHART_COLORS = Array.from(
  { length: 24 },
  (_, i) => `var(--chart-${i + 1})`,
);

export interface ChartPoint {
  label: string;
  /** Null = no value at this x (e.g. before a series' first price). */
  value: number | null;
  incomplete?: boolean;
}

export interface ChartSeries {
  label: string;
  /** Tooltip currency when it differs per series; axis uses the prop. */
  currency?: string;
  points: ChartPoint[];
}

const W = 720;
const H = 260;
const PAD = { top: 12, right: 16, bottom: 28, left: 64 };

function scale(values: number[], includeZero: boolean): { min: number; max: number } {
  // Reduce, not Math.min(...values): spreading a very long series
  // (130k+ price points) overflows the call stack.
  let min = values.reduce((a, b) => Math.min(a, b), Infinity);
  let max = values.reduce((a, b) => Math.max(a, b), -Infinity);
  if (includeZero) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const pad = (max - min) * 0.08;
  return { min: min - pad, max: max + pad };
}

function yTicks(min: number, max: number): number[] {
  return Array.from({ length: 5 }, (_, i) => min + ((max - min) * i) / 4);
}

function Axis({
  min,
  max,
  currency,
  labels,
  xFor,
}: {
  min: number;
  max: number;
  currency: string;
  labels: string[];
  xFor: (index: number) => number;
}) {
  const yFor = (value: number) =>
    PAD.top + ((max - value) / (max - min)) * (H - PAD.top - PAD.bottom);
  const tickIndexes = axisTickIndexes(labels, xFor);
  return (
    <g>
      {yTicks(min, max).map((tick, i) => (
        <g key={i}>
          <line
            x1={PAD.left}
            x2={W - PAD.right}
            y1={yFor(tick)}
            y2={yFor(tick)}
            stroke="var(--color-line)"
            strokeWidth="1"
          />
          <text
            x={PAD.left - 8}
            y={yFor(tick) + 4}
            textAnchor="end"
            fontSize="11"
            fill="var(--color-muted)"
          >
            {formatCompactMoney(tick, currency)}
          </text>
        </g>
      ))}
      {tickIndexes.map((i) => (
        <text
          key={i}
          x={xFor(i)}
          y={H - 8}
          textAnchor={
            labels.length === 1
              ? "middle"
              : i === 0
                ? "start"
                : i === labels.length - 1
                  ? "end"
                  : "middle"
          }
          fontSize="11"
          fill="var(--color-muted)"
        >
          {labels[i]}
        </text>
      ))}
    </g>
  );
}

function Legend({
  labels,
  hidden,
  onToggle,
}: {
  labels: string[];
  hidden: Set<string>;
  onToggle: (label: string) => void;
}) {
  if (labels.length < 2) return null;
  return (
    <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {labels.map((label, i) => {
        const isHidden = hidden.has(label);
        return (
          <button
            key={label}
            type="button"
            aria-pressed={!isHidden}
            title={isHidden ? `Show ${label}` : `Hide ${label}`}
            onClick={() => onToggle(label)}
            className={`flex cursor-pointer items-center gap-1.5 rounded px-1 py-0.5 transition hover:bg-canvas hover:text-ink ${
              isHidden ? "opacity-40 line-through" : ""
            }`}
          >
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ background: CHART_COLORS[i % CHART_COLORS.length] }}
            />
            {label}
          </button>
        );
      })}
    </div>
  );
}

function useHiddenSeries(labels: string[]) {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  // Intersect with current labels: after a data change, stale hidden
  // labels must not count toward the guard or strand every series.
  const effective = new Set(labels.filter((label) => hidden.has(label)));
  const toggle = (label: string) =>
    setHidden((prev) => {
      const next = new Set(labels.filter((l) => prev.has(l)));
      if (next.has(label)) next.delete(label);
      else if (labels.length - next.size > 1) next.add(label);
      return next;
    });
  return { hidden: effective, toggle };
}

/** Contiguous runs of non-null points, with their x indexes. */
function lineSegments(
  points: ChartPoint[],
): { index: number; value: number }[][] {
  const segments: { index: number; value: number }[][] = [];
  let current: { index: number; value: number }[] = [];
  points.forEach((point, index) => {
    if (point.value === null) {
      if (current.length > 0) segments.push(current);
      current = [];
    } else {
      current.push({ index, value: point.value });
    }
  });
  if (current.length > 0) segments.push(current);
  return segments;
}

export function LineChart({
  series,
  currency,
}: {
  series: ChartSeries[];
  currency: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const { hidden, toggle } = useHiddenSeries(series.map((s) => s.label));
  const visible = series.filter((s) => !hidden.has(s.label));
  const labels = series[0]?.points.map((p) => p.label) ?? [];
  const values = visible.flatMap((s) =>
    s.points.flatMap((p) => (p.value === null ? [] : [p.value])),
  );
  if (labels.length === 0 || values.length === 0) {
    // Keep the legend so a chart whose series are all hidden (after a
    // data change) can be unhidden instead of stranding the user.
    return (
      <div>
        <Legend labels={series.map((s) => s.label)} hidden={hidden} onToggle={toggle} />
        <p className="py-8 text-center text-sm text-muted">No data in this period.</p>
      </div>
    );
  }
  const { min, max } = scale(values, false);
  const innerW = W - PAD.left - PAD.right;
  const xFor = (index: number) =>
    PAD.left + (labels.length === 1 ? innerW / 2 : (index / (labels.length - 1)) * innerW);
  const yFor = (value: number) =>
    PAD.top + ((max - value) / (max - min)) * (H - PAD.top - PAD.bottom);
  const incomplete = visible.some((s) => s.points.some((p) => p.incomplete));

  return (
    <div>
      <Legend labels={series.map((s) => s.label)} hidden={hidden} onToggle={toggle} />
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="w-full"
          role="img"
          aria-label={series.map((s) => s.label).join(", ")}
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
            const x = ((e.clientX - rect.left) / rect.width) * W;
            const index = Math.round(((x - PAD.left) / innerW) * (labels.length - 1));
            setHover(Math.max(0, Math.min(labels.length - 1, index)));
          }}
        >
          <Axis min={min} max={max} currency={currency} labels={labels} xFor={xFor} />
          {visible.map((s) => {
            const si = series.indexOf(s);
            return (
            <g key={s.label}>
              {lineSegments(s.points).map((segment, gi) =>
                segment.length === 1 ? (
                  <circle
                    key={gi}
                    cx={xFor(segment[0].index)}
                    cy={yFor(segment[0].value)}
                    r="3"
                    fill={CHART_COLORS[si % CHART_COLORS.length]}
                  />
                ) : (
                  <polyline
                    key={gi}
                    fill="none"
                    stroke={CHART_COLORS[si % CHART_COLORS.length]}
                    strokeWidth="2.5"
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={segment
                      .map((p) => `${xFor(p.index)},${yFor(p.value)}`)
                      .join(" ")}
                  />
                ),
              )}
              {s.points.map((p, i) =>
                p.incomplete && p.value !== null ? (
                  <circle
                    key={i}
                    cx={xFor(i)}
                    cy={yFor(p.value)}
                    r="4"
                    fill="var(--color-warn-bg)"
                    stroke="var(--color-warn-ink)"
                    strokeWidth="1.5"
                  />
                ) : null,
              )}
              {hover !== null && s.points[hover]?.value != null && (
                <circle
                  cx={xFor(hover)}
                  cy={yFor(s.points[hover].value as number)}
                  r="4.5"
                  fill={CHART_COLORS[si % CHART_COLORS.length]}
                  stroke="var(--color-card)"
                  strokeWidth="1.5"
                />
              )}
            </g>
            );
          })}
          {hover !== null && (
            <line
              x1={xFor(hover)}
              x2={xFor(hover)}
              y1={PAD.top}
              y2={H - PAD.bottom}
              stroke="var(--color-sage)"
              strokeDasharray="3 3"
            />
          )}
        </svg>
        {hover !== null && (
          <div
            className="pointer-events-none absolute top-0 rounded-lg bg-card px-3 py-2 text-xs shadow-lg ring-1 ring-line"
            style={{
              left: `${(xFor(hover) / W) * 100}%`,
              transform: `translateX(${hover > labels.length / 2 ? "-110%" : "10%"})`,
            }}
          >
            <div className="mb-1 font-medium">{labels[hover]}</div>
            {visible
              .filter((s) => s.points[hover]?.value != null)
              .map((s) => {
                const si = series.indexOf(s);
                return (
                  <div key={s.label} className="tabular flex items-center gap-1.5">
                    <span
                      className="inline-block h-2 w-2 rounded-full"
                      style={{ background: CHART_COLORS[si % CHART_COLORS.length] }}
                    />
                    {s.label}:{" "}
                    {formatMoney(String(s.points[hover]?.value), s.currency ?? currency)}
                    {s.points[hover]?.incomplete ? " (incomplete)" : ""}
                  </div>
                );
              })}
          </div>
        )}
      </div>
      {incomplete && (
        <p className="mt-1 text-xs text-warn-ink">
          ○ marks points where some amounts had no price and are excluded.
        </p>
      )}
    </div>
  );
}

export interface BarBucket {
  label: string;
  values: { label: string; value: number }[];
  incomplete?: boolean;
}

export function GroupedBars({
  buckets,
  currency,
}: {
  buckets: BarBucket[];
  currency: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const labels = [...new Set(buckets.flatMap((b) => b.values.map((v) => v.label)))];
  const { hidden, toggle } = useHiddenSeries(labels);
  const visibleLabels = labels.filter((l) => !hidden.has(l));
  const values = buckets.flatMap((b) =>
    b.values.filter((v) => !hidden.has(v.label)).map((v) => v.value),
  );
  if (buckets.length === 0 || values.length === 0) {
    return (
      <div>
        <Legend labels={labels} hidden={hidden} onToggle={toggle} />
        <p className="py-8 text-center text-sm text-muted">No data in this period.</p>
      </div>
    );
  }
  const { min, max } = scale(values, true);
  const innerW = W - PAD.left - PAD.right;
  const slot = innerW / buckets.length;
  const barW = Math.min(28, (slot * 0.72) / Math.max(1, visibleLabels.length));
  const yFor = (value: number) =>
    PAD.top + ((max - value) / (max - min)) * (H - PAD.top - PAD.bottom);
  const zeroY = yFor(0);
  const incomplete = buckets.some((b) => b.incomplete);
  const hovered = hover !== null ? buckets[hover] : null;
  const income = hidden.has("Income")
    ? undefined
    : hovered?.values.find((v) => v.label === "Income")?.value;
  const expenses = hidden.has("Expenses")
    ? undefined
    : hovered?.values.find((v) => v.label === "Expenses")?.value;
  return (
    <div>
      <Legend labels={labels} hidden={hidden} onToggle={toggle} />
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="w-full"
          role="img"
          aria-label={labels.join(", ")}
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
            const x = ((e.clientX - rect.left) / rect.width) * W;
            const index = Math.floor((x - PAD.left) / slot);
            setHover(index >= 0 && index < buckets.length ? index : null);
          }}
        >
          <Axis
            min={min}
            max={max}
            currency={currency}
            labels={buckets.map((b) => b.label)}
            xFor={(i) => PAD.left + slot * i + slot / 2}
          />
          {hover !== null && (
            <rect
              x={PAD.left + slot * hover}
              y={PAD.top}
              width={slot}
              height={H - PAD.top - PAD.bottom}
              fill="var(--color-accent)"
              opacity="0.07"
            />
          )}
          {buckets.map((bucket, bi) =>
            bucket.values
              .filter((entry) => !hidden.has(entry.label))
              .map((entry, vi) => {
              const x =
                PAD.left +
                slot * bi +
                slot / 2 -
                (barW * visibleLabels.length) / 2 +
                vi * barW;
              const y = yFor(Math.max(entry.value, 0));
              const height = Math.abs(zeroY - yFor(entry.value));
              return (
                <rect
                  key={`${bi}-${entry.label}`}
                  x={x + 0.5}
                  y={entry.value >= 0 ? y : zeroY}
                  width={Math.max(1, barW - 1)}
                  height={Math.max(height, entry.value === 0 ? 0 : 1)}
                  rx="2"
                  fill={CHART_COLORS[labels.indexOf(entry.label) % CHART_COLORS.length]}
                  opacity={hover === null || hover === bi ? 1 : 0.45}
                />
              );
            }),
          )}
        </svg>
        {hovered && hover !== null && (
          <div
            className="pointer-events-none absolute top-0 rounded-lg bg-card px-3 py-2 text-xs shadow-lg ring-1 ring-line"
            style={{
              left: `${((PAD.left + slot * hover + slot / 2) / W) * 100}%`,
              transform: `translateX(${hover > buckets.length / 2 ? "-110%" : "10%"})`,
            }}
          >
            <div className="mb-1 font-medium">
              {hovered.label}
              {hovered.incomplete ? " (incomplete)" : ""}
            </div>
            {hovered.values
              .filter((entry) => !hidden.has(entry.label))
              .map((entry) => (
              <div key={entry.label} className="tabular flex items-center gap-1.5">
                <span
                  className="inline-block h-2 w-2 rounded-full"
                  style={{
                    background:
                      CHART_COLORS[labels.indexOf(entry.label) % CHART_COLORS.length],
                  }}
                />
                {entry.label}: {formatMoney(String(entry.value), currency)}
              </div>
            ))}
            {income !== undefined && expenses !== undefined && (
              <div className="tabular mt-1 border-t border-line pt-1 font-medium">
                Net: {formatMoney(String(income - expenses), currency)}
              </div>
            )}
          </div>
        )}
      </div>
      {incomplete && (
        <p className="mt-1 text-xs text-warn-ink">
          Some buckets are incomplete — amounts without a price are excluded.
        </p>
      )}
    </div>
  );
}

export function Donut({
  rows,
  currency,
  total,
}: {
  rows: DonutRow[];
  currency: string;
  total: string | null;
}) {
  // Hover is a row, optionally narrowed to one outer-ring segment.
  const [hover, setHover] = useState<{ row: number; sub: number | null } | null>(
    null,
  );
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  const { segments, hasNegativeChildren } = donutSegments(rows);
  // "Other" (the aggregated tail) is neutral; named rows cycle the
  // palette. With more rows than colors the cycle repeats far
  // apart, except the wrap point: if the last drawn slice would
  // reuse the first slice's color (they are neighbours on the
  // ring), shift it by one.
  const drawn = segments.filter((s) => s.fraction > 0).length;
  const rowColor = (i: number): string => {
    if (segments[i].row.other) return "var(--color-muted)";
    let index = i % CHART_COLORS.length;
    if (drawn > CHART_COLORS.length && i === drawn - 1 && index === 0) {
      index = 1;
    }
    return CHART_COLORS[index];
  };
  const twoRing = segments.some((s) => s.outer.length > 0);
  const hasNegative = rows.some((r) => Number(r.amount) < 0);
  const positiveSum = rows.reduce((acc, r) => acc + Math.max(0, Number(r.amount)), 0);
  const hovered = hover !== null ? segments[hover.row] : null;
  const hoveredOuter =
    hover !== null && hover.sub !== null && hovered
      ? hovered.outer[hover.sub]
      : null;
  // A leaf row's outer segment is the row itself, so it hovers
  // exactly like the inner slice.
  const hoveredSub =
    hoveredOuter && hoveredOuter.kind !== "leaf" ? hoveredOuter : null;
  const track = (e: React.MouseEvent) => {
    const rect = (e.currentTarget as Element)
      .closest("[data-donut]")
      ?.getBoundingClientRect();
    if (rect) setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
  };
  // Single ring keeps the original geometry; two rings shrink the
  // hole so both layers fit the same 180 viewBox.
  const inner = twoRing ? { r: 45.6, w: 21.6 } : { r: 70, w: 26 };
  const outer = { r: 65.4, w: 13.2 };
  const ring = (
    fraction: number,
    start: number,
    radius: number,
    width: number,
  ) => {
    const circumference = 2 * Math.PI * radius;
    return {
      strokeWidth: width,
      strokeDasharray: `${Math.max(0, fraction * circumference - 2)} ${circumference}`,
      strokeDashoffset: -start * circumference,
    };
  };
  const centerLabel = hoveredSub
    ? hoveredSub.label === "(direct)"
      ? hovered!.row.label
      : hoveredSub.label
    : hovered
      ? hovered.row.label
      : "Total";
  const centerValue = hoveredSub
    ? positiveSum > 0
      ? `${((hoveredSub.amount / positiveSum) * 100).toFixed(1)}%`
      : formatCompactMoney(hoveredSub.amount, currency)
    : hovered
      ? hovered.percent !== null
        ? `${hovered.percent.toFixed(1)}%`
        : formatCompactMoney(Number(hovered.row.amount), currency)
      : formatCompactMoney(Number(total ?? 0), currency);
  return (
    <div
      data-donut
      className="@container relative flex flex-1 flex-col items-center gap-4"
      onMouseLeave={() => {
        setHover(null);
        setPos(null);
      }}
    >
      <svg viewBox="0 0 180 180" className="h-60 w-60 shrink-0" role="img" aria-label="Allocation">
        {segments.map((segment, i) =>
          segment.fraction > 0 ? (
            <circle
              key={`inner-${i}`}
              cx="90"
              cy="90"
              r={inner.r}
              fill="none"
              stroke={rowColor(i)}
              opacity={hover === null || hover.row === i ? 1 : 0.35}
              transform="rotate(-90 90 90)"
              className="cursor-pointer transition-all"
              {...ring(
                segment.fraction,
                segment.start,
                inner.r,
                inner.w + (hover?.row === i && hover.sub === null ? (twoRing ? 3 : 6) : 0),
              )}
              onMouseEnter={(e) => {
                setHover({ row: i, sub: null });
                track(e);
              }}
              onMouseMove={track}
            />
          ) : null,
        )}
        {segments.map((segment, i) =>
          segment.outer.map((sub, j) =>
            sub.fraction > 0 ? (
              <circle
                key={`outer-${i}-${j}`}
                cx="90"
                cy="90"
                r={outer.r}
                fill="none"
                stroke={
                  sub.shade === null
                    ? rowColor(i)
                    : shadeColor(rowColor(i), sub.shade)
                }
                opacity={
                  hover === null || hover.row !== i
                    ? hover === null
                      ? 1
                      : 0.35
                    : hover.sub === null || hover.sub === j
                      ? 1
                      : 0.55
                }
                transform="rotate(-90 90 90)"
                className="cursor-pointer transition-all"
                {...ring(
                  sub.fraction,
                  sub.start,
                  outer.r,
                  outer.w + (hover?.row === i && hover.sub === j ? 3 : 0),
                )}
                onMouseEnter={(e) => {
                  setHover({ row: i, sub: j });
                  track(e);
                }}
                onMouseMove={track}
              />
            ) : null,
          ),
        )}
        <text x="90" y="86" textAnchor="middle" fontSize="11" fill="var(--color-muted)">
          {centerLabel}
        </text>
        <text x="90" y="106" textAnchor="middle" fontSize="15" fontWeight="600" fill="var(--color-ink)">
          {centerValue}
        </text>
      </svg>
      {/* Legend lists top-level rows only; sub-accounts are identified
          by hovering the outer ring. Two columns only when the card
          itself is wide enough for label + amount + percent; in a
          half-width card they truncate labels like "Groceries". */}
      <ul className="grid w-full gap-x-6 gap-y-1.5 text-sm @[36rem]:grid-cols-2">
        {segments.map(({ row, percent }, i) => (
          <li
            key={`${row.label}-${i}`}
            className={`flex cursor-pointer items-baseline gap-2 rounded px-1 ${
              hover?.row === i ? "bg-canvas font-medium" : ""
            }`}
            onMouseEnter={(e) => {
              setHover({ row: i, sub: null });
              track(e);
            }}
            onMouseMove={track}
          >
            <span
              className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ background: rowColor(i) }}
            />
            <span className="min-w-0 flex-1 truncate" title={row.label}>
              {row.label}
            </span>
            <span className="tabular">{formatMoney(row.amount, currency)}</span>
            <span className="tabular w-14 text-right text-muted">
              {percent !== null ? `${percent.toFixed(1)}%` : "—"}
            </span>
          </li>
        ))}
      </ul>
      {hovered && pos && (
        <div
          className="pointer-events-none absolute z-10 rounded-lg bg-card px-3 py-2 text-xs shadow-lg ring-1 ring-line"
          style={{ left: pos.x + 14, top: pos.y + 14 }}
        >
          <div className="tabular flex items-center gap-1.5">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{
                background:
                  hoveredSub && hoveredSub.shade !== null
                    ? shadeColor(
                        rowColor(hover!.row),
                        hoveredSub.shade,
                      )
                    : rowColor(hover!.row),
              }}
            />
            <span className="font-medium">
              {hoveredSub
                ? `${hovered.row.label} · ${hoveredSub.label}`
                : hovered.row.label}
            </span>
          </div>
          <div className="tabular mt-0.5">
            {hoveredSub ? (
              <>
                {formatMoney(String(hoveredSub.amount), currency)}
                {Number(hovered.row.amount) > 0
                  ? ` · ${((hoveredSub.amount / Number(hovered.row.amount)) * 100).toFixed(1)}% of ${hovered.row.label}`
                  : ""}
                {positiveSum > 0
                  ? ` · ${((hoveredSub.amount / positiveSum) * 100).toFixed(1)}% of total`
                  : ""}
              </>
            ) : (
              <>
                {formatMoney(hovered.row.amount, currency)}
                {hovered.percent !== null
                  ? ` · ${hovered.percent.toFixed(1)}% of ${
                      hasNegative ? "positive groups" : "total"
                    }`
                  : ""}
              </>
            )}
          </div>
        </div>
      )}
      {hasNegative && (
        <p className="w-full text-xs text-warn-ink">
          Negative groups are listed but not drawn as slices; percents
          are shares of the positive groups. Consider value = "absolute"
          for this widget.
        </p>
      )}
      {hasNegativeChildren && (
        <p className="w-full text-xs text-warn-ink">
          Negative sub-accounts are not drawn in the outer ring.
        </p>
      )}
    </div>
  );
}
