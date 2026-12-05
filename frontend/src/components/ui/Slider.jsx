import { useId } from "react";

/** Labeled range input with gradient fill, value pill and min/max labels. */
export default function Slider({ label, value, onChange, min, max, step = 1, format = (v) => v, hint, showRange = true }) {
  const id = useId();
  const pct = max > min ? ((value - min) / (max - min)) * 100 : 0;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium text-foreground">
          {label}
        </label>
        <span className="rounded-full bg-primary-soft px-2.5 py-0.5 text-xs font-semibold tabular-nums text-primary ring-1 ring-indigo-100">
          {format(value)}
        </span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="range-slider w-full"
        style={{ "--pct": `${pct}%` }}
      />
      {showRange && (
        <div className="-mt-0.5 flex justify-between text-[11px] font-medium text-slate-400">
          <span>{format(min)}</span>
          <span>{format(max)}</span>
        </div>
      )}
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}
