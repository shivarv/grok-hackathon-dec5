import { useLayoutEffect, useRef, useState } from "react";
import { cn } from "../../lib/cn.js";

/** Segmented control with a sliding gradient highlight. `options` is [{ value, label }]. */
export default function Tabs({ options, value, onChange, className }) {
  const listRef = useRef(null);
  const [pill, setPill] = useState(null);
  const labels = options.map((o) => o.label).join("|");

  useLayoutEffect(() => {
    const measure = () => {
      const el = listRef.current?.querySelector('[aria-selected="true"]');
      if (el) setPill({ left: el.offsetLeft, width: el.offsetWidth });
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [value, labels]);

  return (
    <div
      ref={listRef}
      role="tablist"
      className={cn("relative inline-flex gap-1 rounded-xl border border-border bg-surface/80 p-1 shadow-sm backdrop-blur", className)}
    >
      {pill && (
        <span
          aria-hidden="true"
          className="bg-brand absolute inset-y-1 rounded-lg shadow-glow transition-all duration-300 ease-out"
          style={{ left: pill.left, width: pill.width }}
        />
      )}
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={String(opt.value)}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              "relative z-10 whitespace-nowrap rounded-lg px-3.5 py-1.5 text-sm font-medium transition-colors duration-300",
              active ? "text-white" : "text-muted hover:text-primary",
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
