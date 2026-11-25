import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { AdminQuestionRow, Page, TaxonomySection } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { ButtonLink, DataTable, DifficultyBadge, ErrorState, Pagination, Pill, SkeletonCard, type Column } from "@/components/ui";
import { AdminTabs } from "@/features/admin/AdminTabs";
import { formatDateTime } from "@/lib/format";

export default function AdminQuestions() {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [skill, setSkill] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  useEffect(() => { const id = window.setTimeout(() => { setQ(input); setPage(1); }, 400); return () => window.clearTimeout(id); }, [input]);
  const taxonomy = useQuery({ queryKey: ["taxonomy"], queryFn: () => api<TaxonomySection[]>("/taxonomy") });
  const query = { q: q || undefined, skill: skill || undefined, status, page, page_size: 25 };
  const list = useQuery({ queryKey: ["admin", "questions", query], queryFn: () => api<Page<AdminQuestionRow>>("/admin/questions", { query }), placeholderData: keepPreviousData });

  const columns: Column<AdminQuestionRow>[] = [
    { key: "id", header: "ID", cell: (r) => <span className="whitespace-nowrap font-mono text-xs text-muted">{r.external_id ?? `#${r.id}`}</span> },
    { key: "q", header: "Question", cell: (r) => <div className="max-w-[420px]"><p className="truncate font-semibold">{r.skill.name}</p><p className="line-clamp-1 text-xs text-muted">{r.preview}</p></div> },
    { key: "d", header: "Difficulty", cell: (r) => <DifficultyBadge difficulty={r.difficulty} /> },
    { key: "t", header: "Type", cell: (r) => <span className="text-sm uppercase">{r.qtype}</span>, hideOnMobile: true },
    { key: "s", header: "Status", cell: (r) => r.is_active ? <Pill tone="green" dot>active</Pill> : <Pill tone="neutral" dot>hidden</Pill> },
    { key: "a", header: "Answers", cell: (r) => <span className="tabular-nums">{r.attempts}</span>, hideOnMobile: true },
    { key: "u", header: "Updated", cell: (r) => <span className="text-xs text-muted">{formatDateTime(r.updated_at)}</span>, hideOnMobile: true },
  ];
  const skills = taxonomy.data?.flatMap((s) => s.domains.flatMap((d) => d.skills)) ?? [];
  return (
    <div>
      <PageHeader eyebrow="Admin" title="Questions" action={<ButtonLink to="/admin/questions/new" arrow>New question</ButtonLink>} />
      <AdminTabs />
      <div className="mb-4 flex flex-wrap gap-3">
        <input type="search" className="input max-w-sm" placeholder="Search text or ID" aria-label="Search" value={input} onChange={(e) => setInput(e.target.value)} />
        <select className="input w-auto max-w-full" aria-label="Skill" value={skill} onChange={(e) => { setSkill(e.target.value); setPage(1); }}>
          <option value="">All skills</option>
          {skills.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
        </select>
        <select className="input w-auto" aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="all">All</option><option value="active">Active</option><option value="inactive">Hidden</option>
        </select>
      </div>
      {list.isLoading ? <SkeletonCard lines={8} /> : list.isError ? <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} /> : (
        <div className="space-y-4">
          <DataTable columns={columns} rows={list.data!.items} rowKey={(r) => r.id} onRowClick={(r) => navigate(`/admin/questions/${r.id}`)} empty={<p className="text-muted">No questions found.</p>} />
          <Pagination page={page} pageSize={25} total={list.data!.total} onChange={setPage} />
        </div>
      )}
    </div>
  );
}
