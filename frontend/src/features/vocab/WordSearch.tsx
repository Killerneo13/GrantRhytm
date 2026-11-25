import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { Word } from "@/api/types";
import { StatusPill } from "./StatusPill";

/** Нечёткий поиск слов (pg_trgm): опечатки вроде «ambigous» тоже находятся. */
export function WordSearch() {
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const id = window.setTimeout(() => setQ(input.trim()), 300);
    return () => window.clearTimeout(id);
  }, [input]);
  const { data, isFetching } = useQuery({
    queryKey: ["vocab-search", q],
    queryFn: () => api<Word[]>("/vocab/search", { query: { q } }),
    enabled: q.length >= 2,
  });
  return (
    <div className="relative">
      <input
        type="search"
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder="Search words — typos are OK (try “ambigous”)"
        aria-label="Search words"
        className="input"
      />
      {q.length >= 2 && (
        <div className="absolute z-20 mt-2 max-h-[420px] w-full overflow-y-auto rounded-card border border-line bg-surface p-2 shadow-lg">
          {isFetching && !data && <p className="p-3 text-sm text-muted">Searching…</p>}
          {data?.length === 0 && <p className="p-3 text-sm text-muted">No words found.</p>}
          {data?.map((w) => (
            <Link key={w.id} to={w.list_slug ? `/vocab/${w.list_slug}?word=${w.id}` : "/vocab"} className="block rounded-xl px-3 py-2.5 no-underline hover:bg-hero">
              <div className="flex items-center justify-between gap-2">
                <span className="font-serif text-lg font-semibold text-ink">{w.word}</span>
                <StatusPill status={w.status} due={w.is_due} />
              </div>
              <p className="text-sm text-text">{w.definition_en}</p>
              <p className="text-xs text-muted">RU: {w.translation_ru} · KZ: {w.translation_kk}</p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
