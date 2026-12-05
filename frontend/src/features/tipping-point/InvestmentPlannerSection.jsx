import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import { Card, CardBody, CardHeader, DataTable, Input, Slider, StatCard, Tabs } from "../../components/ui";
import { useAsync, useDebounced } from "../../hooks/useAsync.js";
import { money, num, pct } from "../../lib/format.js";
import { ConditionBadge, List, LoadError, Loading, RiskBadge, shortId } from "./shared.jsx";

const MIN = 100_000;
const MAX = 10_000_000;

const columns = (onSelectBridge) => [
  { key: "bridge_id", label: "Bridge", render: (r) => <button className="font-medium text-primary hover:underline" onClick={() => onSelectBridge(r.bridge_id)}>{shortId(r.bridge_id)}</button> },
  { key: "town", label: "Town" },
  { key: "condition", label: "Condition", render: (r) => <ConditionBadge code={r.condition} /> },
  { key: "risk_probability", label: "Risk", align: "right", render: (r) => <RiskBadge p={r.risk_probability} /> },
  { key: "preventive_cost", label: "Cost", align: "right", render: (r) => money(r.preventive_cost) },
  { key: "expected_net_benefit", label: "Net benefit", align: "right", render: (r) => money(r.expected_net_benefit) },
  { key: "benefit_cost_ratio", label: "Benefit / cost", align: "right", render: (r) => (r.benefit_cost_ratio == null ? "—" : `${r.benefit_cost_ratio.toFixed(1)}×`) },
  { key: "reason", label: "Why", render: (r) => <span className="text-xs text-muted">{r.reason}</span> },
];

export default function InvestmentPlannerSection({ years, effectiveness, onSelectBridge }) {
  const [budget, setBudget] = useState(2_000_000);
  const [view, setView] = useState("selected");
  const debouncedBudget = useDebounced(budget, 350);
  const plan = useAsync(() => tpApi.optimize({ budget: debouncedBudget, years, effectiveness }), [debouncedBudget, years, effectiveness]);
  const p = plan.data;

  const lists = p && {
    selected: p.selected_bridges,
    deferred: p.deferred_bridges,
    excluded: p.excluded_bridges,
    mandatory: p.mandatory_bridges,
  };

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader title="Budget" description="The optimizer re-runs whenever the budget or assumptions change." />
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_14rem]">
          <Slider label="Available preventive budget" value={budget} onChange={setBudget} min={MIN} max={MAX} step={50_000} format={(v) => money(v)} />
          <Input
            label="Exact amount ($)"
            type="number"
            min={MIN}
            max={MAX}
            step="10000"
            value={budget}
            onChange={(e) => setBudget(Math.min(MAX, Math.max(MIN, Number(e.target.value) || MIN)))}
          />
        </CardBody>
      </Card>

      {plan.error && <LoadError error={plan.error} onRetry={plan.reload} />}
      {!p && plan.loading && <Loading />}
      {p && (
        <>
          <div className={`grid grid-cols-2 gap-3 md:grid-cols-4 ${plan.loading ? "opacity-60" : ""}`}>
            <StatCard label="Bridges funded" value={num(p.selected_bridges.length)} tone="primary" icon="bridge" />
            <StatCard label="Allocated" value={money(p.allocated_budget)} hint={`${pct(p.allocated_budget / p.budget)} of budget`} icon="layers" />
            <StatCard label="Remaining" value={money(p.remaining_budget)} icon="clock" />
            <StatCard label="Expected net benefit" value={money(p.total_expected_net_benefit)} tone="good" icon="dollar" />
          </div>
          <Card>
            <CardHeader
              title="Recommended investments"
              description={`Method: ${p.optimization_method}`}
              action={
                <Tabs
                  value={view}
                  onChange={setView}
                  options={[
                    { value: "selected", label: `Fund (${p.selected_bridges.length})` },
                    { value: "deferred", label: `Defer (${p.deferred_bridges.length})` },
                    { value: "excluded", label: `Excluded (${p.excluded_bridges.length})` },
                    { value: "mandatory", label: `Mandatory (${p.mandatory_bridges.length})` },
                  ]}
                />
              }
            />
            <CardBody className="flex flex-col gap-4">
              {view === "mandatory" && (
                <p className="text-sm text-muted">Safety and engineering items are not ranked by financial benefit and do not use the preventive budget.</p>
              )}
              <DataTable rows={lists[view]} rowKey={(r) => r.bridge_id} columns={columns(onSelectBridge)} />
              <List title="Assumptions" items={p.assumptions} />
            </CardBody>
          </Card>
        </>
      )}
    </div>
  );
}
