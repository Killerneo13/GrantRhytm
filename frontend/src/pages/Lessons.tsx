import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { LessonCard } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Card, ErrorState, Pill, ProgressBar, SkeletonCard } from "@/components/ui";
import type { CardTone } from "@/components/ui/Card";
import { cn } from "@/lib/cn";

const TONES: CardTone[] = ["blue", "lavender", "olive", "yellow"];

export default function Lessons() {
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ["lessons"], queryFn: () => api<LessonCard[]>("/lessons") });
  return (
    <div>
      <PageHeader eyebrow="Lessons" title="One skill at a time">
        Each lesson has three steps: see the rule, try a few questions, then understand the traps.
      </PageHeader>
      {isLoading && <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-4">{Array.from({ length: 8 }).map((_, i) => <SkeletonCard key={i} />)}</div>}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {data?.map((l, i) => (
          <Card key={l.slug} tone={TONES[i % 4]} className="flex flex-col">
            <div className="mb-5 flex items-start justify-between gap-2">
              <span aria-hidden className={cn("text-4xl font-bold text-ink", l.glyph === "Aa" ? "font-serif" : "font-display")}>{l.glyph}</span>
              {l.solved === l.question_count ? <Pill tone="green" dot>Done</Pill> : l.solved > 0 ? <Pill tone="yellow" dot>In progress</Pill> : <Pill tone="ink" dot>New</Pill>}
            </div>
            <h3 className="mb-2 text-xl">{l.title}</h3>
            <p className="mb-4 flex-1 text-sm text-text">{l.summary}</p>
            <p className="mb-1.5 text-xs text-muted">{l.solved}/{l.question_count} questions solved{l.skill_accuracy_pct !== null && ` · skill accuracy ${Math.round(l.skill_accuracy_pct)}%`}</p>
            <ProgressBar value={l.solved} max={l.question_count} tone="green" label={`${l.title} progress`} className="mb-4 bg-surface" />
            <Link to={`/lessons/${l.slug}`} className="link-arrow">Explore →</Link>
          </Card>
        ))}
      </div>
    </div>
  );
}
