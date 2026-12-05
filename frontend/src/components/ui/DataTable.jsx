import { useEffect, useMemo, useState } from "react";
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

/** Page list with ellipses: 1 2 3 4 5 … 20 / 1 … 7 8 9 … 20 / 1 … 16 17 18 19 20 */
function pageList(current, total) {
  const pages = new Set([1, total, current - 1, current, current + 1]);
  if (current <= 3) [2, 3, 4, 5].forEach((p) => pages.add(p));
  if (current >= total - 2) [total - 4, total - 3, total - 2, total - 1].forEach((p) => pages.add(p));
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const out = [];
  sorted.forEach((p, i) => {
    if (i && p - sorted[i - 1] > 1) out.push(`gap-${p}`);
    out.push(p);
  });
  return out;
}

const pageBtn =
  "flex h-8 min-w-8 items-center justify-center rounded-lg px-2 text-sm font-medium tabular-nums transition-colors disabled:opacity-40";

function Pagination({ page, pages, total, size, sizes, onPage, onSize }) {
  const from = total ? (page - 1) * size + 1 : 0;
  const to = Math.min(page * size, total);
  return (
    <div className="grid grid-cols-1 items-center gap-3 border-t border-border/70 bg-gradient-to-b from-white to-slate-50/80 px-4 py-2.5 sm:grid-cols-[1fr_auto_1fr]">
      <div className="flex justify-center sm:justify-start">
          <label className="flex items-center gap-1.5 text-xs text-muted">
            Rows
            <span className="relative">
              <select
                value={size}
                onChange={(e) => onSize(Number(e.target.value))}
                className="h-8 appearance-none rounded-lg border border-border bg-surface pl-2.5 pr-7 text-xs font-medium text-foreground transition hover:border-primary/40 focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {sizes.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              <svg viewBox="0 0 24 24" className="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-primary" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m6 9 6 6 6-6" />
              </svg>
            </span>
          </label>
      </div>
      <div className="flex justify-center">
          <nav className="flex items-center gap-1" aria-label="Pagination">
            <button className={cn(pageBtn, "text-muted hover:bg-primary-soft hover:text-primary")} disabled={page === 1} onClick={() => onPage(page - 1)} aria-label="Previous page">
              ‹
            </button>
            {pageList(page, pages).map((p) =>
              typeof p === "string" ? (
                <span key={p} className="px-1 text-sm text-slate-400">
                  …
                </span>
              ) : (
                <button
                  key={p}
                  onClick={() => onPage(p)}
                  aria-current={p === page ? "page" : undefined}
                  className={cn(pageBtn, p === page ? "bg-brand text-white shadow-glow" : "text-slate-600 hover:bg-primary-soft hover:text-primary")}
                >
                  {p}
                </button>
              ),
            )}
            <button className={cn(pageBtn, "text-muted hover:bg-primary-soft hover:text-primary")} disabled={page === pages} onClick={() => onPage(page + 1)} aria-label="Next page">
              ›
            </button>
          </nav>
      </div>
      <p className="text-center text-xs text-muted sm:text-right">
        Showing <span className="font-semibold text-foreground">{from}–{to}</span> of{" "}
        <span className="font-semibold text-foreground">{total.toLocaleString()}</span>
      </p>
    </div>
  );
}

/**
 * Sortable table with optional pagination.
 * columns: [{ key, label, render?(row), sortValue?(row), align?: "left" | "right", className?, sortable? }]
 * pageSize: rows per page (omit for a scrolling table).
 */
export default function DataTable({
  columns,
  rows,
  rowKey,
  initialSort,
  onRowClick,
  selectedKey,
  maxHeight,
  pageSize,
  pageSizes = [10, 20, 50],
  empty = "No rows",
}) {
  const [sort, setSort] = useState(initialSort || null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(pageSize);
  const paged = Boolean(pageSize);

  // New data (filters, tab switch) or new ordering starts again at page 1.
  useEffect(() => setPage(1), [rows, sort, size]);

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

  const pages = paged ? Math.max(1, Math.ceil(sorted.length / size)) : 1;
  const current = Math.min(page, pages);
  const visible = paged ? sorted.slice((current - 1) * size, current * size) : sorted;
  const offset = paged ? (current - 1) * size : 0;

  const toggle = (key) =>
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "desc" }));

  return (
    <div className="overflow-hidden rounded-xl border border-border/80 bg-surface">
      <div className="overflow-auto" style={{ maxHeight: paged ? undefined : maxHeight ?? "28rem" }}>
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
            {visible.length === 0 && (
              <tr>
                <td colSpan={columns.length} className="px-3 py-10 text-center text-muted">
                  {empty}
                </td>
              </tr>
            )}
            {visible.map((row, idx) => {
              const key = rowKey(row);
              const selected = selectedKey === key;
              return (
                <tr
                  key={key}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cn(
                    "transition-colors",
                    (offset + idx) % 2 === 1 && "bg-slate-50/60",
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
      {paged && sorted.length > 0 && (
        <Pagination
          page={current}
          pages={pages}
          total={sorted.length}
          size={size}
          sizes={pageSizes}
          onPage={setPage}
          onSize={setSize}
        />
      )}
    </div>
  );
}
