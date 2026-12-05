import { useEffect, useMemo, useState } from "react";
import { tpApi } from "../../../api/tippingPointApi.js";
import { Button, Card, CardBody, CardHeader, Icon, Slider, Tabs } from "../../../components/ui";
import { useAsync, useDebounced } from "../../../hooks/useAsync.js";
import { money } from "../../../lib/format.js";
import { List, LoadError, Loading } from "../shared.jsx";
import BridgeMap from "./BridgeMap.jsx";
import BridgeMiniReport from "./BridgeMiniReport.jsx";
import ImpactCounter from "./ImpactCounter.jsx";
import MapLegend from "./MapLegend.jsx";
import YearTimeline, { YearTimelineKey } from "./YearTimeline.jsx";
import { faceFor, yearlyChanges } from "./faces.js";

const STEP_MS = 900; // one year per step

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
  const [target, setTarget] = useState(5); // year chosen on the slider
  const [shown, setShown] = useState(5); // year on screen
  const [playing, setPlaying] = useState(false); // Start steps `shown` from today up to `target`
  const [region, setRegion] = useState("all");
  const [selectedId, setSelectedId] = useState(null);
  const debouncedBudget = useDebounced(budget, 400);

  const map = useAsync(() => tpApi.map({ budget: debouncedBudget, effectiveness }), [debouncedBudget, effectiveness]);
  const d = map.data;
  const actNow = scenario === "act";
  const probKey = actNow ? "p_act_now" : "p_do_nothing";

  const focus = useMemo(() => (d ? d.bridges.filter((b) => region === "all" || b.cluster === region) : []), [d, region]);
  const year = shown;
  const counts = useMemo(() => {
    const c = { green: 0, amber: 0, red: 0 };
    d?.bridges.forEach((b) => (c[faceFor(b[probKey][year], d.thresholds)] += 1));
    return c;
  }, [d, probKey, year]);
  const changes = useMemo(() => (d ? yearlyChanges(d.bridges, probKey, d.thresholds, d.max_years) : []), [d, probKey]);
  // Bridges whose face changed when stepping into the shown year (they pulse on the map).
  const changed = useMemo(() => {
    if (!d || year === 0) return new Set();
    return new Set(
      d.bridges
        .filter((b) => faceFor(b[probKey][year], d.thresholds) !== faceFor(b[probKey][year - 1], d.thresholds))
        .map((b) => b.bridge_id),
    );
  }, [d, probKey, year]);

  // Playback: while playing, advance one year per step until the target is reached.
  useEffect(() => {
    if (!playing) return undefined;
    if (shown >= target) {
      setPlaying(false);
      return undefined;
    }
    const t = setTimeout(() => setShown((y) => y + 1), STEP_MS);
    return () => clearTimeout(t);
  }, [playing, shown, target]);

  const jumpTo = (y) => {
    setPlaying(false);
    setTarget(y);
    setShown(y);
  };
  const start = () => {
    setShown(0);
    setPlaying(true);
  };
  const paused = !playing && shown < target;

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
          <div className="flex flex-col gap-2">
            <Slider label="Years ahead" value={target} onChange={jumpTo} min={0} max={d.max_years} format={(v) => (v === 0 ? "Today" : `${v} ${v === 1 ? "yr" : "yrs"}`)} />
            <div className="flex flex-wrap items-center gap-2">
              {playing ? (
                <Button size="sm" onClick={() => setPlaying(false)}>
                  <Icon name="pause" className="h-4 w-4" /> Pause
                </Button>
              ) : paused ? (
                <Button size="sm" onClick={() => setPlaying(true)}>
                  <Icon name="play" className="h-4 w-4" /> Resume
                </Button>
              ) : (
                <Button size="sm" onClick={start} disabled={target === 0}>
                  <Icon name="play" className="h-4 w-4" /> Start {target > 0 && `(today → ${target} ${target === 1 ? "yr" : "yrs"})`}
                </Button>
              )}
              {(playing || paused) && (
                <>
                  <Button size="sm" variant="secondary" onClick={start}>
                    <Icon name="replay" className="h-4 w-4" /> Restart
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => jumpTo(target)}>
                    <Icon name="skip" className="h-4 w-4" /> Skip
                  </Button>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-primary-soft px-2.5 py-1 text-xs font-semibold text-primary">
                    {playing && <Icon name="play" className="h-3 w-3 animate-pulse" />} Year {shown} of {target}
                  </span>
                </>
              )}
            </div>
          </div>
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
              changed={changed}
              actNow={actNow}
              onOpen={onOpenBridge}
            />
          </div>
          <div className="border-t border-border/70 px-4 py-3">
            <MapLegend counts={counts} thresholds={d.thresholds} showFunded={actNow} />
          </div>
        </Card>
        <BridgeMiniReport bridge={selected} year={year} actNow={actNow} thresholds={d.thresholds} onOpen={onOpenBridge} />
      </div>

      <Card>
        <CardHeader
          title="Year by year"
          description={actNow ? "How faces change each year with the plan. Click a year to jump there." : "How faces change each year if we do nothing. Click a year to jump there."}
          action={<YearTimelineKey actNow={actNow} />}
        />
        <CardBody>
          <YearTimeline changes={changes} shown={shown} target={target} actNow={actNow} onPick={jumpTo} />
        </CardBody>
      </Card>

      <List title="How to read this map" items={d.assumptions} />
    </div>
  );
}
