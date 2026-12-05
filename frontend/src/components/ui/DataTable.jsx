import { useMemo, useState } from "react";
import { cn } from "../../lib/cn.js";

/** Up/down chevrons; the active direction is highlighted. */
function SortIcon({ dir }) {
  return (
    <svg viewBox="0 0 12 16" className="h-3.5 w-2.5 shrink-0" aria-hidden="true">
      <path d="M6 2 10 6.5H2z" className={dir === "asc" ? "fill-primary" : "fill-slate-300 group-hover:fill-slate-400"} />
      <path d="M6 14 2 9.5h8z" className={dir === "desc" ? "fill-primary" : "fill-slate-300 group-hover:fill-slate-400"} />
    </svg>
  );
}

/**
 * Sortable table.
 * columns: [{ key, label, render?(row), sortValue?(row), align?: "left" | "right", className?, sortable? }]
 */
export default function DataTable({
  columns,
  rows,
  rowKey,
  initialSort,
  onRowClick,
  selectedKey,
  maxHeight = "28rem",
  empty = "No rows",
}) {
  const [sort, setSort] = useState(initialSort || null);

  const sorted = useMemo(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    const get = col?.sortValue || ((r) => r[sort.key]);
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const va = get(a);
      const vb = get(b);
      if (va === null || va === undefined) return 1; // nulls always last
      if (vb === null || vb === undefined) return -1;
      return va > vb ? dir : va < vb ? -dir : 0;
    });
  }, [rows, sort, columns]);

  const toggle = (key) =>
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "desc" }));

  return (
    <div className="overflow-auto rounded-xl border border-border/80 bg-surface" style={{ maxHeight }}>
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead className="sticky top-0 z-10">
          <tr>
            {columns.map((c, i) => {
              const active = sort?.key === c.key;
              const sortable = c.sortable !== false;
              return (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                  onClick={sortable ? () => toggle(c.key) : undefined}
                  className={cn(
                    "group whitespace-nowrap border-b border-indigo-100 bg-gradient-to-b from-slate-50 to-indigo-50/70 px-3 py-2.5 backdrop-blur",
                    "text-[11px] font-semibold uppercase tracking-wider transition-colors",
                    sortable && "cursor-pointer select-none hover:text-foreground",
                    active ? "text-primary" : "text-slate-500",
                    c.align === "right" ? "text-right" : "text-left",
                    i === 0 && "pl-4",
                  )}
                >
                  <span className={cn("inline-flex items-center gap-1.5", c.align === "right" && "w-full justify-end")}>
                    {c.label}
                    {sortable && <SortIcon dir={active ? sort.dir : null} />}
                  </span>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-3 py-10 text-center text-muted">
                {empty}
              </td>
            </tr>
          )}
          {sorted.map((row, idx) => {
            const key = rowKey(row);
            const selected = selectedKey === key;
            return (
              <tr
                key={key}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={cn(
                  "transition-colors",
                  idx % 2 === 1 && "bg-slate-50/60",
                  onRowClick && "cursor-pointer hover:bg-indigo-50/80",
                  selected && "bg-primary-soft",
                )}
              >
                {columns.map((c, i) => (
                  <td
                    key={c.key}
                    className={cn(
                      "whitespace-nowrap border-b border-border/60 px-3 py-2.5 tabular-nums",
                      c.align === "right" ? "text-right" : "text-left",
                      i === 0 && "pl-4",
                      i === 0 && onRowClick && "relative",
                      c.className,
                    )}
                  >
                    {i === 0 && (selected || onRowClick) && (
                      <span
                        className={cn(
                          "bg-brand absolute inset-y-1.5 left-0 w-1 rounded-r-full transition-opacity",
                          selected ? "opacity-100" : "opacity-0",
                        )}
                      />
                    )}
                    {c.render ? c.render(row) : row[c.key] ?? "—"}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
