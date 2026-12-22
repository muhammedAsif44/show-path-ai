import type { ReactNode } from 'react';

/**
 * Small charts drawn with plain SVG and divs (no chart library).
 * Every chart sits in a <figure> with a caption that says in plain words what it shows,
 * and a hidden table with the same numbers for screen readers.
 */
const VIOLET = '#5B47FB';
const CORAL = '#FF6B4A';

export function Figure({
  title,
  explain,
  children,
}: {
  title: string;
  explain: string;
  children: ReactNode;
}) {
  return (
    <figure className="mb-4 rounded-xl border border-ink/10 bg-white p-5">
      <figcaption className="mb-3">
        <span className="block font-semibold">{title}</span>
        <span className="block text-sm text-ink/70">{explain}</span>
      </figcaption>
      {children}
    </figure>
  );
}

export interface Series {
  name: string;
  color: string;
  values: number[];
}

/** Lines over time. `labels` are the x values (for example days). */
export function LineChart({
  labels,
  series,
  label,
}: {
  labels: string[];
  series: Series[];
  label: string;
}) {
  const w = 600;
  const h = 160;
  const pad = 24;
  const max = Math.max(1, ...series.flatMap((s) => s.values));
  const x = (i: number) =>
    pad + (labels.length < 2 ? 0 : (i * (w - 2 * pad)) / (labels.length - 1));
  const y = (v: number) => h - pad - (v * (h - 2 * pad)) / max;
  return (
    <div>
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} className="w-full">
        <line x1={pad} y1={h - pad} x2={w - pad} y2={h - pad} stroke="#14122B33" />
        <text x={4} y={pad} fontSize="11" fill="#14122B">
          {max}
        </text>
        <text x={4} y={h - pad} fontSize="11" fill="#14122B">
          0
        </text>
        {series.map((s) => (
          <polyline
            key={s.name}
            fill="none"
            stroke={s.color}
            strokeWidth="2.5"
            points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(' ')}
          />
        ))}
        <text x={pad} y={h - 6} fontSize="11" fill="#14122B">
          {labels[0]}
        </text>
        <text x={w - pad} y={h - 6} fontSize="11" fill="#14122B" textAnchor="end">
          {labels[labels.length - 1]}
        </text>
      </svg>
      <ul className="mt-1 flex gap-4 text-sm">
        {series.map((s) => (
          <li key={s.name} className="flex items-center gap-1.5">
            <span className="inline-block h-1 w-5 rounded" style={{ background: s.color }} />
            {s.name}
          </li>
        ))}
      </ul>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Day</th>
            {series.map((s) => (
              <th key={s.name} scope="col">
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {labels.map((l, i) => (
            <tr key={l}>
              <th scope="row">{l}</th>
              {series.map((s) => (
                <td key={s.name}>{s.values[i]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A row of bars with the value written at the end. The longest bar is the biggest value. */
export function BarList({
  rows,
  unit,
  color = VIOLET,
}: {
  rows: { label: string; value: number; note?: string }[];
  unit: string;
  color?: string;
}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="flex flex-col gap-2">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="font-medium">{r.label}</span>
            <span className="tabular-nums">
              {r.value} {unit}
            </span>
          </div>
          <div className="mt-1 h-2.5 rounded-full bg-canvas" aria-hidden="true">
            <div
              className="h-full rounded-full"
              style={{ width: `${(r.value / max) * 100}%`, background: color }}
            />
          </div>
          {r.note && <p className="mt-1 text-sm text-ink/70">{r.note}</p>}
        </li>
      ))}
    </ul>
  );
}

/** Tiny bars, one per week, for one topic. */
export function WeekBars({
  weeks,
  label,
}: {
  weeks: { week: string; count: number }[];
  label: string;
}) {
  const max = Math.max(1, ...weeks.map((w) => w.count));
  return (
    <div>
      <div className="flex h-10 items-end gap-1" role="img" aria-label={label}>
        {weeks.map((w) => (
          <div
            key={w.week}
            title={`Week of ${w.week}: ${w.count}`}
            className="w-3 rounded-t"
            style={{ height: `${Math.max(4, (w.count / max) * 100)}%`, background: CORAL }}
          />
        ))}
      </div>
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>
          {weeks.map((w) => (
            <tr key={w.week}>
              <th scope="row">Week of {w.week}</th>
              <td>{w.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const COLORS = { violet: VIOLET, coral: CORAL };
