import { cn } from "../../lib/cn.js";

/** Segmented control. `options` is [{ value, label }]. */
export default function Tabs({ options, value, onChange, className }) {
  return (
    <div
      role="tablist"
      className={cn("inline-flex gap-1 rounded-xl border border-border bg-surface/80 p-1 shadow-sm backdrop-blur", className)}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={String(opt.value)}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              "whitespace-nowrap rounded-lg px-3.5 py-1.5 text-sm font-medium transition-all",
              active ? "bg-brand text-white shadow-glow" : "text-muted hover:bg-primary-soft hover:text-primary",
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
