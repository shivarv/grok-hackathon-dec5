import { cn } from "../../lib/cn.js";
import Icon from "./Icon.jsx";

const tones = {
  neutral: {
    text: "text-foreground",
    bar: "from-slate-400 to-slate-300",
    chip: "bg-slate-100 text-slate-600",
    solid: "bg-gradient-to-br from-sky-500 to-blue-600 text-white shadow-[0_8px_20px_-8px_rgb(37_99_235/0.6)]",
    hover: "hover:border-sky-300",
    active: "border-sky-400 bg-gradient-to-br from-sky-50 via-white to-white shadow-[0_12px_30px_-12px_rgb(37_99_235/0.4)]",
  },
  primary: {
    text: "text-primary",
    bar: "from-indigo-500 to-violet-500",
    chip: "bg-primary-soft text-primary",
    solid: "bg-brand text-white shadow-glow",
    hover: "hover:border-indigo-300",
    active: "border-indigo-400 bg-gradient-to-br from-indigo-50 via-white to-white shadow-[0_12px_30px_-12px_rgb(79_70_229/0.45)]",
  },
  good: {
    text: "text-good",
    bar: "from-emerald-500 to-teal-400",
    chip: "bg-good-soft text-good",
    solid: "bg-gradient-to-br from-emerald-500 to-teal-500 text-white shadow-[0_8px_20px_-8px_rgb(16_185_129/0.6)]",
    hover: "hover:border-emerald-300",
    active: "border-emerald-400 bg-gradient-to-br from-emerald-50 via-white to-white shadow-[0_12px_30px_-12px_rgb(16_185_129/0.45)]",
  },
  fair: {
    text: "text-fair",
    bar: "from-amber-500 to-orange-400",
    chip: "bg-fair-soft text-fair",
    solid: "bg-gradient-to-br from-amber-500 to-orange-500 text-white",
    hover: "hover:border-amber-300",
    active: "border-amber-400 bg-gradient-to-br from-amber-50 via-white to-white shadow-lg",
  },
  poor: {
    text: "text-poor",
    bar: "from-rose-500 to-red-500",
    chip: "bg-poor-soft text-poor",
    solid: "bg-gradient-to-br from-rose-500 to-red-600 text-white shadow-[0_8px_20px_-8px_rgb(225_29_72/0.6)]",
    hover: "hover:border-rose-300",
    active: "border-rose-400 bg-gradient-to-br from-rose-50 via-white to-white shadow-[0_12px_30px_-12px_rgb(225_29_72/0.4)]",
  },
};

/**
 * KPI tile with optional icon and hint.
 * Pass onClick to make it a filter tab (no accent stripe); `active` marks the selected one.
 */
export default function StatCard({ label, value, hint, tone = "neutral", icon, className, onClick, active = false, actionHint }) {
  const t = tones[tone];
  const clickable = Boolean(onClick);
  const Tag = clickable ? "button" : "div";
  return (
    <Tag
      type={clickable ? "button" : undefined}
      onClick={onClick}
      aria-pressed={clickable ? active : undefined}
      className={cn(
        "group relative overflow-hidden rounded-card border bg-surface px-4 py-4 text-left transition-all duration-200",
        clickable
          ? cn(
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2",
              active ? cn("border-2 -translate-y-0.5", t.active) : cn("border-border/70 shadow-sm hover:-translate-y-0.5 hover:shadow-md", t.hover),
            )
          : "border-border/70 shadow-card hover:-translate-y-0.5 hover:shadow-lg",
        className,
      )}
    >
      {!clickable && <span className={cn("absolute inset-x-0 top-0 h-1 bg-gradient-to-r", t.bar)} />}
      <div className="flex items-start justify-between gap-3">
        <p className={cn("text-[11px] font-semibold uppercase tracking-wider", active ? (tone === "neutral" ? "text-sky-700" : t.text) : "text-muted")}>{label}</p>
        {icon && (
          <span
            className={cn(
              "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-all duration-200",
              active ? cn(t.solid, "scale-110") : t.chip,
            )}
          >
            <Icon name={icon} className="h-4 w-4" />
          </span>
        )}
      </div>
      <p className={cn("mt-1 text-2xl font-bold tabular-nums tracking-tight", t.text)}>{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
      {clickable && (
        <p
          className={cn(
            "mt-2 flex items-center gap-1 text-[11px] font-semibold transition-colors",
            active ? (tone === "neutral" ? "text-sky-700" : t.text) : "text-slate-400 group-hover:text-slate-600",
          )}
        >
          {active && <Icon name="check" className="h-3.5 w-3.5" strokeWidth={3} />}
          {actionHint ?? (active ? "Filtering list · click to clear" : "Click to filter list")}
        </p>
      )}
    </Tag>
  );
}
