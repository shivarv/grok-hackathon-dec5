import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import LineChart from "../../components/charts/LineChart.jsx";
import { Badge, Card, CardBody, CardHeader, DataTable, Select, Slider, StatCard } from "../../components/ui";
import { useAsync, useDebounced } from "../../hooks/useAsync.js";
import { num, pct } from "../../lib/format.js";
import { List, LoadError, Loading, MockNotice, shortId } from "./shared.jsx";

const METHOD_LABELS = {
  model: "Model",
  worst_rating_first: "Baseline: worst rating first",
  oldest_first: "Baseline: oldest first",
  markov_rating_only: "Comparison: lowest-rating Markov chain",
  logistic_regression: "Comparison: logistic regression",
};

/**
 * Accepts Person 2's run_backtest() contract (model_metrics, baselines, bridge_results, warnings)
 * and the older mock shape (methods, actual_events, top_predictions, limitations).
 */
function normalizeBacktest(d) {
  if (!d || d.methods) return d;
  const row = (m) => ({ precision_at_k: m.precision_at_k, recall_at_k: m.recall_at_k, correct: m.hits_at_k, flagged: m.k });
  const methods = { [METHOD_LABELS.model]: row(d.model_metrics) };
  for (const [key, m] of Object.entries(d.baselines || {})) {
    if (m && typeof m === "object") methods[METHOD_LABELS[key] || key] = row(m);
  }
  const top = (d.bridge_results || [])
    .filter((r) => r.selected_by_model)
    .map((r) => ({
      bridge_id: r.bridge_id,
      predicted_probability: r.predicted_probability,
      min_rating_at_cutoff: r.rating_at_cutoff,
      age_at_cutoff: r.age_at_cutoff,
      became_poor: r.actual_outcome === 1,
      year_became_poor: r.first_poor_year,
      series: r.historical_condition_series,
    }));
  return {
    ...d,
    methods,
    actual_events: d.actual_deterioration_events,
    model_brier_score: d.model_metrics?.brier_score != null ? Number(d.model_metrics.brier_score.toFixed(3)) : null,
    top_predictions: top,
    limitations: d.warnings,
  };
}

const CUTOFFS = [2005, 2010, 2013, 2015, 2018, 2020].map((y) => ({ value: String(y), label: `Prediction date: ${y}` }));
const END_YEAR = 2025;

