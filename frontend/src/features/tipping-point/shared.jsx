import { Alert, Badge, Spinner } from "../../components/ui";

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
    <div className="rounded-lg border border-fair/30 bg-fair-soft px-3 py-2 text-xs text-fair">
      <span className="font-semibold">MOCK:</span> {what}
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
