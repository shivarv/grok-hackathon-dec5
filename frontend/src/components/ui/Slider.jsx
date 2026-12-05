import { useId } from "react";

/** Labeled range input that shows its formatted value. */
export default function Slider({ label, value, onChange, min, max, step = 1, format = (v) => v, hint }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium text-foreground">
          {label}
        </label>
        <span className="text-sm font-semibold tabular-nums text-primary">{format(value)}</span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full cursor-pointer accent-primary"
      />
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}
