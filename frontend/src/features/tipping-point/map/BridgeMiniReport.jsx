import { Badge, Button, Card, CardBody, Icon } from "../../../components/ui";
import { money, pct } from "../../../lib/format.js";
import { ConditionBadge, formatRoad, shortId } from "../shared.jsx";
import { FACE, faceFor, faceSvg } from "./faces.js";

const STATUS = {
  selected: { label: "Funded in this plan", variant: "good" },
  deferred: { label: "Deferred", variant: "fair" },
  excluded: { label: "Not worth funding", variant: "neutral" },
  mandatory: { label: "Engineering review", variant: "poor" },
  not_planned: { label: "No plan (do nothing)", variant: "neutral" },
};

function Row({ label, value, strong }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <span className="text-muted">{label}</span>
      <span className={strong ? "font-semibold tabular-nums text-foreground" : "tabular-nums text-foreground"}>{value}</span>
    </div>
  );
}

/** Side panel for the clicked bridge. */
export default function BridgeMiniReport({ bridge, year, actNow, thresholds, onOpen }) {
  if (!bridge) {
    return (
      <Card className="flex h-full flex-col items-center justify-center gap-3 px-6 py-12 text-center">
        <span className="bg-brand flex h-12 w-12 items-center justify-center rounded-xl text-white shadow-glow">
          <Icon name="pin" className="h-6 w-6" />
        </span>
        <p className="font-semibold text-foreground">Click a face on the map</p>
        <p className="text-sm text-muted">See the bridge's mini report: condition, risk over time, and whether this plan funds it.</p>
      </Card>
    );
  }

  const shown = actNow ? bridge.p_act_now[year] : bridge.p_do_nothing[year];
  const state = faceFor(shown, thresholds);
  const status = STATUS[actNow ? bridge.status : bridge.mandatory ? "mandatory" : "not_planned"] ?? STATUS.not_planned;
  const age = Number(bridge.year_built) ? new Date().getFullYear() - Number(bridge.year_built) : null;
  const when = year === 0 ? "today" : `in ${year} ${year === 1 ? "yr" : "yrs"}`;

  return (
    <Card className="flex h-full flex-col">
      <div className="border-b border-border/70 bg-gradient-to-r from-indigo-50/80 via-white to-cyan-50/50 px-5 py-4">
        <div className="flex items-start gap-3">
          <span className="shrink-0" dangerouslySetInnerHTML={{ __html: faceSvg(state, 40) }} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-600 ring-1 ring-slate-200">
                {shortId(bridge.bridge_id)}
              </span>
              <ConditionBadge code={bridge.condition} />
            </div>
            <p className="mt-1 font-bold leading-snug text-foreground">
              {formatRoad(bridge.facility)}
              <span className="font-medium text-slate-400"> over </span>
              {formatRoad(bridge.feature)}
            </p>
            <p className="mt-0.5 flex items-center gap-1 text-xs text-muted">
              <Icon name="pin" className="h-3.5 w-3.5 text-emerald-600" />
              {bridge.town}, MA{age !== null && ` · ${age} yrs old`}
            </p>
          </div>
        </div>
        <p className="mt-3 text-sm font-semibold" style={{ color: FACE[state].ring }}>
          {FACE[state].label}: {pct(shown)} chance of being Poor {when}
        </p>
      </div>

      <CardBody className="flex flex-1 flex-col">
        <Badge variant={status.variant} className="self-start">
          {status.label}
        </Badge>
        {actNow && bridge.status_reason && <p className="mt-1.5 text-xs text-muted">{bridge.status_reason}</p>}

        <div className="mt-3 divide-y divide-border/70">
          <Row label={`Risk ${when}, do nothing`} value={pct(bridge.p_do_nothing[year])} />
          {actNow && bridge.funded && <Row label={`Risk ${when}, with repair`} value={pct(bridge.p_act_now[year])} strong />}
          {bridge.preventive_cost != null && <Row label="Preventive work today" value={money(bridge.preventive_cost)} />}
          {bridge.expected_waiting_cost != null && <Row label="Expected cost of waiting" value={money(bridge.expected_waiting_cost)} />}
          {bridge.expected_net_benefit != null && (
            <Row
              label="Net benefit of acting"
              value={<span className={bridge.expected_net_benefit > 0 ? "text-good" : "text-danger"}>{money(bridge.expected_net_benefit)}</span>}
              strong
            />
          )}
          {bridge.adt != null && <Row label="Daily traffic" value={Math.round(bridge.adt).toLocaleString()} />}
        </div>

        <Button className="mt-4 w-full" onClick={() => onOpen(bridge.bridge_id)}>
          Open full analysis
        </Button>
      </CardBody>
    </Card>
  );
}
