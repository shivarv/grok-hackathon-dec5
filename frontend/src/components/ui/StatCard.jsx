import { cn } from "../../lib/cn.js";
import Icon from "./Icon.jsx";

const tones = {
  neutral: { text: "text-foreground", bar: "from-slate-400 to-slate-300", chip: "bg-slate-100 text-slate-600" },
  primary: { text: "text-primary", bar: "from-indigo-500 to-violet-500", chip: "bg-primary-soft text-primary" },
  good: { text: "text-good", bar: "from-emerald-500 to-teal-400", chip: "bg-good-soft text-good" },
  fair: { text: "text-fair", bar: "from-amber-500 to-orange-400", chip: "bg-fair-soft text-fair" },
  poor: { text: "text-poor", bar: "from-rose-500 to-red-500", chip: "bg-poor-soft text-poor" },
};

/** KPI tile: gradient accent, optional icon, big value, hint line. */
export default function StatCard({ label, value, hint, tone = "neutral", icon, className }) {
  const t = tones[tone];
  return (
    <div
      className={cn(
        "group relative overflow-hidden rounded-card border border-border/70 bg-surface px-4 py-4 shadow-card transition-all hover:-translate-y-0.5 hover:shadow-lg",
        className,
      )}
    >
      <span className={cn("absolute inset-x-0 top-0 h-1 bg-gradient-to-r", t.bar)} />
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</p>
        {icon && (
          <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", t.chip)}>
            <Icon name={icon} className="h-4 w-4" />
          </span>
        )}
      </div>
      <p className={cn("mt-1 text-2xl font-bold tabular-nums tracking-tight", t.text)}>{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}
