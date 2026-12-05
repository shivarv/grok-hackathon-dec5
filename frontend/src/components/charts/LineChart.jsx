import { useId } from "react";

/** Smallest "nice" step (1, 2, 2.5, 5 x 10^k) that is >= raw. */
function niceStep(raw) {
  const pow = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw);
}

/**
 * Minimal responsive SVG line chart with optional gradient area fill.
 * data: array of objects; xKey: field for x; series: [{ key, label, color }]
 */
export default function LineChart({ data, xKey, series, yMin = 0, yMax, tickStep, height = 220, yLabel, area = true }) {
  const uid = useId().replace(/:/g, "");
  if (!data?.length) return <p className="py-8 text-center text-sm text-muted">No data</p>;

  const W = 640;
  const H = height;
  const pad = { l: 40, r: 12, t: 12, b: 28 };
  const xs = data.map((d) => d[xKey]);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  const values = data.flatMap((d) => series.map((s) => d[s.key])).filter((v) => v !== null && v !== undefined);
  const dataMax = Math.max(...values, 1);
  const step = tickStep ?? niceStep(((yMax ?? dataMax) - yMin) / 4);
  const top = yMax ?? Math.ceil(dataMax / step) * step;
  const x = (v) => pad.l + ((v - xMin) / Math.max(xMax - xMin, 1)) * (W - pad.l - pad.r);
  const y = (v) => H - pad.b - ((v - yMin) / Math.max(top - yMin, 1)) * (H - pad.t - pad.b);
  const base = y(yMin);
  const yTicks = [];
  for (let t = yMin; t <= top + 1e-9; t += step) yTicks.push(Math.round(t * 100) / 100);
  const xStep = Math.max(1, Math.ceil((xMax - xMin) / 8));
  const xTicks = xs.filter((v) => (v - xMin) % xStep === 0);

  /** Contiguous runs of non-null points, as [x, y] pixel pairs. */
  const segments = (key) => {
    const out = [];
    let cur = [];
    for (const row of data) {
      const v = row[key];
      if (v === null || v === undefined) {
        if (cur.length) out.push(cur);
        cur = [];
      } else {
        cur.push([x(row[xKey]), y(v)]);
      }
    }
    if (cur.length) out.push(cur);
    return out;
  };
  const linePath = (segs) => segs.map((s) => s.map(([px, py], i) => `${i ? "L" : "M"}${px.toFixed(1)},${py.toFixed(1)}`).join(" ")).join(" ");
  const areaPath = (segs) =>
    segs
      .filter((s) => s.length > 1)
      .map((s) => `M${s[0][0].toFixed(1)},${base} ` + s.map(([px, py]) => `L${px.toFixed(1)},${py.toFixed(1)}`).join(" ") + ` L${s[s.length - 1][0].toFixed(1)},${base} Z`)
      .join(" ");

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={yLabel}>
        <defs>
          {series.map((s, i) => (
            <linearGradient key={s.key} id={`${uid}-g${i}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity="0.28" />
              <stop offset="100%" stopColor={s.color} stopOpacity="0" />
            </linearGradient>
          ))}
        </defs>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="stroke-border" strokeWidth="1" strokeDasharray="3 4" />
            <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" className="fill-muted text-[11px]">
              {t}
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} x={x(t)} y={H - 8} textAnchor="middle" className="fill-muted text-[11px]">
            {t}
          </text>
        ))}
        {series.map((s, i) => {
          const segs = segments(s.key);
          return (
            <g key={s.key}>
              {area && <path d={areaPath(segs)} fill={`url(#${uid}-g${i})`} stroke="none" />}
              <path d={linePath(segs)} fill="none" stroke={s.color} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
            </g>
          );
        })}
      </svg>
      <div className="mt-2 flex flex-wrap gap-4">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5 text-xs text-muted">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}
