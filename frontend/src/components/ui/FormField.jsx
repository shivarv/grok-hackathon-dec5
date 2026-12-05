/** Label + control + error/hint text, shared by Input and Textarea. */
export default function FormField({ id, label, error, hint, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-foreground">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p className="text-xs text-danger">{error}</p>
      ) : (
        hint && <p className="text-xs text-muted">{hint}</p>
      )}
    </div>
  );
}

export const fieldClasses =
  "w-full rounded-lg border border-border bg-surface px-3 text-sm text-foreground placeholder:text-muted " +
  "focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary disabled:opacity-50";

export const fieldErrorClasses = "border-danger focus:ring-danger focus:border-danger";
