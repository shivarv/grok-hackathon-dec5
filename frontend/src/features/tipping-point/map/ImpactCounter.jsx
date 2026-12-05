import { Icon } from "../../../components/ui";
import { money } from "../../../lib/format.js";

/** Headline: expected Poor bridges in N years, do nothing vs act now. */
export default function ImpactCounter({ row, year, actNow, budget, fundedCount, netBenefit, planYears }) {
  const dn = row.expected_poor_do_nothing;
  const an = row.expected_poor_act_now;
  const fewer = dn - an;
  const max = Math.max(dn, 1);

  return (
    <div className="bg-hero relative overflow-hidden rounded-card p-6 text-white shadow-card">
      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr] lg:items-center">
        <div>
          <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-indigo-200/80">
            <Icon name="clock" className="h-4 w-4" /> {year === 0 ? "Today" : `In ${year} ${year === 1 ? "year" : "years"}`}
          </p>
          {year === 0 ? (
            <p className="mt-2 text-2xl font-bold leading-snug sm:text-3xl">
              <span className="text-gradient">{Math.round(dn)} bridges</span> are in Poor condition today.
            </p>
          ) : (
            <p className="mt-2 text-2xl font-bold leading-snug sm:text-3xl">
              ~<span className="text-gradient">{Math.round(dn)} bridges</span> likely Poor if we do nothing
              {actNow && (
                <>
                  , <span className="text-emerald-300">~{Math.round(an)}</span> if we invest {money(budget)} now
                </>
              )}
              .
            </p>
          )}
          <p className="mt-2 max-w-xl text-sm text-indigo-100/80">
            {actNow
              ? `Funding ${fundedCount} preventive projects avoids about ${fewer.toFixed(1)} Poor bridges by then, with an expected net benefit of ${money(netBenefit)} (${planYears}-year plan).`
              : "Switch to “Act now” to see how a preventive budget changes the picture."}
          </p>
        </div>
        <div className="flex flex-col gap-3 rounded-xl border border-white/10 bg-white/5 p-4 backdrop-blur">
          {[
            ["Do nothing", dn, "linear-gradient(90deg,#f97316,#ef4444)"],
            ...(actNow ? [[`Act now (${money(budget)})`, an, "linear-gradient(90deg,#10b981,#06b6d4)"]] : []),
          ].map(([label, value, bg]) => (
            <div key={label}>
              <div className="mb-1 flex justify-between text-xs text-indigo-100/80">
                <span>{label}</span>
                <span className="font-semibold text-white">{value.toFixed(1)} expected Poor</span>
              </div>
              <div className="h-2.5 overflow-hidden rounded-full bg-white/10">
                <div className="h-full rounded-full transition-all duration-500" style={{ width: `${(value / max) * 100}%`, background: bg }} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
