import { cn } from "../../lib/cn.js";

/** Centers content and applies the standard page gutters. */
export default function Container({ className, children }) {
  return <div className={cn("mx-auto w-full max-w-7xl px-4 sm:px-6", className)}>{children}</div>;
}
