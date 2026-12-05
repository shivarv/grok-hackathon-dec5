import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import BarCompare from "../../components/charts/BarCompare.jsx";
import LineChart from "../../components/charts/LineChart.jsx";
import { Alert, Button, Card, CardBody, CardHeader, Checkbox, DataTable, Icon, Input, Select, Slider, StatCard } from "../../components/ui";
import { useAsync, useDebounced } from "../../hooks/useAsync.js";
import { money, num, pct } from "../../lib/format.js";
import AuditControls from "./AuditControls.jsx";
import RiskExplorerSection from "./RiskExplorerSection.jsx";
import { BridgeHeader, ConditionBadge, List, LoadError, Loading, MockNotice, shortId } from "./shared.jsx";

const toNumberOrUndefined = (v) => (v === "" || v === null ? undefined : Number(v));

/** Original (model) vs what-if values, shown whenever an assumption is changed. */
function WhatIfComparison({ base, current, onReset }) {
  const rows = [
    ["P(poor)", base.risk_probability, current.risk_probability, (v) => pct(v)],
    ["Act now", base.expected_acting_cost, current.expected_acting_cost, (v) => money(v)],
    ["Wait", base.expected_waiting_cost, current.expected_waiting_cost, (v) => money(v)],
    ["Net benefit", base.expected_net_benefit, current.expected_net_benefit, (v) => money(v)],
    ["Break-even E", base.break_even_effectiveness, current.break_even_effectiveness, (v) => pct(v, 1)],
  ];
  return (
    <div className="rounded-xl border border-indigo-200 bg-gradient-to-br from-indigo-50/70 via-white to-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Icon name="layers" className="h-4 w-4 text-primary" /> What-if vs original
        </p>
        <Button size="sm" variant="secondary" onClick={onReset}>
          Reset to original
        </Button>
      </div>
      <div className="grid grid-cols-[auto_1fr_1fr] gap-x-6 gap-y-1.5 text-sm">
        <span />
        <span className="text-right text-[11px] font-semibold uppercase tracking-wider text-muted">Original</span>
        <span className="text-right text-[11px] font-semibold uppercase tracking-wider text-primary">What-if</span>
        {rows.map(([label, a, b, fmt]) => (
          <div key={label} className="contents">
            <span className="text-muted">{label}</span>
            <span className="text-right tabular-nums text-slate-500">{fmt(a)}</span>
            <span className={`text-right font-semibold tabular-nums ${a !== b ? "text-primary" : "text-foreground"}`}>{fmt(b)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function CostOfWaitingSection({ bridges, bridgeId, onSelectBridge, recent = [], years, effectiveness }) {
  const [browseOpen, setBrowseOpen] = useState(!bridgeId);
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

  // Any assumption changed from the dashboard defaults? Then also fetch the original numbers.
  const modified = localYears !== years || localEff !== effectiveness || !useElementData || preventive !== "" || rehab !== "";
  const baseline = useAsync(
    () => (bridgeId && !reviewOnly && modified ? tpApi.cost(bridgeId, { years, effectiveness }) : Promise.resolve(null)),
    [bridgeId, reviewOnly, modified, years, effectiveness],
  );
  const resetAssumptions = () => {
    setLocalYears(years);
    setLocalEff(effectiveness);
    setUseElementData(true);
    setShare(0.1);
    setPreventive("");
    setRehab("");
  };
  const choose = (id) => {
    onSelectBridge(id);
    if (id) setBrowseOpen(false);
  };
  const recentOthers = recent.filter((id) => id !== bridgeId).slice(0, 5);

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
    <div className="flex flex-col gap-6">
    {browseOpen && bridgeId && <RiskExplorerSection bridges={bridges} onSelectBridge={choose} selectedKey={bridgeId} onClose={bridgeId ? () => setBrowseOpen(false) : undefined} />}
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[22rem_1fr]">
      {/* Controls */}
      <Card className="h-fit">
        <CardHeader title="What-if controls" />
        <CardBody className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Select label="Bridge" options={[{ value: "", label: "Select a bridge…" }, ...options]} value={bridgeId || ""} onChange={choose} />
            {bridgeId && (
            <button
              onClick={() => setBrowseOpen((o) => !o)}
              className="inline-flex items-center gap-1.5 self-start rounded-lg px-1 text-xs font-semibold text-primary hover:underline"
            >
              <Icon name="layers" className="h-3.5 w-3.5" />
              {browseOpen && bridgeId ? "Hide bridge list" : "Browse all bridges"}
            </button>
            )}
            {recentOthers.length > 0 && (
              <div className="mt-1">
                <p className="mb-1.5 flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-muted">
                  <Icon name="clock" className="h-3.5 w-3.5" /> Recently viewed
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {recentOthers.map((id) => {
                    const b = bridges.find((x) => x.bridge_id === id);
                    return (
                      <button
                        key={id}
                        onClick={() => choose(id)}
                        title={b ? `${b.town} · ${b.facility}` : id}
                        className="inline-flex items-center gap-1 rounded-full border border-blue-100 bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700 transition hover:border-blue-300 hover:bg-blue-100"
                      >
                        <Icon name="bridge" className="h-3.5 w-3.5" strokeWidth={1.8} />
                        {shortId(id)}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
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
        {!bridgeId && (
          <RiskExplorerSection bridges={bridges} onSelectBridge={choose} title="Pick a bridge to see the cost of doing nothing" compact />
        )}
        {reviewOnly && (
          <>
            <Card>
              <BridgeHeader bridge={bridge} />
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
              <BridgeHeader bridge={bridge} />
              <CardBody className="flex flex-col gap-5">
                {r.risk_is_mock && <MockNotice what="deterioration probability comes from a placeholder heuristic until Person 2's model is connected." />}
                <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
                  <StatCard label={`P(poor) ${r.horizon_years} yrs`} value={pct(r.risk_probability)} tone="primary" />
                  <StatCard label="Act now" value={money(r.expected_acting_cost)} hint={`incl. ${money(r.preventive_cost)} work`} />
                  <StatCard
                    label="Wait"
                    value={money(r.expected_waiting_cost)}
                    tone="poor"
                    hint={`${pct(r.risk_probability)} × ${money(r.rehabilitation_cost)}`}
                  />
                  <StatCard
                    label="Net benefit"
                    value={money(net)}
                    tone={net > 0 ? "good" : "poor"}
                    hint="= Wait − Act now"
                  />
                  <StatCard label="Break-even E" value={pct(r.break_even_effectiveness, 1)} hint={`assumed ${pct(r.assumed_effectiveness)}`} />
                </div>
                {modified && baseline.data && <WhatIfComparison base={baseline.data} current={r} onReset={resetAssumptions} />}
                <BarCompare
                  bars={[
                    { label: "Expected cost of acting now", value: r.expected_acting_cost, display: money(r.expected_acting_cost, { compact: false }), tone: "primary" },
                    { label: "Expected cost of waiting", value: r.expected_waiting_cost, display: money(r.expected_waiting_cost, { compact: false }), tone: "poor" },
                  ]}
                />
                <List title="Warnings" items={r.warnings} tone="fair" />
              </CardBody>
            </Card>

            {r.prediction && !r.prediction.error && (
              <Card>
                <CardHeader
                  title="Why this risk: model evidence"
                  description={r.prediction.explanation || `Model: ${r.risk_model}`}
                />
                <CardBody className="flex flex-col gap-4">
                  {Array.isArray(r.prediction.risk_interval_90) && (
                    <p className="text-sm text-muted">
                      90% interval {pct(r.prediction.risk_interval_90[0])}–{pct(r.prediction.risk_interval_90[1])} · state from the{" "}
                      {r.prediction.observation_year} NBI record · trained on {num(r.prediction.training_observations)} bridge-year transitions
                    </p>
                  )}
                  {Array.isArray(r.prediction.risk_factors) && <List title="Risk factors used by the model" items={r.prediction.risk_factors} />}
                  {Array.isArray(r.prediction.evidence) && <List title="Supporting inspection evidence" items={r.prediction.evidence} />}
                  {Array.isArray(r.prediction.context) && <List title="Context (not model inputs)" items={r.prediction.context} />}
                  {Array.isArray(r.prediction.source_records) && (
                    <List
                      title="Source records"
                      items={r.prediction.source_records.map(
                        (src) => `${src.dataset}${src.years?.length ? `: NBI ${src.years[0]}–${src.years[src.years.length - 1]} (${src.years.length} rated years)` : ""}${src.note ? ` · ${src.note}` : ""}`,
                      )}
                    />
                  )}
                </CardBody>
              </Card>
            )}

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
    </div>
  );
}
