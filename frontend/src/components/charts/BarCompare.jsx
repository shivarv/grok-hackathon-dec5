import { cn } from "../../lib/cn.js";

const GRADIENTS = {
  primary: "linear-gradient(90deg, #4f46e5, #7c3aed)",
  poor: "linear-gradient(90deg, #f97316, #dc2626)",
  good: "linear-gradient(90deg, #10b981, #0891b2)",
};

/** Horizontal bars for a few values on one scale. bars: [{ label, value, tone | color, display }] */
export default function BarCompare({ bars, className }) {
  const max = Math.max(...bars.map((b) => Math.abs(b.value || 0)), 1);
  return (
    <div className={cn("flex flex-col gap-4", className)}>
      {bars.map((b) => (
        <div key={b.label}>
          <div className="mb-1.5 flex justify-between text-sm">
            <span className="font-medium text-foreground">{b.label}</span>
            <span className="font-semibold tabular-nums text-foreground">{b.display}</span>
          </div>
          <div className="h-7 w-full overflow-hidden rounded-lg bg-slate-100">
            <div
              className="h-full rounded-lg shadow-sm transition-all duration-700 ease-out"
              style={{ width: `${(Math.abs(b.value || 0) / max) * 100}%`, background: GRADIENTS[b.tone] || b.color }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
