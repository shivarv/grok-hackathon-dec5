import { useId } from "react";
import { cn } from "../../lib/cn.js";
import FormField, { fieldClasses } from "./FormField.jsx";

/** Styled native select (keeps keyboard/accessibility). `options` is [{ value, label }]. */
export default function Select({ label, options, value, onChange, hint, className, ...props }) {
  const id = useId();
  return (
    <FormField id={id} label={label} hint={hint}>
      <div className="group relative">
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={cn(
            fieldClasses,
            "h-10 cursor-pointer appearance-none truncate pr-10 font-medium shadow-sm transition hover:border-primary/40",
            className,
          )}
          {...props}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <span className="pointer-events-none absolute inset-y-1 right-1 flex w-8 items-center justify-center rounded-md bg-primary-soft text-primary transition group-hover:bg-primary group-hover:text-white">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m6 9 6 6 6-6" />
          </svg>
        </span>
      </div>
    </FormField>
  );
}
