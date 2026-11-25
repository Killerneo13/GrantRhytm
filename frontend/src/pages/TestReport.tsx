import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { api, errorMessage } from "@/api/client";
import type { TestReport as Report } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { PageHeader } from "@/components/layout/AppLayout";
import { ChoiceList } from "@/components/player/ChoiceList";
import { SourceLine } from "@/components/player/QuestionView";
import { ButtonLink, Card, DifficultyBadge, ErrorState, Pill, SkeletonCard, StatusMark, Tabs } from "@/components/ui";
import { formatDuration } from "@/lib/format";

type Q = Report["questions"][number];

function QuestionReview({ q }: { q: Q }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="card overflow-hidden">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-hero">
        <span className="w-14 text-xs font-semibold text-muted">M{q.module_no} · {q.position}</span>
        <StatusMark status={!q.answered ? "unattempted" : q.is_correct ? "correct" : "incorrect"} />
        <span className="min-w-0 flex-1 truncate font-semibold text-ink">{q.skill.name}</span>
        {q.is_flagged && <span className="text-red" title="Marked for review">⚑</span>}
        <DifficultyBadge difficulty={q.difficulty} />
        <span className="hidden w-14 text-right font-mono text-xs text-muted sm:block">{formatDuration(q.time_spent_ms / 1000)}</span>
      </button>
      {open && (
        <div className="border-t border-line p-5">
          {q.stimulus_html && <HtmlContent html={q.stimulus_html} className="mb-4" />}
          <HtmlContent html={q.stem_html} className="mb-4" />
          {q.qtype === "mcq"
            ? <ChoiceList choices={q.choices} selected={q.selected_label} onSelect={() => {}} eliminated={[]} onToggleEliminate={() => {}} eliminatorOn={false} reveal={q.reveal} disabled />
            : <p className="text-sm">Your answer: <b className={q.is_correct ? "text-green-ink" : "text-red"}>{q.spr_response ?? "—"}</b> · Correct: <b>{q.reveal.accepted_answers?.join(" or ")}</b></p>}
          {q.reveal.explanation_html && <div className="callout mt-4"><p className="eyebrow mb-1">✦ Explanation</p><HtmlContent html={q.reveal.explanation_html} /></div>}
          <SourceLine question={q} />
        </div>
      )}
    </li>
  );
}

export default function TestReport() {
  const { attemptId } = useParams();
  const [tab, setTab] = useState<"RW" | "MATH">("RW");
  const { data: r, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["test-report", attemptId],
    queryFn: () => api<Report>(`/test-attempts/${attemptId}/report`),
  });
  if (isLoading) return <SkeletonCard lines={8} />;
  if (isError || !r) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const domainData = r.sections.flatMap((s) => s.domains.map((d) => ({ name: d.name, pct: Math.round((100 * d.correct) / d.total), label: `${d.correct}/${d.total}` })));

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={r.title} title="Your score report" action={<ButtonLink to="/tests" variant="secondary">All tests</ButtonLink>} />
      <div className="grid gap-5 md:grid-cols-3">
        <Card accent className="md:col-span-1">
          <p className="eyebrow mb-1">Total score</p>
          <p className="font-display text-7xl font-extrabold tracking-tightest text-ink">{r.total_scaled}</p>
          <p className="text-sm text-muted">out of 1600 · ≈ approximate</p>
        </Card>
        {r.sections.map((s) => (
          <Card key={s.code} tone={s.code === "RW" ? "blue" : "lavender"}>
            <p className="eyebrow mb-1">{s.name}</p>
            <p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{s.scaled}</p>
            <p className="mb-3 text-sm text-text">{s.correct} of {s.total} correct</p>
            <div className="flex flex-wrap gap-2">
              {s.modules.map((m) => (
                <Pill key={m.module_no} tone={m.variant === "harder" ? "ink" : "neutral"}>
                  M{m.module_no} {m.variant} · {m.correct}/{m.total} · {formatDuration(m.time_used_sec)}
                </Pill>
              ))}
            </div>
          </Card>
        ))}
      </div>
      <p className="text-sm text-muted">{r.note}. Module 2 was “harder” if you answered at least 60% of module 1 correctly.</p>

      <Card>
        <p className="eyebrow mb-3">Accuracy by domain</p>
        <div className="h-[320px]" role="img" aria-label="Accuracy by domain">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={domainData} margin={{ left: 0, right: 8, top: 8, bottom: 40 }}>
              <CartesianGrid vertical={false} stroke="#DDE3F0" />
              <XAxis dataKey="name" interval={0} angle={-20} textAnchor="end" tick={{ fontSize: 11, fill: "#0E1220" }} height={70} />
              <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 12, fill: "#6B7290" }} />
              <ChartTooltip formatter={(v, _n, item) => [`${v}% (${(item.payload as { label: string }).label})`, "Correct"]} />
              <Bar dataKey="pct" fill="#2456E5" radius={[8, 8, 0, 0]} barSize={28} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-2xl">Question by question</h2>
          <Tabs label="Section" value={tab} onChange={setTab} items={r.sections.map((s) => ({ value: s.code, label: s.name }))} />
        </div>
        <ul className="space-y-2">
          {r.questions.filter((q) => q.section_code === tab).map((q) => <QuestionReview key={`${q.module_no}-${q.position}`} q={q} />)}
        </ul>
        <p className="mt-4 text-sm"><Link to="/mistakes">Questions you missed here are now in your mistakes journal →</Link></p>
      </section>
    </div>
  );
}
