import { Card, CardBody, CardHeader, DataTable, StatCard } from "../../components/ui";
import { money, num, pct } from "../../lib/format.js";
import { ConditionBadge, RiskBadge, shortId } from "./shared.jsx";

export default function OverviewSection({ summary, bridges, onSelectBridge }) {
  const top = bridges
    .filter((b) => !b.mandatory && (b.expected_net_benefit ?? 0) > 0)
    .sort((a, b) => b.risk_probability - a.risk_probability)
    .slice(0, 8);

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Total bridges" value={num(summary.total_bridges)} />
        <StatCard label="Good" value={num(summary.good)} tone="good" />
        <StatCard label="Fair" value={num(summary.fair)} tone="fair" />
        <StatCard label="Poor" value={num(summary.poor)} tone="poor" hint="Routed to engineering review" />
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <StatCard
          label="Elevated deterioration risk"
          value={num(summary.elevated_risk)}
          tone="primary"
          hint={`P(poor) ≥ ${pct(summary.elevated_risk_threshold)} within ${summary.horizon_years} yrs`}
        />
        <StatCard
          label="Preventive investment (favorable projects)"
          value={money(summary.total_preventive_investment)}
          hint={`${summary.favorable_projects} bridges with positive net benefit`}
        />
        <StatCard
          label="Expected net benefit"
          value={money(summary.total_net_benefit)}
          tone="good"
          hint={`Assumes ${pct(summary.assumed_effectiveness)} preventive effectiveness`}
        />
      </div>

      <Card>
        <CardHeader title="Highest-risk preventive candidates" description="Click a bridge to open its cost-of-waiting analysis." />
        <CardBody>
          <DataTable
            rows={top}
            rowKey={(r) => r.bridge_id}
            onRowClick={(r) => onSelectBridge(r.bridge_id)}
            maxHeight="none"
            columns={[
              { key: "bridge_id", label: "Bridge", render: (r) => <span className="font-medium">{shortId(r.bridge_id)}</span> },
              { key: "town", label: "Town" },
              { key: "facility", label: "Carries" },
              { key: "condition", label: "Condition", render: (r) => <ConditionBadge code={r.condition} /> },
              { key: "risk_probability", label: "Risk", align: "right", render: (r) => <RiskBadge p={r.risk_probability} /> },
              { key: "preventive_cost", label: "Act now", align: "right", render: (r) => money(r.preventive_cost) },
              { key: "expected_net_benefit", label: "Net benefit", align: "right", render: (r) => money(r.expected_net_benefit) },
            ]}
          />
        </CardBody>
      </Card>
    </div>
  );
}
