import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { ReviewResult, Word } from "@/api/types";
import { Button, EmptyState, Pill, ProgressBar, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import { StatusPill } from "./StatusPill";

const GRADES = [
  { grade: 1, label: "Again", key: "1", tone: "border-red text-red" },
  { grade: 3, label: "Hard", key: "2", tone: "border-yellow-line text-yellow-ink" },
  { grade: 4, label: "Good", key: "3", tone: "border-primary text-primary" },
  { grade: 5, label: "Easy", key: "4", tone: "border-[#3FA136] text-green-ink" },
] as const;

/** Флеш-карты: переворот по клику/пробелу, оценка Again/Hard/Good/Easy (клавиши 1–4) → POST /vocab/review (SM-2). */
export function Flashcards({ words, onDone, emptyText }: { words: Word[]; onDone?: () => void; emptyText?: string }) {
  const queryClient = useQueryClient();
  const [deck] = useState(words);
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [last, setLast] = useState<ReviewResult | null>(null);
  const [reviewed, setReviewed] = useState(0);
  const card = deck[index];

  const grade = useMutation({
    mutationFn: (g: number) => api<ReviewResult>("/vocab/review", { method: "POST", body: { word_id: card.id, grade: g } }),
    onSuccess: (result) => {
      setLast(result);
      setReviewed((n) => n + 1);
      if (result.xp_awarded) toast.success(`+${result.xp_awarded} XP`);
      setFlipped(false);
      setIndex((i) => i + 1);
      queryClient.invalidateQueries({ queryKey: ["vocab"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!card || (e.target as HTMLElement)?.tagName === "INPUT") return;
      if (e.key === " ") {
        e.preventDefault();
        setFlipped((f) => !f);
      }
      const g = GRADES.find((x) => x.key === e.key);
      if (g && flipped && !grade.isPending) grade.mutate(g.grade);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [card, flipped, grade]);

  if (deck.length === 0) return <EmptyState title="Nothing to review" glyph="Aa">{emptyText ?? "No words here yet."}</EmptyState>;
  if (!card) {
    return (
      <EmptyState title="Session complete" glyph="✓" action={onDone && <Button arrow onClick={onDone}>Done</Button>}>
        You reviewed {reviewed} word{reviewed === 1 ? "" : "s"}. Words come back when they are due — that is how spaced repetition works.
      </EmptyState>
    );
  }

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-3 flex items-center justify-between text-sm text-muted">
        <span>Card {index + 1} of {deck.length}</span>
        {last && <span>Last: next review in {last.interval_days} day{last.interval_days === 1 ? "" : "s"}</span>}
      </div>
      <ProgressBar value={index} max={deck.length} className="mb-5" label="Deck progress" />
      <button
        type="button"
        onClick={() => setFlipped(!flipped)}
        aria-label={flipped ? "Show word" : "Show meaning"}
        className="block w-full [perspective:1200px]"
      >
        <div className={cn("relative h-[400px] w-full transition-transform sm:h-[340px] duration-500 [transform-style:preserve-3d]", flipped && "[transform:rotateY(180deg)]")}>
          <div className="card-accent absolute inset-0 flex flex-col items-center justify-center p-8 [backface-visibility:hidden]">
            <StatusPill status={card.status} due={card.is_due} />
            <p className="mt-4 font-serif text-5xl font-semibold text-ink">{card.word}</p>
            <p className="mt-2 text-muted">{card.part_of_speech}</p>
            <p className="mt-8 text-xs text-muted">Click or press Space to flip</p>
          </div>
          <div className="card-accent absolute inset-0 flex flex-col overflow-y-auto p-7 text-left [backface-visibility:hidden] [transform:rotateY(180deg)]">
            <p className="font-serif text-2xl font-semibold text-ink">{card.word} <span className="font-sans text-sm font-normal text-muted">{card.part_of_speech}</span></p>
            <p className="mt-3 text-lg text-ink">{card.definition_en}</p>
            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              <p className="rounded-xl bg-hero px-3 py-2 text-sm"><span className="eyebrow mr-2">RU</span>{card.translation_ru}</p>
              <p className="rounded-xl bg-hero px-3 py-2 text-sm"><span className="eyebrow mr-2">KZ</span>{card.translation_kk}</p>
            </div>
            {card.example_sentence && <p className="mt-4 italic text-text">“{card.example_sentence}”</p>}
            {card.synonyms.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-1.5">{card.synonyms.map((s) => <Pill key={s} tone="lavender">{s}</Pill>)}</div>
            )}
          </div>
        </div>
      </button>
      <div className="mt-6 grid grid-cols-4 gap-2" aria-label="Grade your recall">
        {GRADES.map((g) => (
          <button
            key={g.grade}
            type="button"
            disabled={!flipped || grade.isPending}
            onClick={() => grade.mutate(g.grade)}
            className={cn("rounded-pill border-[1.5px] bg-surface px-2 py-2.5 text-sm font-bold transition disabled:opacity-40", g.tone)}
          >
            {g.label} <span className="hidden text-xs font-normal opacity-60 sm:inline">({g.key})</span>
          </button>
        ))}
      </div>
      <p className="mt-3 text-center text-xs text-muted">Flip the card first, then rate how well you remembered it.</p>
    </div>
  );
}
