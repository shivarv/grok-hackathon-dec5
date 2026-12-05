import { cn } from "../../lib/cn.js";

/** Horizontal bars for a few values on one scale. bars: [{ label, value, color, display }] */
export default function BarCompare({ bars, className }) {
  const max = Math.max(...bars.map((b) => Math.abs(b.value || 0)), 1);
  return (
    <div className={cn("flex flex-col gap-3", className)}>
      {bars.map((b) => (
        <div key={b.label}>
          <div className="mb-1 flex justify-between text-sm">
            <span className="font-medium text-foreground">{b.label}</span>
            <span className="font-semibold tabular-nums text-foreground">{b.display}</span>
          </div>
          <div className="h-6 w-full overflow-hidden rounded-md bg-background">
            <div
              className="h-full rounded-md transition-all duration-500"
              style={{ width: `${(Math.abs(b.value || 0) / max) * 100}%`, backgroundColor: b.color }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
