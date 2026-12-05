import { useEffect, useRef } from "react";
import { cn } from "../../../lib/cn.js";
import { faceSvg } from "./faces.js";

function Face({ state, size = 14 }) {
  return <span className="inline-block shrink-0" dangerouslySetInnerHTML={{ __html: faceSvg(state, size) }} />;
}

function Stat({ icon, value, className, title }) {
  return (
    <span className={cn("flex items-center gap-1.5 tabular-nums", className)} title={title}>
      {icon}
      {value}
    </span>
  );
}

/** Key for the compact year cards. */
export function YearTimelineKey({ actNow }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
      <span className="flex items-center gap-1"><Face state="red" /> turned red</span>
      <span className="flex items-center gap-1"><Face state="amber" /> turned amber</span>
      <span className="flex items-center gap-1"><Face state="green" /> improved</span>
      <span>= stayed the same</span>
      {actNow && <span className="text-blue-600">🔧 kept from red by the plan</span>}
    </div>
  );
}

/** One compact card per year; the shown year is highlighted and scrolled into view. */
export default function YearTimeline({ changes, shown, target, actNow, onPick }) {
  const listRef = useRef(null);

  useEffect(() => {
    // Scroll only the strip sideways (never the page) to keep the shown year centered.
    const list = listRef.current;
    const el = list?.querySelector(`[data-year="${shown}"]`);
    if (list && el) list.scrollTo({ left: el.offsetLeft - list.clientWidth / 2 + el.offsetWidth / 2, behavior: "smooth" });
  }, [shown]);

  return (
    <div ref={listRef} className="grid grid-flow-col auto-cols-[minmax(5.75rem,1fr)] gap-2 overflow-x-auto pb-1">
      {changes.map((c) => {
        const current = c.year === shown;
        const revealed = c.year <= shown;
        const inRange = c.year <= Math.max(target, shown);
        return (
          <button
            key={c.year}
            data-year={c.year}
            onClick={() => onPick(c.year)}
            title={`Year ${c.year}: +${c.toRed} turned red, +${c.toAmber} turned amber, ${c.improved} improved, ${c.same} stayed the same${actNow ? `, ${c.kept} kept from red by the plan` : ""}`}
            className={cn(
              "rounded-xl border px-2.5 py-2 text-left text-sm transition-all duration-300",
              current
                ? "-translate-y-0.5 border-indigo-400 bg-gradient-to-br from-indigo-50 via-white to-white shadow-[0_10px_25px_-12px_rgb(79_70_229/0.5)]"
                : revealed
                  ? "border-border bg-surface hover:border-indigo-200"
                  : "border-dashed border-border bg-surface/60 hover:border-indigo-200",
              !inRange && "opacity-40",
            )}
          >
            <p className={cn("text-[11px] font-semibold uppercase tracking-wider", current ? "text-primary" : "text-muted")}>Yr {c.year}</p>
            <div className={cn("mt-1 flex flex-col gap-0.5 transition-opacity duration-300", revealed ? "opacity-100" : "opacity-30")}>
              <Stat icon={<Face state="red" />} value={`+${c.toRed}`} className={c.toRed ? "font-bold text-red-600" : "text-slate-400"} />
              <Stat icon={<Face state="amber" />} value={`+${c.toAmber}`} className={c.toAmber ? "font-bold text-amber-600" : "text-slate-400"} />
              {c.improved > 0 && <Stat icon={<Face state="green" />} value={`+${c.improved}`} className="font-bold text-emerald-600" />}
              <Stat icon={<span className="w-3.5 text-center font-bold text-slate-400">=</span>} value={c.same} className="text-slate-500" />
              {actNow && <Stat icon={<span className="w-3.5 text-center text-[11px]">🔧</span>} value={c.kept} className="font-semibold text-blue-600" />}
            </div>
          </button>
        );
      })}
    </div>
  );
}
