import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { VocabList } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { ButtonLink, Card, ErrorState, Pill, SkeletonCard } from "@/components/ui";
import type { CardTone } from "@/components/ui/Card";
import { WordSearch } from "@/features/vocab/WordSearch";

const TONES: CardTone[] = ["blue", "lavender", "olive", "yellow"];

function StackedProgress({ list }: { list: VocabList }) {
  const p = list.progress;
  const parts = [
    { n: p.mastered, c: "bg-[#3FA136]", l: "mastered" },
    { n: p.review, c: "bg-primary", l: "review" },
    { n: p.learning, c: "bg-yellow-line", l: "learning" },
  ];
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-pill bg-surface" role="img" aria-label={`${p.mastered} mastered, ${p.review} in review, ${p.learning} learning, ${p.new} new`}>
        {parts.map((x) => <span key={x.l} className={x.c} style={{ width: `${(x.n / list.word_count) * 100}%` }} />)}
      </div>
      <p className="mt-2 text-xs text-text">{p.mastered} mastered · {p.review} review · {p.learning} learning · {p.new} new</p>
    </div>
  );
}

export default function Vocab() {
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ["vocab", "lists"], queryFn: () => api<VocabList[]>("/vocab/lists") });
  const due = data?.reduce((n, l) => n + l.due, 0) ?? 0;
  return (
    <div>
      <PageHeader
        eyebrow="Vocabulary"
        title={<>Words that show up on the <span className="font-serif text-primary">SAT</span></>}
        action={<ButtonLink to="/vocab/review" arrow>{due ? `Review ${due} due` : "Review"}</ButtonLink>}
      >
        150 words in 6 lists with Russian and Kazakh translations. Flashcards use spaced repetition (SM-2), so each word comes back right before you would forget it.
      </PageHeader>
      <div className="mb-8 max-w-xl"><WordSearch /></div>
      {isLoading && <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <SkeletonCard key={i} />)}</div>}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        {data?.map((list, i) => (
          <Card key={list.slug} tone={TONES[i % TONES.length]} className="flex flex-col">
            <div className="mb-4 flex items-start justify-between gap-2">
              <span aria-hidden className="font-serif text-4xl font-semibold text-ink">Aa</span>
              {list.due > 0 ? <Pill tone="red" dot>{list.due} due today</Pill> : <Pill tone="ink">Level {list.level}</Pill>}
            </div>
            <h3 className="mb-2 text-xl">{list.title}</h3>
            <p className="mb-5 flex-1 text-sm text-text">{list.description}</p>
            <StackedProgress list={list} />
            <Link to={`/vocab/${list.slug}`} className="link-arrow mt-5">Open list →</Link>
          </Card>
        ))}
      </div>
      <p className="mt-8 text-xs text-muted">Kazakh translations are drafts and may contain mistakes — they still need review by a native speaker.</p>
    </div>
  );
}
