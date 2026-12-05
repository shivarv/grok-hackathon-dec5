import { useMemo, useState } from "react";
import { Badge, Card, CardBody, CardHeader, DataTable, Icon, StatCard } from "../../components/ui";
import { money, num, pct } from "../../lib/format.js";
import { BridgeLink, Location, CONDITION, ConditionBadge, RiskBadge } from "./shared.jsx";

/** Dark gradient hero: the portfolio-level "cost of doing nothing" story. */
function Hero({ summary }) {
  const ratio = summary.total_preventive_investment ? summary.total_net_benefit / summary.total_preventive_investment : null;
  const total = summary.total_bridges || 1;
  return (
    <div className="bg-hero relative overflow-hidden rounded-card p-6 text-white shadow-card sm:p-8">
      <div className="grid gap-8 lg:grid-cols-[1.4fr_1fr] lg:items-center">
        <div>
          <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-indigo-200/80">
            <Icon name="sparkles" className="h-4 w-4" /> Cost of doing nothing · {summary.horizon_years}-year horizon
          </p>
          <p className="mt-3 text-4xl font-extrabold tracking-tight sm:text-5xl">
            <span className="text-gradient">{money(summary.total_net_benefit)}</span>
          </p>
          <p className="mt-2 max-w-xl text-sm text-indigo-100/80">
            Expected net benefit from funding {summary.favorable_projects} preventive projects now, for{" "}
            <span className="font-semibold text-white">{money(summary.total_preventive_investment)}</span> of work
            {ratio ? ` (about ${ratio.toFixed(1)}× return)` : ""}, assuming {pct(summary.assumed_effectiveness)} effectiveness.
          </p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4 backdrop-blur">
          <p className="text-xs font-medium text-indigo-100/70">Network condition, {summary.total_bridges} bridges</p>
          <div className="mt-3 flex h-3 overflow-hidden rounded-full bg-white/10">
            {["good", "fair", "poor"].map((k, i) => (
              <span key={k} style={{ width: `${(summary[k] / total) * 100}%`, backgroundColor: CONDITION["GFP"[i]].color }} />
            ))}
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2 text-center">
            {[
              ["Good", summary.good, "text-emerald-300"],
              ["Fair", summary.fair, "text-amber-300"],
              ["Poor", summary.poor, "text-rose-300"],
            ].map(([label, n, cls]) => (
              <div key={label}>
                <p className={`text-xl font-bold ${cls}`}>{n}</p>
                <p className="text-[11px] text-indigo-100/60">{label}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

const SEGMENTS = {
  all: { title: "All bridges", description: "Every bridge in the inventory, highest risk first.", filter: () => true },
  elevated: {
    title: "Elevated deterioration risk",
    description: "Fair or Good bridges whose predicted chance of becoming Poor is at or above the threshold.",
    filter: (b, s) => (b.risk_probability ?? 0) >= s.elevated_risk_threshold,
  },
  favorable: {
    title: "Favorable preventive projects",
    description: "Acting now beats waiting under the current assumptions.",
    filter: (b) => !b.mandatory && (b.expected_net_benefit ?? 0) > 0,
  },
  review: {
    title: "Engineering review",
    description: "Poor or scour-critical bridges. Handled by engineers, never traded off for money.",
    filter: (b) => b.mandatory,
  },
};

export default function OverviewSection({ summary, bridges, onSelectBridge }) {
  // null = no card selected = show every bridge. Clicking the selected card again clears it.
  const [segment, setSegment] = useState(null);
  const seg = SEGMENTS[segment ?? "all"];
  const rows = useMemo(() => bridges.filter((b) => seg.filter(b, summary)), [bridges, seg, summary]);
  const card = (key) => ({ active: segment === key, onClick: () => setSegment((s) => (s === key ? null : key)) });

  return (
    <div className="flex flex-col gap-6">
      <Hero summary={summary} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard
          label="Total bridges"
          value={num(summary.total_bridges)}
          icon="bridge"
          hint="Every bridge in the inventory"
          active={!segment}
          onClick={() => setSegment(null)}
          actionHint={segment ? "Click to show all" : "Showing all bridges"}
        />
        <StatCard
          label="Elevated risk"
          value={num(summary.elevated_risk)}
          tone="primary"
          icon="trending"
          hint={`P(poor) ≥ ${pct(summary.elevated_risk_threshold)} in ${summary.horizon_years} yrs`}
          {...card("elevated")}
        />
        <StatCard
          label="Preventive investment"
          value={money(summary.total_preventive_investment)}
          tone="good"
          icon="dollar"
          hint={`${summary.favorable_projects} favorable projects`}
          {...card("favorable")}
        />
        <StatCard label="Engineering review" value={num(summary.mandatory_review)} tone="poor" icon="shield" hint="Poor or scour critical" {...card("review")} />
      </div>

      <Card>
        <CardHeader
          title={`${seg.title} (${rows.length})`}
          description={`${seg.description} Click a bridge to open its analysis.`}
          action={
            segment && (
              <button onClick={() => setSegment(null)} className="rounded-lg px-2.5 py-1 text-xs font-semibold text-primary hover:bg-primary-soft">
                Clear filter ✕
              </button>
            )
          }
        />
        <CardBody>
          <DataTable
            rows={rows}
            rowKey={(r) => r.bridge_id}
            onRowClick={(r) => onSelectBridge(r.bridge_id)}
            initialSort={{ key: "risk_probability", dir: "desc" }}
            pageSize={10}
            columns={[
              { key: "bridge_id", label: "Bridge", render: (r) => <BridgeLink id={r.bridge_id} onOpen={onSelectBridge} /> },
              { key: "town", label: "Location", render: (r) => <Location town={r.town} /> },
              { key: "facility", label: "Carries", className: "max-w-56 truncate" },
              { key: "condition", label: "Condition", render: (r) => <ConditionBadge code={r.condition} /> },
              { key: "risk_probability", label: "Risk", align: "right", render: (r) => (r.risk_probability == null ? <Badge variant="poor">Review</Badge> : <RiskBadge p={r.risk_probability} />) },
              { key: "preventive_cost", label: "Act now", align: "right", render: (r) => money(r.preventive_cost) },
              {
                key: "expected_net_benefit",
                label: "Net benefit",
                align: "right",
                render: (r) => <span className={(r.expected_net_benefit ?? 0) < 0 ? "font-semibold text-danger" : "font-semibold text-good"}>{money(r.expected_net_benefit)}</span>,
              },
            ]}
          />
        </CardBody>
      </Card>
    </div>
  );
}
