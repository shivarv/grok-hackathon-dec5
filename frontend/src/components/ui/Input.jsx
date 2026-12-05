import { useId } from "react";
import { cn } from "../../lib/cn.js";
import FormField, { fieldClasses, fieldErrorClasses } from "./FormField.jsx";

export default function Input({ label, error, hint, id, className, ...props }) {
  const autoId = useId();
  const inputId = id || autoId;

  return (
    <FormField id={inputId} label={label} error={error} hint={hint}>
      <input
        id={inputId}
        className={cn(fieldClasses, "h-10", error && fieldErrorClasses, className)}
        aria-invalid={Boolean(error)}
        {...props}
      />
    </FormField>
  );
}
