import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { ResultItem, SessionResults } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { PageHeader } from "@/components/layout/AppLayout";
import { ChoiceList } from "@/components/player/ChoiceList";
import { SourceLine } from "@/components/player/QuestionView";
import { Button, ButtonLink, Card, DifficultyBadge, ErrorState, ProgressBar, ProgressRing, SkeletonCard, StatusMark } from "@/components/ui";
import { StartPracticeModal } from "@/features/practice/StartPracticeModal";
import { cn } from "@/lib/cn";
import { formatDuration } from "@/lib/format";

function ReviewItem({ item }: { item: ResultItem }) {
  const [open, setOpen] = useState(!item.is_correct);
  return (
    <li className="card overflow-hidden">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-center gap-4 px-5 py-4 text-left hover:bg-hero">
        <span className="w-6 text-center font-bold text-ink">{item.position}</span>
        <StatusMark status={!item.answered ? "unattempted" : item.is_correct ? "correct" : "incorrect"} />
        <span className="min-w-0 flex-1 truncate font-semibold text-ink">{item.skill.name}</span>
        <DifficultyBadge difficulty={item.difficulty} />
        <span className="hidden w-16 text-right font-mono text-sm text-muted sm:block">{formatDuration(item.time_spent_ms / 1000)}</span>
        <span aria-hidden className="text-muted">{open ? "▴" : "▾"}</span>
      </button>
      {open && (
        <div className="border-t border-line px-5 py-5">
          {item.stimulus_html && <HtmlContent html={item.stimulus_html} className="mb-4" />}
          <HtmlContent html={item.stem_html} className="mb-4" />
          {item.qtype === "mcq" ? (
            <ChoiceList choices={item.choices} selected={item.selected_label} onSelect={() => {}} eliminated={[]} onToggleEliminate={() => {}} eliminatorOn={false} reveal={item.reveal} disabled />
          ) : (
            <p className="text-sm text-ink">
              Your answer: <b className={item.is_correct ? "text-green-ink" : "text-red"}>{item.spr_response ?? "—"}</b> · Correct: <b>{item.reveal.accepted_answers?.join(" or ")}</b>
            </p>
          )}
          {!item.answered && <p className="mt-3 text-sm text-red">Not answered</p>}
          {item.reveal.explanation_html && (
            <div className="callout mt-4">
              <p className="eyebrow mb-1">✦ Explanation</p>
              <HtmlContent html={item.reveal.explanation_html} />
            </div>
          )}
          <SourceLine question={item} />
          <Link to={`/questions/${item.question_id}`} className="mt-3 inline-block text-sm font-semibold">Open in the bank →</Link>
        </div>
      )}
    </li>
  );
}

export default function PracticeResults() {
  const { id } = useParams();
  const sessionId = Number(id);
  const [retryOpen, setRetryOpen] = useState(false);
  const { data: r, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["practice-results", sessionId],
    queryFn: () => api<SessionResults>(`/practice-sessions/${sessionId}/results`),
  });

  if (isLoading) return <SkeletonCard lines={8} />;
  if (isError || !r) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const retryIds = r.items.filter((i) => !i.is_correct).map((i) => i.question_id);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Session results"
        title={r.percent >= 80 ? "Great work!" : r.percent >= 50 ? "Good progress" : "Keep going"}
        action={
          <div className="flex flex-wrap gap-2">
            {retryIds.length > 0 && <Button arrow onClick={() => setRetryOpen(true)}>Retry incorrect ({retryIds.length})</Button>}
            <ButtonLink to="/questions" variant="secondary">Back to bank</ButtonLink>
          </div>
        }
      />
      <div className="grid gap-5 md:grid-cols-[auto_1fr]">
        <Card accent className="flex items-center justify-center md:self-start">
          <ProgressRing value={r.correct} max={r.question_count} size={150} label={`${r.percent}% correct`}>
            <span className="font-display text-4xl font-extrabold tracking-tightest text-ink">{Math.round(r.percent)}%</span>
            <span className="text-xs text-muted">{r.correct} of {r.question_count}</span>
          </ProgressRing>
        </Card>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[
            { label: "Answered", value: `${r.answered}/${r.question_count}` },
            { label: "Total time", value: formatDuration(r.total_time_ms / 1000) },
            { label: "Avg per question", value: formatDuration(r.avg_time_ms / 1000) },
            { label: "XP earned", value: `+${r.xp_earned}` },
          ].map((s) => (
            <Card key={s.label}>
              <p className="eyebrow mb-1">{s.label}</p>
              <p className="font-display text-3xl font-extrabold tracking-tightest text-ink">{s.value}</p>
            </Card>
          ))}
          <Card className="col-span-2 lg:col-span-4">
            <p className="eyebrow mb-3">By skill</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {r.by_skill.map((s) => (
                <div key={s.code}>
                  <div className="mb-1 flex justify-between text-sm"><span className="font-semibold text-ink">{s.name}</span><span className="text-muted">{s.correct}/{s.total}</span></div>
                  <ProgressBar value={s.correct} max={s.total} tone={s.correct / s.total >= 0.7 ? "green" : s.correct / s.total >= 0.5 ? "yellow" : "red"} label={s.name} />
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
      <section>
        <h2 className="mb-4 text-2xl">Review</h2>
        <ul className={cn("space-y-3")}>{r.items.map((item) => <ReviewItem key={item.position} item={item} />)}</ul>
      </section>
      {retryOpen && <StartPracticeModal open onClose={() => setRetryOpen(false)} available={retryIds.length} questionIds={retryIds} title="Retry incorrect questions" />}
    </div>
  );
}
