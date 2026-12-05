import { tpApi } from "../../api/tippingPointApi.js";
import LineChart from "../../components/charts/LineChart.jsx";
import { Card, CardBody, CardHeader, DataTable, StatCard } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync.js";
import { num, pct } from "../../lib/format.js";
import { LoadError, Loading, MockNotice } from "./shared.jsx";

export default function BacktestSection({ years }) {
  const bt = useAsync(() => tpApi.backtest(years), [years]);
  if (bt.error) return <LoadError error={bt.error} onRetry={bt.reload} />;
  if (!bt.data) return <Loading />;
  const d = bt.data;

  if (d.unavailable) return <Card><CardBody>{d.unavailable}</CardBody></Card>;

  const methods = Object.entries(d.methods).map(([name, m]) => ({ name, ...m }));

  return (
    <div className="flex flex-col gap-6">
      {d.is_mock && <MockNotice what="model predictions are a placeholder heuristic. Outcomes, trends and baselines are computed from the real NBI rating history." />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Evaluated bridges" value={num(d.evaluated_bridges)} hint={`Fair in ${d.snapshot_year}`} />
        <StatCard label="Actually became Poor" value={num(d.actual_transitions)} tone="poor" hint={`by ${d.snapshot_year + d.horizon_years}`} />
        <StatCard label="Model precision" value={pct(d.methods.Model?.precision)} tone="primary" />
        <StatCard label="Model recall" value={pct(d.methods.Model?.recall)} tone="primary" />
      </div>
      <Card>
        <CardHeader title="Predicted vs actual" description={`Model: ${d.model_name} · threshold ${pct(d.threshold)} · ${d.horizon_years}-year horizon`} />
        <CardBody>
          <DataTable
            rows={methods}
            rowKey={(m) => m.name}
            maxHeight="none"
            columns={[
              { key: "name", label: "Method", render: (m) => <span className="font-medium">{m.name}</span> },
              { key: "flagged", label: "Flagged", align: "right" },
              { key: "true_positives", label: "Correct", align: "right" },
              { key: "precision", label: "Precision", align: "right", render: (m) => pct(m.precision) },
              { key: "recall", label: "Recall", align: "right", render: (m) => pct(m.recall) },
            ]}
          />
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Condition trend, all 200 bridges" description="Bridges per FHWA condition class each year (real NBI history)." />
        <CardBody>
          <LineChart
            data={d.condition_trend}
            xKey="year"
            series={[
              { key: "good", label: "Good", color: "var(--color-good)" },
              { key: "fair", label: "Fair", color: "var(--color-fair)" },
              { key: "poor", label: "Poor", color: "var(--color-poor)" },
            ]}
          />
        </CardBody>
      </Card>
    </div>
  );
}
