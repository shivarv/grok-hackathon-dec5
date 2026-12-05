/**
 * Minimal responsive SVG line chart.
 * data: array of objects; xKey: field for x; series: [{ key, label, color }]
 */
/** Smallest "nice" step (1, 2, 2.5, 5 x 10^k) that is >= raw. */
function niceStep(raw) {
  const pow = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => s >= raw);
}

export default function LineChart({ data, xKey, series, yMin = 0, yMax, tickStep, height = 220, yLabel }) {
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
  const yTicks = [];
  for (let t = yMin; t <= top + 1e-9; t += step) yTicks.push(Math.round(t * 100) / 100);
  const xStep = Math.max(1, Math.ceil((xMax - xMin) / 8));
  const xTicks = xs.filter((v) => (v - xMin) % xStep === 0);

  const path = (key) => {
    let d = "";
    let pen = false;
    for (const row of data) {
      const v = row[key];
      if (v === null || v === undefined) {
        pen = false;
        continue;
      }
      d += `${pen ? "L" : "M"}${x(row[xKey]).toFixed(1)},${y(v).toFixed(1)} `;
      pen = true;
    }
    return d;
  };

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={yLabel}>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="stroke-border" strokeWidth="1" />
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
        {series.map((s) => (
          <path key={s.key} d={path(s.key)} fill="none" stroke={s.color} strokeWidth="2.5" strokeLinejoin="round" />
        ))}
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
