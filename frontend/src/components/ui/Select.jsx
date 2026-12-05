import { useId } from "react";
import { cn } from "../../lib/cn.js";
import FormField, { fieldClasses } from "./FormField.jsx";

/** `options` is [{ value, label }]. */
export default function Select({ label, options, value, onChange, hint, className, ...props }) {
  const id = useId();
  return (
    <FormField id={id} label={label} hint={hint}>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn(fieldClasses, "h-10 cursor-pointer", className)}
        {...props}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </FormField>
  );
}
