import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { MistakeItem, Page, PracticeSession, TaxonomySection } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, ButtonLink, DataTable, DifficultyBadge, EmptyState, ErrorState, Pagination, Select, SkeletonCard, Tabs, toast, type Column } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

export default function Mistakes() {
  const navigate = useNavigate();
  const [section, setSection] = useState<"" | "RW" | "MATH">("");
  const [skill, setSkill] = useState("");
  const [page, setPage] = useState(1);
  const taxonomy = useQuery({ queryKey: ["taxonomy"], queryFn: () => api<TaxonomySection[]>("/taxonomy"), staleTime: 5 * 60_000 });
  const query = { section: section || undefined, skills: skill ? [skill] : [], page, page_size: 20 };
  const list = useQuery({
    queryKey: ["mistakes", query],
    queryFn: () => api<Page<MistakeItem>>("/mistakes", { query }),
    placeholderData: keepPreviousData,
  });

  const retry = useMutation({
    mutationFn: () => {
      const skills = skill
        ? [skill]
        : section
          ? taxonomy.data?.find((s) => s.code === section)?.domains.flatMap((d) => d.skills.map((k) => k.code)) ?? []
          : [];
      return api<PracticeSession>("/mistakes/review-session", { method: "POST", body: { skills, count: Math.min(20, list.data?.total ?? 10) } });
    },
    onSuccess: (session) => navigate(`/practice/${session.id}`),
    onError: (e) => toast.error(errorMessage(e)),
  });

  const skills = taxonomy.data?.filter((s) => !section || s.code === section).flatMap((s) => s.domains.flatMap((d) => d.skills)) ?? [];
  const columns: Column<MistakeItem>[] = [
    {
      key: "q",
      header: "Question",
      cell: (m) => (
        <div className="min-w-0 max-w-[480px]">
          <p className="truncate font-semibold">{m.skill.name}</p>
          <p className="line-clamp-1 text-xs text-muted">{m.preview}</p>
        </div>
      ),
    },
    { key: "d", header: "Difficulty", cell: (m) => <DifficultyBadge difficulty={m.difficulty} /> },
    { key: "a", header: "Your last answer", cell: (m) => <span className="font-mono text-sm text-red">{m.selected_label ?? m.spr_response}</span>, hideOnMobile: true },
    { key: "w", header: "Wrong", cell: (m) => <span className="tabular-nums">{m.wrong_attempts}×</span>, hideOnMobile: true },
    { key: "t", header: "Last attempt", cell: (m) => <span className="text-sm text-muted">{formatDateTime(m.last_attempt_at)}</span>, hideOnMobile: true },
  ];

  return (
    <div>
      <PageHeader
        eyebrow="Mistakes"
        title="Your mistakes journal"
        action={<Button arrow disabled={!list.data?.total} loading={retry.isPending} onClick={() => retry.mutate()}>Retry all</Button>}
      >
        Questions whose latest answer was wrong. Answer one correctly and it leaves the journal automatically.
      </PageHeader>
      <div className="mb-5 flex flex-wrap items-end gap-4">
        <Tabs
          label="Section"
          value={section}
          onChange={(v) => { setSection(v); setSkill(""); setPage(1); }}
          items={[{ value: "", label: "All" }, { value: "RW", label: "Reading & Writing" }, { value: "MATH", label: "Math" }]}
        />
        <div className="w-72 max-w-full">
          <Select aria-label="Skill" value={skill} onChange={(e) => { setSkill(e.target.value); setPage(1); }}>
            <option value="">All skills</option>
            {skills.map((s) => <option key={s.code} value={s.code}>{s.name}</option>)}
          </Select>
        </div>
      </div>
      {list.isLoading ? (
        <SkeletonCard lines={6} />
      ) : list.isError ? (
        <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
      ) : (
        <div className="space-y-4">
          <DataTable
            columns={columns}
            rows={list.data!.items}
            rowKey={(m) => m.question_id}
            onRowClick={(m) => navigate(`/questions/${m.question_id}`)}
            empty={<EmptyState title="No mistakes here" glyph="✓" action={<ButtonLink to="/questions" variant="secondary">Practice more</ButtonLink>}>Every question you answered last time was correct. Nice!</EmptyState>}
          />
          <Pagination page={page} pageSize={20} total={list.data!.total} onChange={setPage} />
        </div>
      )}
    </div>
  );
}
