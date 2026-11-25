import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { Lesson } from "@/api/types";
import { Markdown } from "@/components/Markdown";
import { ButtonLink, ErrorState, Pill, SkeletonCard } from "@/components/ui";
import { InlineQuestion } from "@/features/lessons/InlineQuestion";
import { cn } from "@/lib/cn";

function Step({ n, title, children }: { n: string; title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-6 border-t-[1.5px] border-ink pt-8 md:grid-cols-[140px_1fr]">
      <div>
        <p className="font-display text-5xl font-extrabold tracking-tightest text-primary">{n}</p>
        <p className="mt-1 font-display text-lg font-extrabold text-ink">{title}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

export default function LessonPage() {
  const { slug = "" } = useParams();
  const { data: l, isLoading, isError, error, refetch } = useQuery({ queryKey: ["lessons", slug], queryFn: () => api<Lesson>(`/lessons/${slug}`) });
  if (isLoading) return <SkeletonCard lines={10} />;
  if (isError || !l) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  return (
    <article className="mx-auto max-w-4xl space-y-10">
      <div>
        <Link to="/lessons" className="text-sm font-semibold no-underline">← All lessons</Link>
        <div className="mt-6 flex items-start gap-5">
          <span aria-hidden className={cn("rounded-card bg-primary-soft px-4 py-3 text-4xl font-bold text-ink", l.glyph === "Aa" ? "font-serif" : "font-display")}>{l.glyph}</span>
          <div>
            <p className="eyebrow mb-2">{l.section_code === "RW" ? "Reading & Writing" : "Math"}{l.skill_name && ` · ${l.skill_name}`}</p>
            <h1 className="text-[clamp(2.2rem,5vw,3.6rem)]">{l.title}</h1>
            <p className="mt-3 text-lg text-text">{l.summary}</p>
            <div className="mt-3"><Pill tone="green" dot>{l.solved}/{l.question_count} solved</Pill></div>
          </div>
        </div>
      </div>
      <Step n="01" title="See the idea"><Markdown>{l.content_md}</Markdown></Step>
      <Step n="02" title="Try it">
        <div className="space-y-5">{l.questions.map((q, i) => <InlineQuestion key={q.id} question={q} number={i + 1} />)}</div>
      </Step>
      {l.why_md && <Step n="03" title="Understand why"><Markdown>{l.why_md}</Markdown></Step>}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-6">
        {l.prev_slug ? <Link to={`/lessons/${l.prev_slug}`} className="font-semibold no-underline">← Previous lesson</Link> : <span />}
        <div className="flex gap-3">
          {l.skill_code && <ButtonLink to={`/questions?skills=${l.skill_code}&practice=1`} variant="secondary">Practice more</ButtonLink>}
          {l.next_slug && <ButtonLink to={`/lessons/${l.next_slug}`} arrow>Next lesson</ButtonLink>}
        </div>
      </div>
    </article>
  );
}