/** Historical time machine: Person 2's run_backtest(cutoff_year, end_year, top_k). */
export default function BacktestSection() {
  const [cutoff, setCutoff] = useState(2015);
  const [topK, setTopK] = useState(20);
  const k = useDebounced(topK);
  const bt = useAsync(() => tpApi.backtest({ cutoffYear: cutoff, endYear: END_YEAR, topK: k }), [cutoff, k]);
  const trend = useAsync(() => tpApi.trend(), []);
  const d = normalizeBacktest(bt.data);
  const [trajectoryId, setTrajectoryId] = useState(null);
  const picks = d?.top_predictions || [];
  const pick = picks.find((r) => r.bridge_id === trajectoryId) || picks[0];
  const trajectory = (pick?.series || []).filter((pt) => pt.overall_rating !== null);

  const methods = d ? Object.entries(d.methods || {}).map(([name, m]) => ({ name, ...m })) : [];
  const excluded = d?.excluded_bridges;
  const excludedTotal = excluded && typeof excluded === "object" ? Object.values(excluded).reduce((a, b) => a + b, 0) : excluded;

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader title="Historical time machine" description={`Rank Fair bridges using only data available at the prediction date, then reveal what happened by ${END_YEAR}.`} />
        <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Select options={CUTOFFS} value={String(cutoff)} onChange={(v) => setCutoff(Number(v))} aria-label="Prediction date" />
          <Slider label="Bridges flagged (K)" value={topK} onChange={setTopK} min={5} max={50} step={5} />
        </CardBody>
      </Card>

      {bt.error && <LoadError error={bt.error} onRetry={bt.reload} />}
      {!d && bt.loading && <Loading />}
      {d && (
        <div className={`flex flex-col gap-6 ${bt.loading ? "opacity-60" : ""}`}>
          {d.is_mock && <MockNotice what="model ranking is a placeholder heuristic until Person 2's Markov model is connected. Outcomes and baselines use the real NBI rating history." />}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="Evaluated bridges" value={num(d.evaluated_bridges)} hint={`Fair in ${d.cutoff_year}; trained on data to ${d.cutoff_year}, horizon ${d.end_year - d.cutoff_year} yrs`} icon="bridge" />
            <StatCard label="Excluded" value={num(excludedTotal)} hint="No record, not Fair, or no follow-up" icon="layers" />
            <StatCard label="Actually became Poor" value={num(d.actual_events)} tone="poor" hint={`${d.cutoff_year + 1}–${d.end_year}`} icon="alert" />
            <StatCard label="Model Brier score" value={d.model_brier_score ?? "—"} hint="Lower is better" tone="primary" icon="activity" />
          </div>

          <Card>
            <CardHeader title={`Model vs baselines, top ${d.top_k}`} description={`Model: ${d.model}`} />
            <CardBody>
              <DataTable
                rows={methods}
                rowKey={(m) => m.name}
                maxHeight="none"
                columns={[
                  { key: "name", label: "Method", render: (m) => <span className="font-medium">{m.name}</span> },
                  { key: "correct", label: "Correct", align: "right", render: (m) => `${m.correct} / ${m.flagged}` },
                  { key: "precision_at_k", label: "Precision@K", align: "right", render: (m) => pct(m.precision_at_k) },
                  { key: "recall_at_k", label: "Recall@K", align: "right", render: (m) => pct(m.recall_at_k) },
                ]}
              />
            </CardBody>
          </Card>

          {d.top_predictions?.length > 0 && (
            <Card>
              <CardHeader title={`What the model flagged in ${d.cutoff_year}`} description="Revealed outcomes from later NBI records." />
              <CardBody>
                <DataTable
                  rows={d.top_predictions}
                  pageSize={10}
                  rowKey={(r) => r.bridge_id}
                  columns={[
                    { key: "bridge_id", label: "Bridge", render: (r) => <span className="font-medium">{shortId(r.bridge_id)}</span> },
                    { key: "predicted_probability", label: "Predicted risk", align: "right", render: (r) => pct(r.predicted_probability) },
                    { key: "min_rating_at_cutoff", label: `Lowest rating ${d.cutoff_year}`, align: "right" },
                    { key: "age_at_cutoff", label: "Age", align: "right" },
                    { key: "became_poor", label: "Outcome", render: (r) => (r.became_poor ? <Badge variant="poor">Became Poor {r.year_became_poor}</Badge> : <Badge>Stayed above Poor</Badge>) },
                  ]}
                />
              </CardBody>
            </Card>
          )}
          {trajectory.length > 0 && (
            <Card>
              <CardHeader
                title="Historical condition trajectory"
                description={`Lowest component rating by NBI year. Records up to ${d.cutoff_year} were used for the prediction; later ones are the revealed outcome (4 or below is Poor).`}
              />
              <CardBody className="flex flex-col gap-4">
                <Select
                  options={picks.map((r) => ({ value: r.bridge_id, label: `${shortId(r.bridge_id)} · ${pct(r.predicted_probability)} · ${r.became_poor ? `Poor ${r.year_became_poor}` : "stayed above Poor"}` }))}
                  value={pick.bridge_id}
                  onChange={setTrajectoryId}
                  aria-label="Flagged bridge"
                />
                <LineChart
                  data={trajectory.map((pt) => ({ year: pt.year, rating: pt.overall_rating }))}
                  xKey="year"
                  series={[{ key: "rating", label: "Lowest rating", color: "var(--color-primary)" }]}
                  yMin={0}
                  yMax={9}
                  area={false}
                />
              </CardBody>
            </Card>
          )}
          <List title="Limitations" items={d.limitations} />
        </div>
      )}

      <Card>
        <CardHeader title="Condition trend, all 200 bridges" description="Bridges per FHWA condition class each year (real NBI history)." />
        <CardBody>
          {trend.data ? (
            <LineChart
              data={trend.data}
              xKey="year"
              series={[
                { key: "good", label: "Good", color: "var(--color-good)" },
                { key: "fair", label: "Fair", color: "var(--color-fair)" },
                { key: "poor", label: "Poor", color: "var(--color-poor)" },
              ]}
            />
          ) : (
            <Loading />
          )}
        </CardBody>
      </Card>
    </div>
  );
}
