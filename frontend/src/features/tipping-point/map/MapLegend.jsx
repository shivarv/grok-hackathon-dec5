import { pct } from "../../../lib/format.js";
import { FACE, faceSvg } from "./faces.js";

/** Face legend with live counts for the current year/scenario. */
export default function MapLegend({ counts, thresholds, showFunded }) {
  const rules = {
    green: `< ${pct(thresholds.amber)}`,
    amber: `${pct(thresholds.amber)}–${pct(thresholds.red)}`,
    red: `≥ ${pct(thresholds.red)} or Poor today`,
  };
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted">
      {["green", "amber", "red"].map((s) => (
        <span key={s} className="inline-flex items-center gap-1.5">
          <span dangerouslySetInnerHTML={{ __html: faceSvg(s, 20) }} />
          <span className="font-semibold text-foreground">{counts[s]}</span> {FACE[s].label}
          <span className="text-slate-400">({rules[s]})</span>
        </span>
      ))}
      {showFunded && (
        <span className="inline-flex items-center gap-1.5">
          <span className="h-4 w-4 rounded-full ring-[3px] ring-blue-600" /> Funded in this plan
        </span>
      )}
    </div>
  );
}
