import { useMemo, useState } from "react";
import { tpApi } from "../../../api/tippingPointApi.js";
import { Card, CardBody, Slider, Tabs } from "../../../components/ui";
import { useAsync, useDebounced } from "../../../hooks/useAsync.js";
import { money } from "../../../lib/format.js";
import { List, LoadError, Loading } from "../shared.jsx";
import BridgeMap from "./BridgeMap.jsx";
import BridgeMiniReport from "./BridgeMiniReport.jsx";
import ImpactCounter from "./ImpactCounter.jsx";
import MapLegend from "./MapLegend.jsx";
import { faceFor } from "./faces.js";

const SCENARIOS = [
  { value: "nothing", label: "Do nothing" },
  { value: "act", label: "Act now with budget" },
];
const REGIONS = [
  { value: "all", label: "All bridges" },
  { value: "Greater Boston", label: "Greater Boston" },
  { value: "Western MA", label: "Western MA" },
];

/** End-user view: every bridge as a face, over time, do nothing vs act now. */
export default function BridgeMapSection({ effectiveness, onOpenBridge }) {
  const [scenario, setScenario] = useState("act");
  const [budget, setBudget] = useState(2_000_000);
  const [year, setYear] = useState(5);
  const [region, setRegion] = useState("all");
  const [selectedId, setSelectedId] = useState(null);
  const debouncedBudget = useDebounced(budget, 400);

  const map = useAsync(() => tpApi.map({ budget: debouncedBudget, effectiveness }), [debouncedBudget, effectiveness]);
  const d = map.data;
  const actNow = scenario === "act";
  const probKey = actNow ? "p_act_now" : "p_do_nothing";

  const focus = useMemo(() => (d ? d.bridges.filter((b) => region === "all" || b.cluster === region) : []), [d, region]);
  const counts = useMemo(() => {
    const c = { green: 0, amber: 0, red: 0 };
    d?.bridges.forEach((b) => (c[faceFor(b[probKey][year], d.thresholds)] += 1));
    return c;
  }, [d, probKey, year]);

  if (map.error) return <LoadError error={map.error} onRetry={map.reload} />;
  if (!d) return <Loading />;
  const selected = d.bridges.find((b) => b.bridge_id === selectedId);

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardBody className="grid grid-cols-1 items-end gap-5 lg:grid-cols-[auto_1fr_1fr]">
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-foreground">Scenario</span>
            <Tabs options={SCENARIOS} value={scenario} onChange={setScenario} />
          </div>
          <div className={actNow ? "" : "pointer-events-none opacity-40"}>
            <Slider label="Preventive budget" value={budget} onChange={setBudget} min={100_000} max={10_000_000} step={100_000} format={(v) => money(v)} />
          </div>
          <Slider label="Years ahead" value={year} onChange={setYear} min={0} max={d.max_years} format={(v) => (v === 0 ? "Today" : `${v} ${v === 1 ? "yr" : "yrs"}`)} />
        </CardBody>
      </Card>

      <div className={map.loading ? "opacity-70 transition-opacity" : ""}>
        <ImpactCounter
          row={d.timeline[year]}
          year={year}
          actNow={actNow}
          budget={d.budget}
          fundedCount={d.funded_count}
          netBenefit={d.total_expected_net_benefit}
          planYears={d.plan_years}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_22rem]">
        <Card className="overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 px-4 py-3">
            <Tabs options={REGIONS} value={region} onChange={setRegion} />
            <span className="text-xs text-muted">Scroll to zoom · click a face for its report</span>
          </div>
          <div className="p-3">
            <BridgeMap
              bridges={d.bridges}
              focus={focus}
              probKey={probKey}
              year={year}
              thresholds={d.thresholds}
              showFunded={actNow}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          </div>
          <div className="border-t border-border/70 px-4 py-3">
            <MapLegend counts={counts} thresholds={d.thresholds} showFunded={actNow} />
          </div>
        </Card>
        <BridgeMiniReport bridge={selected} year={year} actNow={actNow} thresholds={d.thresholds} onOpen={onOpenBridge} />
      </div>

      <List title="How to read this map" items={d.assumptions} />
    </div>
  );
}
