import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { QuizData } from "@/api/types";
import { Button, EmptyState, ErrorState, ProgressBar, SkeletonCard } from "@/components/ui";
import { cn } from "@/lib/cn";

/** Квиз «выберите определение». Ответ тоже идёт в SM-2: верно → Good (4), неверно → Again (1). */
export function Quiz({ slug }: { slug: string }) {
  const queryClient = useQueryClient();
  const [round, setRound] = useState(0);
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["vocab-quiz", slug, round],
    queryFn: () => api<QuizData>("/vocab/quiz", { query: { list: slug, n: 10 } }),
    staleTime: Infinity,
  });
  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const record = useMutation({
    mutationFn: (v: { word_id: number; grade: number }) => api("/vocab/review", { method: "POST", body: v }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["vocab"] }),
  });

  if (isLoading) return <SkeletonCard lines={5} />;
  if (isError || !data) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const q = data.questions[index];
  if (!q) {
    return (
      <EmptyState
        title={`${score} / ${data.questions.length} correct`}
        glyph="✦"
        action={<Button arrow onClick={() => { setRound(round + 1); setIndex(0); setScore(0); setPicked(null); }}>New quiz</Button>}
      >
        Your answers were saved to spaced repetition: correct words come back later, missed ones tomorrow.
      </EmptyState>
    );
  }

  const choose = (wordId: number) => {
    if (picked !== null) return;
    setPicked(wordId);
    const ok = wordId === q.word_id;
    if (ok) setScore(score + 1);
    record.mutate({ word_id: q.word_id, grade: ok ? 4 : 1 });
  };

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-3 flex justify-between text-sm text-muted"><span>Question {index + 1} of {data.questions.length}</span><span>Score {score}</span></div>
      <ProgressBar value={index} max={data.questions.length} className="mb-6" label="Quiz progress" />
      <p className="eyebrow mb-2">Which definition matches</p>
      <h2 className="mb-1 font-serif text-4xl font-semibold tracking-normal">{q.word}</h2>
      <p className="mb-2 text-muted">{q.part_of_speech}</p>
      {q.example_sentence && <p className="mb-6 italic text-text">“{q.example_sentence}”</p>}
      <div className="space-y-3">
        {q.options.map((o) => {
          const correct = picked !== null && o.word_id === q.word_id;
          const wrong = picked === o.word_id && o.word_id !== q.word_id;
          return (
            <button
              key={o.word_id}
              type="button"
              onClick={() => choose(o.word_id)}
              className={cn(
                "w-full rounded-2xl border-[1.5px] bg-surface px-4 py-3 text-left text-ink transition",
                picked === null && "border-line hover:border-ink",
                correct && "border-[#3FA136] bg-[#E4F6E1]",
                wrong && "border-red bg-red-soft",
                picked !== null && !correct && !wrong && "border-line opacity-60",
              )}
            >
              {o.definition}
            </button>
          );
        })}
      </div>
      {picked !== null && (
        <div className="mt-6 flex justify-end">
          <Button arrow onClick={() => { setIndex(index + 1); setPicked(null); }}>Next</Button>
        </div>
      )}
    </div>
  );
}
