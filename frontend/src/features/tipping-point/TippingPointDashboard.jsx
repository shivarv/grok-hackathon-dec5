import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import { Select, Slider, Tabs } from "../../components/ui";
import { useAsync, useDebounced } from "../../hooks/useAsync.js";
import { pct } from "../../lib/format.js";
import AssistantPanel from "./AssistantPanel.jsx";
import BacktestSection from "./BacktestSection.jsx";
import CostOfWaitingSection from "./CostOfWaitingSection.jsx";
import InvestmentPlannerSection from "./InvestmentPlannerSection.jsx";
import BridgeMapSection from "./map/BridgeMapSection.jsx";
import OverviewSection from "./OverviewSection.jsx";
import { LoadError, Loading, MockNotice } from "./shared.jsx";

const SECTIONS = [
  { value: "overview", label: "Overview" },
  { value: "map", label: "Bridge map" },
  { value: "cost", label: "Cost of waiting" },
  { value: "planner", label: "Investment planner" },
  { value: "backtest", label: "Backtesting" },
  { value: "assistant", label: "Grok assistant" },
];

const HORIZONS = [1, 2, 3, 5, 7, 10].map((y) => ({ value: String(y), label: `${y} ${y === 1 ? "year" : "years"}` }));

export default function TippingPointDashboard() {
  const [section, setSection] = useState("overview");
  const [years, setYears] = useState(5);
  const [effectiveness, setEffectiveness] = useState(0.5);
  const [bridgeId, setBridgeId] = useState(null);
  const [recent, setRecent] = useState([]); // most recently analyzed bridges, newest first
  const eff = useDebounced(effectiveness);

  const data = useAsync(() => Promise.all([tpApi.summary(years, eff), tpApi.bridges(years, eff)]), [years, eff]);
  const [summary, bridges] = data.data || [];

  const selectBridge = (id) => {
    setBridgeId(id || null);
    if (id) setRecent((r) => [id, ...r.filter((x) => x !== id)].slice(0, 6));
  };
  const openBridge = (id) => {
    selectBridge(id);
    setSection("cost");
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="overflow-x-auto">
          <Tabs options={SECTIONS} value={section} onChange={setSection} />
        </div>
        <div className="grid grid-cols-2 gap-4 lg:w-[28rem]">
          <Select label="Horizon" options={HORIZONS} value={String(years)} onChange={(v) => setYears(Number(v))} />
          <Slider label="Effectiveness" value={effectiveness} onChange={setEffectiveness} min={0} max={1} step={0.05} format={(v) => pct(v)} />
        </div>
      </div>

      {summary?.risk_is_mock && <MockNotice what={`risk probabilities from "${summary.risk_model}". Costs use real 2026 MassDOT bids and NBI data.`} />}
      {data.error && <LoadError error={data.error} onRetry={data.reload} />}
      {!data.data && data.loading && <Loading />}

      {summary && bridges && (
        <div key={section} className={`animate-section ${data.loading ? "opacity-60 transition-opacity" : ""}`}>
          {section === "overview" && <OverviewSection summary={summary} bridges={bridges} onSelectBridge={openBridge} />}
          {section === "cost" && (
            <CostOfWaitingSection key={`${years}-${eff}`} bridges={bridges} bridgeId={bridgeId} onSelectBridge={selectBridge} recent={recent} years={years} effectiveness={eff} />
          )}
          {section === "map" && <BridgeMapSection effectiveness={eff} onOpenBridge={openBridge} />}
          {section === "planner" && <InvestmentPlannerSection years={years} effectiveness={eff} onSelectBridge={openBridge} />}
          {section === "backtest" && <BacktestSection />}
          {section === "assistant" && <AssistantPanel />}
        </div>
      )}
    </div>
  );
}
