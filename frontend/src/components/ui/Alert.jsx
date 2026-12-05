import { cn } from "../../lib/cn.js";

const variants = {
  danger: "bg-danger-soft text-danger border-danger/20",
  success: "bg-success-soft text-success border-success/20",
  info: "bg-primary-soft text-primary border-primary/20",
};

export default function Alert({ variant = "info", title, children, className }) {
  return (
    <div role="alert" className={cn("rounded-lg border px-4 py-3 text-sm", variants[variant], className)}>
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className={cn(title && "mt-1")}>{children}</div>}
    </div>
  );
}
