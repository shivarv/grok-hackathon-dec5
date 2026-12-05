import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import BarCompare from "../../components/charts/BarCompare.jsx";
import LineChart from "../../components/charts/LineChart.jsx";
import { Alert, Card, CardBody, CardHeader, Checkbox, DataTable, Input, Select, Slider, StatCard } from "../../components/ui";
import { useAsync, useDebounced } from "../../hooks/useAsync.js";
import { money, num, pct } from "../../lib/format.js";
import AuditControls from "./AuditControls.jsx";
import { ConditionBadge, List, LoadError, Loading, MockNotice, shortId } from "./shared.jsx";

const toNumberOrUndefined = (v) => (v === "" || v === null ? undefined : Number(v));

export default function CostOfWaitingSection({ bridges, bridgeId, onSelectBridge, years, effectiveness }) {
  const [localYears, setLocalYears] = useState(years);
  const [localEff, setLocalEff] = useState(effectiveness);
  const [useElementData, setUseElementData] = useState(true);
  const [share, setShare] = useState(0.1);
  const [preventive, setPreventive] = useState("");
  const [rehab, setRehab] = useState("");

  const params = useDebounced({
    years: localYears,
    effectiveness: localEff,
    treatment_share: useElementData ? undefined : share,
    preventive_cost: toNumberOrUndefined(preventive),
    rehabilitation_cost: toNumberOrUndefined(rehab),
  });

  const bridge = bridges.find((b) => b.bridge_id === bridgeId);
  // Poor / scour-critical bridges have no fair->poor risk to price: show a review summary instead.
  const reviewOnly = Boolean(bridge && bridge.risk_probability === null);
  const cost = useAsync(
    () => (bridgeId && !reviewOnly ? tpApi.cost(bridgeId, params) : Promise.resolve(null)),
    [bridgeId, reviewOnly, JSON.stringify(params)],
  );
  const history = useAsync(() => (bridgeId ? tpApi.history(bridgeId) : Promise.resolve([])), [bridgeId]);

  const options = [...bridges]
    .sort((a, b) => (b.risk_probability ?? -1) - (a.risk_probability ?? -1))
    .map((b) => ({
      value: b.bridge_id,
      label: `${shortId(b.bridge_id)} · ${b.town} · ${b.facility} (${b.risk_probability === null ? "engineering review" : pct(b.risk_probability)})`,
    }));
  const r = cost.data;
  const net = r?.expected_net_benefit;

  const historyCard = (
    <Card>
      <CardHeader title="Condition rating history (NBI)" description="Real inspection ratings, 0-9 scale. 4 or below is Poor." />
      <CardBody>
        {history.loading ? (
          <Loading />
        ) : (
          <LineChart
            data={history.data || []}
            xKey="year"
            yMin={0}
            yMax={9}
            tickStep={1}
          area={false}
            series={[
              { key: "deck", label: "Deck", color: "var(--color-primary)" },
              { key: "superstructure", label: "Superstructure", color: "var(--color-fair)" },
              { key: "substructure", label: "Substructure", color: "var(--color-good)" },
              { key: "culvert", label: "Culvert", color: "var(--color-muted)" },
            ]}
          />
        )}
      </CardBody>
    </Card>
  );

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[22rem_1fr]">
      {/* Controls */}
      <Card className="h-fit">
        <CardHeader title="What-if controls" />
        <CardBody className="flex flex-col gap-5">
          <Select label="Bridge" options={[{ value: "", label: "Select a bridge…" }, ...options]} value={bridgeId || ""} onChange={onSelectBridge} />
          <Slider label="Prediction horizon" value={localYears} onChange={setLocalYears} min={1} max={10} format={(v) => `${v} ${v === 1 ? "yr" : "yrs"}`} />
          <Slider label="Preventive effectiveness (E)" value={localEff} onChange={setLocalEff} min={0} max={1} step={0.05} format={(v) => pct(v)} hint="Assumption: share of rehab risk avoided by acting now." />
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={useElementData} onChange={(e) => setUseElementData(e.target.checked)} />
            Use inspection element data for patch area
          </label>
          {!useElementData && (
            <Slider label="Deck area to patch" value={share} onChange={setShare} min={0} max={0.5} step={0.01} format={(v) => pct(v)} hint="User assumption" />
          )}
          <Input label="Override preventive cost ($)" type="number" min="0" placeholder="Priced from bids" value={preventive} onChange={(e) => setPreventive(e.target.value)} />
          <Input label="Override rehabilitation cost ($)" type="number" min="0" placeholder="NBI Item 94 estimate" value={rehab} onChange={(e) => setRehab(e.target.value)} />
        </CardBody>
      </Card>

      {/* Results */}
      <div className="flex min-w-0 flex-col gap-6">
        {!bridgeId && <Card><CardBody className="py-12 text-center text-muted">Pick a bridge to see the cost of doing nothing.</CardBody></Card>}
        {reviewOnly && (
          <>
            <Card>
              <CardHeader
                title={`${shortId(bridge.bridge_id)} · ${bridge.town}`}
                description={`${bridge.facility} over ${bridge.feature} · built ${bridge.year_built}`}
                action={<ConditionBadge code={bridge.condition} />}
              />
              <CardBody className="flex flex-col gap-5">
                <Alert variant="danger" title="Routed to engineering review">
                  {bridge.mandatory_reason}. Preventive cost-of-waiting analysis does not apply, and the budget optimizer never trades this bridge off for money.
                </Alert>
                <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                  <StatCard label="Average daily traffic" value={num(bridge.adt)} tone="primary" />
                  <StatCard label="Detour exposure" value={num(bridge.traffic_detour_exposure)} hint="Traffic × detour km" tone="poor" />
                  <StatCard label="Year built" value={bridge.year_built ?? "—"} />
                </div>
              </CardBody>
            </Card>
            {historyCard}
          </>
        )}
        {bridgeId && cost.error && <LoadError error={cost.error} onRetry={cost.reload} />}
        {bridgeId && !r && cost.loading && <Loading />}
        {bridgeId && !reviewOnly && r && (
          <>
            <Card>
              <CardHeader
                title={`${shortId(r.bridge_id)} · ${bridge?.town ?? ""}`}
                description={bridge ? `${bridge.facility} over ${bridge.feature} · built ${bridge.year_built}` : undefined}
                action={bridge && <ConditionBadge code={bridge.condition} />}
              />
              <CardBody className="flex flex-col gap-5">
                {r.risk_is_mock && <MockNotice what="deterioration probability comes from a placeholder heuristic until Person 2's model is connected." />}
                <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
                  <StatCard label={`P(poor) ${r.horizon_years} yrs`} value={pct(r.risk_probability)} tone="primary" />
                  <StatCard label="Act now" value={money(r.expected_acting_cost)} hint={`incl. ${money(r.preventive_cost)} work`} />
                  <StatCard label="Wait" value={money(r.expected_waiting_cost)} tone="poor" />
                  <StatCard label="Net benefit" value={money(net)} tone={net > 0 ? "good" : "poor"} />
                  <StatCard label="Break-even E" value={pct(r.break_even_effectiveness, 1)} hint={`assumed ${pct(r.assumed_effectiveness)}`} />
                </div>
                <BarCompare
                  bars={[
                    { label: "Expected cost of acting now", value: r.expected_acting_cost, display: money(r.expected_acting_cost, { compact: false }), tone: "primary" },
                    { label: "Expected cost of waiting", value: r.expected_waiting_cost, display: money(r.expected_waiting_cost, { compact: false }), tone: "poor" },
                  ]}
                />
                <List title="Warnings" items={r.warnings} tone="fair" />
              </CardBody>
            </Card>

            <Card>
              <CardHeader title="Preventive package priced from 2026 MassDOT bids" description={`Major rehabilitation reference: ${money(r.rehabilitation_cost, { compact: false })}`} />
              <CardBody className="flex flex-col gap-4">
                <DataTable
                  rows={r.treatment_lines}
                  rowKey={(l) => l.item}
                  maxHeight="none"
                  empty="Preventive cost set manually or not priceable"
                  columns={[
                    { key: "item", label: "Item" },
                    { key: "quantity", label: "Qty", align: "right", render: (l) => `${l.quantity.toLocaleString()} ${l.unit}` },
                    { key: "unit_price", label: "Median low bid", align: "right", render: (l) => `$${l.unit_price.toLocaleString()}/${l.unit}` },
                    { key: "cost", label: "Cost", align: "right", render: (l) => money(l.cost, { compact: false }) },
                    { key: "bid_items", label: "Bid items (project)", render: (l) => <span className="text-xs text-muted">{l.bid_items.join(", ")}</span> },
                  ]}
                />
                <List title="Assumptions" items={r.assumptions} />
              </CardBody>
            </Card>

            {historyCard}

            <Card>
              <CardHeader title="Human review" description="Every recommendation needs an engineer's sign-off. Actions are written to the audit log." />
              <CardBody>
                <AuditControls
                  key={r.bridge_id}
                  bridgeId={r.bridge_id}
                  recommendation={net > 0 ? "Fund preventive maintenance" : "Do not fund (negative net benefit)"}
                  assumptions={r.assumptions}
                />
              </CardBody>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
