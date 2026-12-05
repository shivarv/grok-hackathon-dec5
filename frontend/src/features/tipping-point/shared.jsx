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
      className="group/link inline-flex items-center gap-1 rounded font-semibold text-blue-600 underline-offset-4 transition-colors hover:text-blue-800 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
    >
      {shortId(id)}
      <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 transition-transform group-hover/link:translate-x-0.5" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M5 12h14M13 6l6 6-6 6" />
      </svg>
    </button>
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
