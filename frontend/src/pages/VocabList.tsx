import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { Word, WordStatus } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { DataTable, ErrorState, SkeletonCard, Tabs, type Column } from "@/components/ui";
import { Flashcards } from "@/features/vocab/Flashcards";
import { Quiz } from "@/features/vocab/Quiz";
import { StatusPill } from "@/features/vocab/StatusPill";
import { cn } from "@/lib/cn";

type Mode = "words" | "flashcards" | "quiz";

export default function VocabList() {
  const { slug = "" } = useParams();
  const [params] = useSearchParams();
  const highlight = Number(params.get("word")) || null;
  const [mode, setMode] = useState<Mode>((params.get("mode") as Mode) || "words");
  const [status, setStatus] = useState<"" | WordStatus>("");
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["vocab", "list", slug, status],
    queryFn: () => api<{ list: { title: string; description: string | null; word_count: number; due: number }; words: Word[] }>(
      `/vocab/lists/${slug}/words`, { query: { status: status || undefined } }),
  });

  useEffect(() => {
    if (highlight) document.getElementById(`word-${highlight}`)?.scrollIntoView({ block: "center" });
  }, [highlight, data]);

  const columns: Column<Word>[] = [
    { key: "w", header: "Word", cell: (w) => <span id={`word-${w.id}`} className="font-serif text-lg font-semibold">{w.word}</span> },
    { key: "p", header: "POS", cell: (w) => <span className="text-sm text-muted">{w.part_of_speech}</span>, hideOnMobile: true },
    { key: "d", header: "Definition", cell: (w) => <span className="text-sm">{w.definition_en}</span> },
    { key: "ru", header: "RU", cell: (w) => <span className="text-sm">{w.translation_ru}</span>, hideOnMobile: true },
    { key: "kk", header: "KZ", cell: (w) => <span className="text-sm">{w.translation_kk}</span>, hideOnMobile: true },
    { key: "s", header: "Status", cell: (w) => <StatusPill status={w.status} due={w.is_due} /> },
  ];

  // Для флеш-карт: сначала слова «к повторению» и новые, потом остальные.
  const deck = data ? [...data.words].sort((a, b) => Number(b.is_due || b.status === "new") - Number(a.is_due || a.status === "new")) : [];

  return (
    <div>
      <Link to="/vocab" className="text-sm font-semibold no-underline">← All lists</Link>
      <PageHeader eyebrow="Vocabulary list" title={data?.list.title ?? (isError ? "List unavailable" : "…")}>
        {data?.list.description}
      </PageHeader>
      <Tabs
        label="Mode"
        className="mb-6"
        value={mode}
        onChange={setMode}
        items={[{ value: "words", label: "Words" }, { value: "flashcards", label: "Flashcards" }, { value: "quiz", label: "Quiz" }]}
      />
      {isLoading && <SkeletonCard lines={8} />}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      {data && mode === "words" && (
        <>
          <div className="mb-4 flex flex-wrap gap-1.5">
            {(["", "new", "learning", "review", "mastered"] as const).map((s) => (
              <button key={s || "all"} type="button" aria-pressed={status === s} onClick={() => setStatus(s)}
                className={cn("rounded-pill px-3 py-1 text-sm font-semibold", status === s ? "bg-primary-soft text-primary" : "bg-hero text-ink")}>
                {s ? s[0].toUpperCase() + s.slice(1) : "All"}
              </button>
            ))}
          </div>
          <DataTable caption="Words" columns={columns} rows={data.words} rowKey={(w) => w.id} empty={<p className="text-muted">No words with this status.</p>} />
        </>
      )}
      {data && mode === "flashcards" && !status && <Flashcards key={slug} words={deck} />}
      {data && mode === "flashcards" && status && <p className="text-muted">Clear the status filter on the Words tab to study the whole list.</p>}
      {mode === "quiz" && <Quiz slug={slug} />}
    </div>
  );
}
