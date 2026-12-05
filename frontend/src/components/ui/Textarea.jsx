import { useId } from "react";
import { cn } from "../../lib/cn.js";
import FormField, { fieldClasses, fieldErrorClasses } from "./FormField.jsx";

export default function Textarea({ label, error, hint, id, rows = 3, className, ...props }) {
  const autoId = useId();
  const inputId = id || autoId;

  return (
    <FormField id={inputId} label={label} error={error} hint={hint}>
      <textarea
        id={inputId}
        rows={rows}
        className={cn(fieldClasses, "py-2 resize-y", error && fieldErrorClasses, className)}
        aria-invalid={Boolean(error)}
        {...props}
      />
    </FormField>
  );
}
