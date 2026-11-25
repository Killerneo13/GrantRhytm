import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { StudyPlan as Plan } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { ButtonLink, Card, ErrorState, Pill, ProgressBar, SkeletonCard } from "@/components/ui";
import { formatDate, pct } from "@/lib/format";

export default function StudyPlan() {
  const { data: p, isLoading, isError, error, refetch } = useQuery({ queryKey: ["study-plan"], queryFn: () => api<Plan>("/stats/study-plan") });
  if (isLoading) return <SkeletonCard lines={8} />;
  if (isError || !p) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const maxPriority = Math.max(...p.focus_skills.map((s) => s.priority), 0.01);
  return (
    <div className="space-y-6">
      <Link to="/tools" className="text-sm font-semibold no-underline">← Tools</Link>
      <PageHeader eyebrow="Study plan" title={p.days_left !== null ? <>{p.days_left} days to go</> : "Your study plan"}
        action={<ButtonLink to="/profile" variant="secondary">Change goal</ButtonLink>}>
        {p.sat_date ? <>SAT on {formatDate(p.sat_date)}. </> : null}
        From about <b>{p.baseline_score}</b> to <b>{p.target_score}</b>: a gap of {p.gap} points.
      </PageHeader>

      <div className="grid gap-5 md:grid-cols-3">
        <Card accent><p className="eyebrow mb-1">Every day</p><p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{p.daily_questions}</p><p className="text-sm text-text">practice questions</p></Card>
        <Card tone="lavender"><p className="eyebrow mb-1 text-purple">Every day</p><p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{p.daily_words}</p><p className="text-sm text-text">words ({p.words_left} not mastered yet)</p></Card>
        <Card tone="olive"><p className="eyebrow mb-1">Horizon</p><p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{p.weeks.length}</p><p className="text-sm text-text">weeks planned · {p.weeks.filter((w) => w.mock_test).length} practice tests</p></Card>
      </div>

      <Card>
        <p className="eyebrow mb-1">Focus skills</p>
        <p className="mb-4 text-sm text-muted">Priority = (1 − accuracy) × the domain’s weight on the exam.</p>
        <ul className="space-y-3">
          {p.focus_skills.map((s) => (
            <li key={s.code} className="grid items-center gap-3 sm:grid-cols-[1fr_200px_auto]">
              <div className="min-w-0">
                <p className="truncate font-semibold text-ink">{s.name}</p>
                <p className="text-xs text-muted">{s.domain_name} · accuracy {s.attempts >= 5 ? pct(s.accuracy_pct) : "not enough answers yet"} · weight {Math.round(s.exam_weight * 100)}%</p>
              </div>
              <ProgressBar value={s.priority} max={maxPriority} tone="red" label={`${s.name} priority`} />
              <ButtonLink to={`/questions?skills=${s.code}&practice=1`} size="sm" variant="secondary">Practice</ButtonLink>
            </li>
          ))}
        </ul>
      </Card>

      <section>
        <h2 className="mb-4 text-2xl">Week by week</h2>
        <ol className="grid gap-4 md:grid-cols-2">
          {p.weeks.map((w) => (
            <li key={w.week} className="card p-5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="font-display text-lg font-extrabold text-ink">Week {w.week}</p>
                <span className="text-xs text-muted">{formatDate(w.starts_on, { month: "short", day: "numeric" })} – {formatDate(w.ends_on, { month: "short", day: "numeric" })}</span>
              </div>
              <div className="mb-3 flex flex-wrap gap-1.5">
                {w.focus.map((f) => <Pill key={f} tone="blue">{f}</Pill>)}
                {w.mock_test && <Pill tone="ink" dot>Practice test</Pill>}
              </div>
              <p className="text-sm text-text">{w.questions_goal} questions · {w.words_goal} words. {w.note}</p>
            </li>
          ))}
        </ol>
      </section>

      <div className="callout text-sm">
        <p className="mb-1 font-semibold">✦ How this plan is calculated</p>
        <ul className="list-disc space-y-1 pl-5">{p.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
      </div>
    </div>
  );
}
