import { Alert, Badge, Icon, Spinner } from "../../components/ui";

export const CONDITION = {
  G: { label: "Good", variant: "good", color: "var(--color-good)" },
  F: { label: "Fair", variant: "fair", color: "var(--color-fair)" },
  P: { label: "Poor", variant: "poor", color: "var(--color-poor)" },
};

export function ConditionBadge({ code }) {
  const c = CONDITION[code];
  return c ? <Badge variant={c.variant}>{c.label}</Badge> : <Badge>—</Badge>;
}

export function RiskBadge({ p }) {
  if (p === null || p === undefined) return <span className="text-muted">n/a</span>;
  const variant = p >= 0.5 ? "poor" : p >= 0.25 ? "fair" : "neutral";
  return <Badge variant={variant}>{Math.round(p * 100)}%</Badge>;
}

export function shortId(id) {
  return id?.replace(/(DOT|MUN)?NBI$/, "") ?? id;
}

/** Blue, link-styled bridge ID that opens the bridge's detail analysis. */
export function BridgeLink({ id, onOpen }) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onOpen(id);
      }}
      title="Open bridge analysis"
      className="group/link inline-flex items-center gap-2 rounded font-semibold text-blue-600 underline-offset-4 transition-colors hover:text-blue-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
    >
      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-600 ring-1 ring-blue-100 transition-colors group-hover/link:bg-blue-600 group-hover/link:text-white">
        <Icon name="bridge" className="h-4 w-4" strokeWidth={1.8} />
      </span>
      <span className="group-hover/link:underline">{shortId(id)}</span>
    </button>
  );
}

// Tokens kept upper-case when title-casing NBI road text.
const UPPER = new Set(["NB", "SB", "EB", "WB", "MBTA", "MA", "US", "CSX", "B&M", "II"]);

/** Turn NBI road codes into readable names: "ST 1 A" -> "Route 1A", "HWY PARSONS ST" -> "Parsons St". */
export function formatRoad(raw) {
  if (!raw) return "";
  let s = raw.replace(/\s+/g, " ").trim();
  s = s
    .replace(/^I\s*(\d+)\b/, "I-$1")
    .replace(/^US\s*(\d+)\b/, "US-$1")
    .replace(/^ST\s*(\d+)\s*([A-Z])?\b/, (_, n, l) => `Route ${n}${l ?? ""}`)
    .replace(/^HWY\s+/, "")
    .replace(/^RR\s+(.*)/, "$1 Railroad");
  return s
    .split(" ")
    .map((w) =>
      w
        .split("/")
        .map((part) => (UPPER.has(part) || /^(I|US)-\d+/.test(part) || /\d/.test(part) ? part : part.charAt(0) + part.slice(1).toLowerCase()))
        .join("/"),
    )
    .join(" ");
}

/** Header for a single bridge: icon tile, ID + condition, readable roads, address/meta line. */
export function BridgeHeader({ bridge }) {
  if (!bridge) return null;
  const built = Number(bridge.year_built);
  const age = built ? new Date().getFullYear() - built : null;
  const lat = bridge.lat?.toFixed(5);
  const lon = bridge.lon?.toFixed(5);
  const mapUrl = lat && lon ? `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=17/${lat}/${lon}` : null;
  const meta = [
    { icon: "pin", iconClass: "text-emerald-600", text: `${bridge.town}, MA${bridge.cluster ? ` · ${bridge.cluster}` : ""}` },
    built ? { icon: "clock", iconClass: "text-slate-400", text: `Built ${built}${age !== null ? ` · ${age} yrs old` : ""}` } : null,
    bridge.adt ? { icon: "activity", iconClass: "text-slate-400", text: `${Math.round(bridge.adt).toLocaleString()} vehicles/day` } : null,
  ].filter(Boolean);

  return (
    <div className="relative overflow-hidden border-b border-border/70 bg-gradient-to-r from-indigo-50/80 via-white to-cyan-50/50 px-6 py-5">
      <div className="flex items-start gap-4">
        <span className="bg-brand flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-white shadow-glow">
          <Icon name="bridge" className="h-6 w-6" strokeWidth={1.8} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-white/80 px-2 py-0.5 font-mono text-xs font-semibold text-slate-600 ring-1 ring-slate-200">
              {shortId(bridge.bridge_id)}
            </span>
            <ConditionBadge code={bridge.condition} />
          </div>
          <h2 className="mt-1.5 text-lg font-bold leading-snug tracking-tight text-foreground sm:text-xl">
            {formatRoad(bridge.facility)}
            {bridge.feature && (
              <>
                <span className="mx-1.5 font-medium text-slate-400">over</span>
                {formatRoad(bridge.feature)}
              </>
            )}
          </h2>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-muted">
            {meta.map((m) => (
              <span key={m.text} className="inline-flex items-center gap-1.5">
                <Icon name={m.icon} className={`h-4 w-4 ${m.iconClass}`} />
                {m.text}
              </span>
            ))}
            {mapUrl && (
              <a
                href={mapUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-xs font-semibold text-blue-600 ring-1 ring-blue-100 transition hover:bg-blue-50 hover:ring-blue-300"
              >
                <Icon name="pin" className="h-3.5 w-3.5" /> View on map
              </a>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Town with a map-pin icon. */
export function Location({ town }) {
  if (!town) return <span className="text-muted">—</span>;
  return (
    <span className="inline-flex items-center gap-1.5 text-foreground">
      <Icon name="pin" className="h-4 w-4 shrink-0 text-emerald-600" strokeWidth={2} />
      {town}
    </span>
  );
}

export function Loading() {
  return (
    <div className="flex justify-center py-16 text-primary">
      <Spinner size="lg" />
    </div>
  );
}

export function LoadError({ error, onRetry }) {
  return (
    <Alert variant="danger" title="Could not load data">
      {error}{" "}
      {onRetry && (
        <button className="ml-2 underline" onClick={onRetry}>
          Retry
        </button>
      )}
    </Alert>
  );
}

/** Shown whenever data comes from a placeholder instead of a teammate's real module. */
export function MockNotice({ what }) {
  return (
    <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-gradient-to-r from-amber-50 to-orange-50 px-3 py-2 text-xs text-amber-800">
      <Icon name="alert" className="h-4 w-4 shrink-0 text-amber-500" />
      <span>
        <span className="font-semibold">MOCK:</span> {what}
      </span>
    </div>
  );
}

const LIST_TONES = { muted: "text-muted", fair: "text-fair", danger: "text-danger" };

export function List({ title, items, tone = "muted" }) {
  if (!items?.length) return null;
  return (
    <div>
      <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{title}</p>
      <ul className={`list-disc space-y-1 pl-5 text-sm ${LIST_TONES[tone]}`}>
        {items.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
    </div>
  );
}
