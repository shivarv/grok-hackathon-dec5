import { cn } from "../../lib/cn.js";

const tones = {
  neutral: "text-foreground",
  primary: "text-primary",
  good: "text-good",
  fair: "text-fair",
  poor: "text-poor",
};

/** KPI tile: small label, big value, optional hint line. */
export default function StatCard({ label, value, hint, tone = "neutral", className }) {
  return (
    <div className={cn("rounded-card border border-border bg-surface px-4 py-3 shadow-sm", className)}>
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={cn("mt-1 text-2xl font-bold tabular-nums", tones[tone])}>{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}
