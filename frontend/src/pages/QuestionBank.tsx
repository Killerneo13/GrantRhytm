import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { Page, QuestionListItem, TaxonomySection } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import {
  Button,
  Checkbox,
  DataTable,
  DifficultyBadge,
  Drawer,
  EmptyState,
  ErrorState,
  Pagination,
  Pill,
  Select,
  SkeletonCard,
  StatusMark,
  type Column,
} from "@/components/ui";
import { StartPracticeModal } from "@/features/practice/StartPracticeModal";
import { filtersToBody, filtersToQuery, readFilters, selectionParams, type BankFilters } from "@/features/questions/filters";
import { cn } from "@/lib/cn";
import { pct } from "@/lib/format";

const PAGE_SIZE = 20;

function FilterPanel({ taxonomy, filters, update }: {
  taxonomy: TaxonomySection[] | undefined;
  filters: BankFilters;
  update: (patch: Partial<BankFilters>) => void;
}) {
  const sections = taxonomy?.filter((s) => !filters.section || s.code === filters.section) ?? [];
  const toggle = (list: string[], value: string, on: boolean) => (on ? [...list, value] : list.filter((v) => v !== value));

  return (
    <div className="space-y-6 text-sm">
      <fieldset>
        <legend className="eyebrow mb-2">Section</legend>
        <div className="flex flex-wrap gap-1.5">
          {[{ v: "", l: "All" }, { v: "RW", l: "Reading & Writing" }, { v: "MATH", l: "Math" }].map((o) => (
            <button
              key={o.v}
              type="button"
              aria-pressed={filters.section === o.v}
              onClick={() => update({ section: o.v, domain: "", skills: [] })}
              className={cn("rounded-pill px-3 py-1 font-semibold", filters.section === o.v ? "bg-primary-soft text-primary" : "bg-hero text-ink")}
            >
              {o.l}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend className="eyebrow mb-2">Domains & skills</legend>
        {!taxonomy && <p className="text-muted">Loading…</p>}
        {sections.map((section) =>
          section.domains.map((domain) => {
            const codes = domain.skills.map((s) => s.code);
            const all = codes.every((c) => filters.skills.includes(c));
            return (
              <div key={domain.code} className="mb-3">
                <Checkbox
                  label={<span className="font-semibold">{domain.name}</span>}
                  count={domain.question_count}
                  checked={all}
                  onChange={(on) => update({ skills: on ? Array.from(new Set([...filters.skills, ...codes])) : filters.skills.filter((c) => !codes.includes(c)) })}
                />
                <div className="ml-5 border-l border-line pl-2">
                  {domain.skills.map((skill) => (
                    <Checkbox
                      key={skill.code}
                      label={skill.name}
                      count={skill.question_count}
                      checked={filters.skills.includes(skill.code)}
                      onChange={(on) => update({ skills: toggle(filters.skills, skill.code, on) })}
                    />
                  ))}
                </div>
              </div>
            );
          }),
        )}
      </fieldset>

      <fieldset>
        <legend className="eyebrow mb-2">Difficulty</legend>
        {(["easy", "medium", "hard"] as const).map((d) => (
          <Checkbox key={d} label={d[0].toUpperCase() + d.slice(1)} checked={filters.difficulty.includes(d)} onChange={(on) => update({ difficulty: toggle(filters.difficulty, d, on) })} />
        ))}
      </fieldset>

      <fieldset>
        <legend className="eyebrow mb-2">Status</legend>
        {[
          { v: "all", l: "All questions" },
          { v: "unattempted", l: "Not attempted" },
          { v: "correct", l: "Last answer correct" },
          { v: "incorrect", l: "Last answer incorrect" },
          { v: "bookmarked", l: "Bookmarked" },
        ].map((o) => (
          <label key={o.v} className="flex cursor-pointer items-center gap-2.5 rounded-lg px-1.5 py-1 text-ink hover:bg-hero">
            <input type="radio" name="status" className="accent-[var(--primary)]" checked={filters.status === o.v} onChange={() => update({ status: o.v })} />
            {o.l}
          </label>
        ))}
      </fieldset>

      <Select label="Source" value={filters.source} onChange={(e) => update({ source: e.target.value })}>
        <option value="">Any source</option>
        <option value="original">Original (Qadam)</option>
        <option value="collegeboard">College Board Question Bank</option>
        <option value="admin">Added by admin</option>
      </Select>
    </div>
  );
}

export default function QuestionBank() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const filters = readFilters(params);
  const page = Number(params.get("page") ?? 1);
  const sort = params.get("sort") ?? (filters.q ? "relevance" : "id");
  const [search, setSearch] = useState(filters.q);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [practiceOpen, setPracticeOpen] = useState(params.get("practice") === "1");

  const update = (patch: Partial<BankFilters> & { sort?: string; page?: number }) => {
    const next = { ...filters, ...patch };
    const p = new URLSearchParams();
    if (next.section) p.set("section", next.section);
    if (next.domain) p.set("domain", next.domain);
    next.skills.forEach((s) => p.append("skills", s));
    next.difficulty.forEach((d) => p.append("difficulty", d));
    if (next.status && next.status !== "all") p.set("status", next.status);
    if (next.source) p.set("source", next.source);
    if (next.q) p.set("q", next.q);
    const nextSort = patch.sort ?? params.get("sort");
    if (nextSort) p.set("sort", nextSort);
    if (patch.page && patch.page > 1) p.set("page", String(patch.page));
    setParams(p, { replace: true });
  };

  // Поиск с задержкой: запрос уходит через 400 мс после последнего нажатия.
  useEffect(() => {
    if (search === filters.q) return;
    const id = window.setTimeout(() => update({ q: search }), 400);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const taxonomy = useQuery({ queryKey: ["taxonomy"], queryFn: () => api<TaxonomySection[]>("/taxonomy"), staleTime: 5 * 60_000 });
  const query = useMemo(() => ({ ...filtersToQuery(filters), sort, page, page_size: PAGE_SIZE }), [params.toString()]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = useQuery({
    queryKey: ["questions", query],
    queryFn: () => api<Page<QuestionListItem>>("/questions", { query }),
    placeholderData: keepPreviousData,
  });

  const bookmark = useMutation({
    mutationFn: (item: QuestionListItem) => api(`/questions/${item.id}/bookmark`, { method: item.bookmarked ? "DELETE" : "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["questions"] }),
  });

  const selection = selectionParams(params);
  const columns: Column<QuestionListItem>[] = [
    {
      key: "id",
      header: "ID",
      cell: (r) => <span className="whitespace-nowrap font-mono text-xs text-muted">{r.external_id ?? `#${r.id}`}</span>,
      hideOnMobile: true,
    },
    {
      key: "skill",
      header: "Question",
      cell: (r) => (
        <div className="min-w-0 max-w-[460px]">
          <p className="truncate font-semibold">{r.skill.name}</p>
          <p className="line-clamp-1 text-xs text-muted">{r.preview}</p>
        </div>
      ),
    },
    { key: "difficulty", header: "Difficulty", cell: (r) => <DifficultyBadge difficulty={r.difficulty} /> },
    { key: "status", header: "Status", cell: (r) => <StatusMark status={r.status} />, className: "text-center" },
    {
      key: "accuracy",
      header: "Accuracy",
      cell: (r) => <span className="tabular-nums text-sm">{pct(r.accuracy_pct)} <span className="text-xs text-muted">· {r.attempts}</span></span>,
      hideOnMobile: true,
    },
    {
      key: "bookmark",
      header: <span className="sr-only">Bookmark</span>,
      cell: (r) => (
        <button
          type="button"
          aria-label={r.bookmarked ? "Remove bookmark" : "Bookmark"}
          aria-pressed={r.bookmarked}
          onClick={(e) => {
            e.stopPropagation();
            bookmark.mutate(r);
          }}
          className={cn("text-lg", r.bookmarked ? "text-yellow-line" : "text-line hover:text-muted")}
        >
          ★
        </button>
      ),
    },
  ];

  const activeCount = filters.skills.length + filters.difficulty.length + (filters.status !== "all" ? 1 : 0) + (filters.source ? 1 : 0) + (filters.section ? 1 : 0);
  const panel = <FilterPanel taxonomy={taxonomy.data} filters={filters} update={(p) => update({ ...p, page: 1 })} />;

  return (
    <div>
      <PageHeader
        eyebrow="Question Bank"
        title="Practice by skill"
        action={
          <Button arrow disabled={!list.data?.total} onClick={() => setPracticeOpen(true)}>
            Start practice
          </Button>
        }
      >
        Filter all {taxonomy.data?.reduce((n, s) => n + s.question_count, 0) ?? "…"} questions by the 29 official skills. Filters are saved in the address bar.
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        <aside className="hidden lg:block">
          <div className="card sticky top-6 max-h-[calc(100vh-3rem)] overflow-y-auto p-5">{panel}</div>
        </aside>

        <div className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[220px] flex-1">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search text, ID (e.g. QD-BOU-02) or number"
                aria-label="Search questions"
                className="input pl-10"
              />
              <span aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">⌕</span>
            </div>
            <select
              aria-label="Sort"
              value={sort}
              onChange={(e) => update({ sort: e.target.value })}
              className="input w-auto"
            >
              {filters.q && <option value="relevance">Most relevant</option>}
              <option value="id">Question ID</option>
              <option value="-id">Newest first</option>
              <option value="skill">By skill</option>
              <option value="difficulty">Easy → hard</option>
              <option value="-difficulty">Hard → easy</option>
              <option value="accuracy">Lowest accuracy</option>
              <option value="-accuracy">Highest accuracy</option>
            </select>
            <Button variant="secondary" className="lg:hidden" onClick={() => setDrawerOpen(true)}>
              Filters{activeCount > 0 && ` (${activeCount})`}
            </Button>
          </div>

          {(filters.skills.length > 0 || filters.difficulty.length > 0) && (
            <div className="flex flex-wrap items-center gap-2">
              {filters.skills.map((s) => <Pill key={s} tone="blue">{s}</Pill>)}
              {filters.difficulty.map((d) => <Pill key={d} tone="neutral">{d}</Pill>)}
              <button type="button" className="text-sm font-semibold text-muted hover:text-ink" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
                Clear all
              </button>
            </div>
          )}

          {list.isLoading ? (
            <SkeletonCard lines={8} />
          ) : list.isError ? (
            <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
          ) : (
            <>
              <DataTable
                caption="Questions"
                columns={columns}
                rows={list.data!.items}
                rowKey={(r) => r.id}
                onRowClick={(r) => navigate(`/questions/${r.id}${selection}`)}
                empty={
                  <EmptyState title="No questions match" glyph="⌕">
                    Try removing a filter or searching for a different word.
                  </EmptyState>
                }
              />
              <Pagination page={page} pageSize={PAGE_SIZE} total={list.data!.total} onChange={(p) => update({ page: p })} />
            </>
          )}
        </div>
      </div>

      <Drawer open={drawerOpen} onClose={() => setDrawerOpen(false)} title="Filters">{panel}</Drawer>
      {practiceOpen && list.data && (
        <StartPracticeModal
          open
          onClose={() => setPracticeOpen(false)}
          filters={filtersToBody(filters)}
          available={list.data?.total ?? 0}
        />
      )}
    </div>
  );
}
