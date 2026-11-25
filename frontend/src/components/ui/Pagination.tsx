import { cn } from "@/lib/cn";

export function Pagination({ page, pageSize, total, onChange }: {
  page: number; pageSize: number; total: number; onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  const nums = Array.from(new Set([1, page - 1, page, page + 1, pages].filter((n) => n >= 1 && n <= pages))).sort((a, b) => a - b);
  const btn = "min-w-9 rounded-pill px-3 py-1.5 text-sm font-semibold";
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-muted">
        {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}
      </p>
      <div className="flex items-center gap-1">
        <button type="button" className={cn(btn, "text-ink hover:bg-hero disabled:opacity-40")} disabled={page <= 1} onClick={() => onChange(page - 1)}>
          ← Prev
        </button>
        {nums.map((n, i) => (
          <span key={n} className="flex items-center">
            {i > 0 && n - nums[i - 1] > 1 && <span className="px-1 text-muted">…</span>}
            <button
              type="button"
              aria-current={n === page ? "page" : undefined}
              className={cn(btn, n === page ? "bg-primary-soft text-primary" : "text-ink hover:bg-hero")}
              onClick={() => onChange(n)}
            >
              {n}
            </button>
          </span>
        ))}
        <button type="button" className={cn(btn, "text-ink hover:bg-hero disabled:opacity-40")} disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Next →
        </button>
      </div>
    </nav>
  );
}
