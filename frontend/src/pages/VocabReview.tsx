import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { Word } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { ErrorState, SkeletonCard } from "@/components/ui";
import { Flashcards } from "@/features/vocab/Flashcards";

export default function VocabReview() {
  const navigate = useNavigate();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["vocab", "due"],
    queryFn: () => api<Word[]>("/vocab/review/due", { query: { limit: 50 } }),
    staleTime: Infinity,
  });
  return (
    <div>
      <Link to="/vocab" className="text-sm font-semibold no-underline">← Vocabulary</Link>
      <PageHeader eyebrow="Spaced repetition" title="Review due">
        Every word whose review date has come, across all lists. Rate honestly — the schedule adapts to you.
      </PageHeader>
      {isLoading && <SkeletonCard lines={6} />}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      {data && <Flashcards words={data} onDone={() => navigate("/vocab")} emptyText="No words are due right now. Open a list to learn new ones." />}
    </div>
  );
}
