import { cn } from "../../lib/cn.js";

/** Segmented control. `options` is [{ value, label }]. */
export default function Tabs({ options, value, onChange, className }) {
  return (
    <div role="tablist" className={cn("inline-flex rounded-lg border border-border bg-background p-1", className)}>
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={String(opt.value)}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              "rounded-md px-3 py-1 text-sm font-medium transition-colors",
              active ? "bg-surface text-foreground shadow-sm" : "text-muted hover:text-foreground",
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
