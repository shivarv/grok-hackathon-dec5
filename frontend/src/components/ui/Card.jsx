import { cn } from "../../lib/cn.js";

export function Card({ className, children, ...props }) {
  return (
    <div
      className={cn("animate-rise rounded-card border border-border/70 bg-surface/95 shadow-card backdrop-blur", className)}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({ title, description, action, className }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-4 border-b border-border/70 px-6 py-4", className)}>
      <div className="flex items-start gap-3">
        <span className="bg-brand mt-1 h-4 w-1 shrink-0 rounded-full" />
        <div>
          <h2 className="text-base font-semibold text-foreground">{title}</h2>
          {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
        </div>
      </div>
      {action}
    </div>
  );
}

export function CardBody({ className, children }) {
  return <div className={cn("px-6 py-4", className)}>{children}</div>;
}
