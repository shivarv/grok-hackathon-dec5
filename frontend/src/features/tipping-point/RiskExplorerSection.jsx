import { useMemo, useState } from "react";
import { Card, CardBody, CardHeader, DataTable, Input, Select, Slider } from "../../components/ui";
import { money, num, pct } from "../../lib/format.js";
import { BridgeLink, Location, ConditionBadge, RiskBadge } from "./shared.jsx";

const CONDITION_OPTIONS = [
  { value: "all", label: "All conditions" },
  { value: "G", label: "Good" },
  { value: "F", label: "Fair" },
  { value: "P", label: "Poor" },
];
const CLUSTER_OPTIONS = [
  { value: "all", label: "All regions" },
  { value: "Greater Boston", label: "Greater Boston" },
  { value: "Western MA", label: "Western MA" },
];

const COMPACT_COLUMNS = ["bridge_id", "town", "facility", "condition", "risk_probability", "expected_net_benefit"];

/** Searchable, filterable bridge list. Embedded in Cost of waiting as the bridge browser. */
export default function RiskExplorerSection({
  bridges,
  onSelectBridge,
  selectedKey,
  onClose,
  pageSize = 10,
  title = "Browse all bridges",
  compact = false, // fewer columns, for narrow containers
}) {
  const [condition, setCondition] = useState("all");
  const [cluster, setCluster] = useState("all");
  const [minRisk, setMinRisk] = useState(0);
  const [query, setQuery] = useState("");

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return bridges.filter(
      (b) =>
        (condition === "all" || b.condition === condition) &&
        (cluster === "all" || b.cluster === cluster) &&
        (minRisk === 0 || (b.risk_probability ?? -1) >= minRisk) &&
        (!q || [b.bridge_id, b.town, b.facility, b.feature].some((v) => v?.toLowerCase().includes(q))),
    );
  }, [bridges, condition, cluster, minRisk, query]);

  return (
    <Card>
      <CardHeader
        title={title}
        description={`${rows.length} of ${bridges.length} bridges. Click one to analyze it.`}
        action={
          onClose && (
            <button onClick={onClose} className="rounded-lg px-2.5 py-1 text-xs font-semibold text-primary hover:bg-primary-soft">
              Hide list ✕
            </button>
          )
        }
      />
      <CardBody className="flex flex-col gap-4">
        <div className={compact ? "grid grid-cols-1 gap-4 sm:grid-cols-2" : "grid grid-cols-1 gap-4 md:grid-cols-4"}>
          <Input label="Search" placeholder="Town, road, bridge ID…" value={query} onChange={(e) => setQuery(e.target.value)} />
          <Select label="Condition" options={CONDITION_OPTIONS} value={condition} onChange={setCondition} />
          <Select label="Region" options={CLUSTER_OPTIONS} value={cluster} onChange={setCluster} />
          <Slider label="Minimum risk" value={minRisk} onChange={setMinRisk} min={0} max={0.9} step={0.05} format={(v) => pct(v)} />
        </div>
        <DataTable
          rows={rows}
          rowKey={(r) => r.bridge_id}
          onRowClick={(r) => onSelectBridge(r.bridge_id)}
          initialSort={{ key: "risk_probability", dir: "desc" }}
          pageSize={pageSize}
          selectedKey={selectedKey}
          columns={(compact ? (cols) => cols.filter((c) => COMPACT_COLUMNS.includes(c.key)) : (cols) => cols)([
            { key: "bridge_id", label: "Bridge", render: (r) => <BridgeLink id={r.bridge_id} onOpen={onSelectBridge} /> },
            { key: "town", label: "Location", render: (r) => <Location town={r.town} /> },
            { key: "facility", label: "Carries", className: "max-w-48 truncate" },
            { key: "condition", label: "Condition", render: (r) => <ConditionBadge code={r.condition} /> },
            { key: "risk_probability", label: "Risk", align: "right", render: (r) => (r.mandatory && r.condition === "P" ? <span className="text-xs text-poor">Review</span> : <RiskBadge p={r.risk_probability} />) },
            { key: "preventive_cost", label: "Preventive", align: "right", render: (r) => money(r.preventive_cost) },
            { key: "expected_waiting_cost", label: "Cost of waiting", align: "right", render: (r) => money(r.expected_waiting_cost) },
            { key: "expected_net_benefit", label: "Net benefit", align: "right", render: (r) => <span className={(r.expected_net_benefit ?? 0) < 0 ? "text-danger" : ""}>{money(r.expected_net_benefit)}</span> },
            { key: "traffic_detour_exposure", label: "Detour exposure", align: "right", render: (r) => num(r.traffic_detour_exposure) },
          ])}
        />
        {!compact && <p className="text-xs text-muted">Detour exposure = average daily traffic × detour km: a disruption indicator, not a measured closure cost.</p>}
      </CardBody>
    </Card>
  );
}
