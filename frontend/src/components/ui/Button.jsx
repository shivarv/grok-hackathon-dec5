import { cn } from "../../lib/cn.js";
import Spinner from "./Spinner.jsx";

const variants = {
  primary: "bg-brand text-white shadow-glow hover:brightness-110",
  secondary: "bg-surface text-foreground border border-border hover:bg-background",
  danger: "bg-danger text-white hover:bg-danger-hover",
  ghost: "text-muted hover:bg-background hover:text-foreground",
};

const sizes = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  lg: "h-12 px-6 text-base",
};

export default function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className,
  children,
  ...props
}) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-all",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2",
        "disabled:pointer-events-none disabled:opacity-50",
        variants[variant],
        sizes[size],
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Spinner size="sm" />}
      {children}
    </button>
  );
}
