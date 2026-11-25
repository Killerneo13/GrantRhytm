import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { CheckResult, QuestionDetail } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { PlayerShell } from "@/components/player/PlayerShell";
import { QuestionView } from "@/components/player/QuestionView";
import { Button, DifficultyBadge, ErrorState, Pill, Textarea, toast } from "@/components/ui";
import { FullPageLoader } from "@/features/auth/guards";
import { usePlayerHotkeys } from "@/features/player/useHotkeys";
import { filtersToQuery, readFilters, selectionParams } from "@/features/questions/filters";
import { cn } from "@/lib/cn";
import { formatDateTime, pct } from "@/lib/format";

interface Neighbors { prev_id: number | null; next_id: number | null; position: number | null; total: number }

function NoteEditor({ questionId, initial }: { questionId: number; initial: string | null }) {
  const [body, setBody] = useState(initial ?? "");
  const save = useMutation({
    mutationFn: () => api(`/questions/${questionId}/note`, { method: "PUT", body: { body } }),
    onSuccess: () => toast.success(body.trim() ? "Note saved" : "Note removed"),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div className="space-y-2">
      <Textarea label="My note" placeholder="What should you remember next time?" maxLength={5000} value={body} onChange={(e) => setBody(e.target.value)} />
      <Button size="sm" variant="secondary" loading={save.isPending} onClick={() => save.mutate()}>Save note</Button>
    </div>
  );
}

export function Feedback({ result }: { result: Pick<CheckResult, "is_correct" | "explanation_html"> & { xp_awarded?: number } }) {
  return (
    <div className={cn("mt-6 rounded-card border-[1.5px] p-5", result.is_correct ? "border-[#3FA136] bg-[#F1FAEF]" : "border-red bg-red-soft")}>
      <p className="mb-2 font-display text-xl font-extrabold text-ink">
        {result.is_correct ? "Correct!" : "Not quite."}
        {result.xp_awarded ? <span className="ml-2 text-base text-green-ink">+{result.xp_awarded} XP</span> : null}
      </p>
      {result.explanation_html && (
        <div className="callout mt-3 bg-surface">
          <p className="eyebrow mb-1">✦ Explanation</p>
          <HtmlContent html={result.explanation_html} />
        </div>
      )}
    </div>
  );
}

export default function QuestionPage() {
  const { id } = useParams();
  const questionId = Number(id);
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const selection = selectionParams(params);
  const [selected, setSelected] = useState<string | null>(null);
  const [spr, setSpr] = useState("");
  const [result, setResult] = useState<CheckResult | null>(null);
  const [startedAt, setStartedAt] = useState(Date.now());

  const question = useQuery({ queryKey: ["question", questionId], queryFn: () => api<QuestionDetail>(`/questions/${questionId}`) });
  const neighbors = useQuery({
    queryKey: ["neighbors", questionId, selection],
    queryFn: () => api<Neighbors>(`/questions/${questionId}/neighbors`, { query: { ...filtersToQuery(readFilters(params)), sort: params.get("sort") ?? undefined } }),
  });

  useEffect(() => {
    setSelected(null);
    setSpr("");
    setResult(null);
    setStartedAt(Date.now());
  }, [questionId]);

  const check = useMutation({
    mutationFn: () =>
      api<CheckResult>(`/questions/${questionId}/check`, {
        method: "POST",
        body: { ...(question.data?.qtype === "mcq" ? { selected_label: selected } : { spr_response: spr }), time_spent_ms: Date.now() - startedAt },
      }),
    onSuccess: (data) => {
      setResult(data);
      if (data.xp_awarded) toast.success(`+${data.xp_awarded} XP`);
      queryClient.invalidateQueries({ queryKey: ["questions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const bookmark = useMutation({
    mutationFn: (on: boolean) => api(`/questions/${questionId}/bookmark`, { method: on ? "POST" : "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["question", questionId] });
      queryClient.invalidateQueries({ queryKey: ["questions"] });
    },
  });

  const canCheck = !result && (question.data?.qtype === "mcq" ? Boolean(selected) : spr.trim().length > 0);
  const go = useCallback((target: number | null | undefined) => target && navigate(`/questions/${target}${selection}`), [navigate, selection]);
  usePlayerHotkeys({
    onChoice: (label) => !result && question.data?.qtype === "mcq" && setSelected(label),
    onEnter: () => (canCheck ? check.mutate() : result && go(neighbors.data?.next_id)),
    onPrev: () => go(neighbors.data?.prev_id),
    onNext: () => go(neighbors.data?.next_id),
  });

  if (question.isLoading) return <FullPageLoader />;
  if (question.isError || !question.data) {
    return <div className="container-page py-16"><ErrorState message={errorMessage(question.error)} onRetry={() => question.refetch()} /></div>;
  }
  const q = question.data;
  const n = neighbors.data;

  return (
    <PlayerShell
      title={q.skill.section_code === "RW" ? "Reading and Writing" : "Math"}
      subtitle={`${q.skill.domain_name} · ${q.skill.name}`}
      isMath={q.skill.section_code === "MATH"}
      exitTo={`/questions${selection}`}
      exitLabel="← Bank"
      timer={<DifficultyBadge difficulty={q.difficulty} />}
      bottomLeft={n?.position ? `${n.position} of ${n.total} in this selection` : q.external_id ?? `#${q.id}`}
      bottomCenter={
        <Button size="sm" variant="secondary" onClick={() => bookmark.mutate(!q.bookmarked)} aria-pressed={q.bookmarked}>
          {q.bookmarked ? "★ Bookmarked" : "☆ Bookmark"}
        </Button>
      }
      bottomRight={
        <>
          <Button size="sm" variant="secondary" disabled={!n?.prev_id} onClick={() => go(n?.prev_id)}>Back</Button>
          {result ? (
            <Button size="sm" disabled={!n?.next_id} onClick={() => go(n?.next_id)}>Next</Button>
          ) : (
            <Button size="sm" disabled={!canCheck} loading={check.isPending} onClick={() => check.mutate()}>Check</Button>
          )}
        </>
      }
    >
      <div className="mx-auto max-w-6xl">
        <div className="mb-5 flex flex-wrap items-center gap-2 text-sm">
          <span className="font-mono text-xs text-muted">{q.external_id ?? `#${q.id}`}</span>
          {q.last_attempt && (
            <Pill tone={q.last_attempt.is_correct ? "green" : "red"} dot>
              Last time {q.last_attempt.is_correct ? "correct" : "incorrect"} · {formatDateTime(q.last_attempt.attempted_at)}
            </Pill>
          )}
          {result && <Pill tone="neutral">{pct(result.accuracy_pct)} of {result.attempts} answers are correct</Pill>}
        </div>
        <QuestionView
          question={q}
          number={n?.position ?? 1}
          storeKey={`bank:${q.id}`}
          selected={selected}
          onSelect={(label) => !result && setSelected(label)}
          spr={spr}
          onSpr={setSpr}
          reveal={result}
          isCorrect={result?.is_correct}
          locked={Boolean(result)}
          showMark={false}
        />
        <div className="mx-auto max-w-3xl">
          {result && <Feedback result={result} />}
          {result && (
            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Button variant="secondary" size="sm" onClick={() => { setResult(null); setSelected(null); setSpr(""); setStartedAt(Date.now()); }}>
                Try again
              </Button>
              <Link to={`/questions?skills=${q.skill.code}`} className="text-sm font-semibold">More {q.skill.name} →</Link>
            </div>
          )}
          <div className="mt-8 border-t border-line pt-6">
            <NoteEditor key={q.id} questionId={q.id} initial={q.note} />
          </div>
          <p className="mt-6 text-xs text-muted">Shortcuts: A–D choose · Enter check / next · ← → previous / next</p>
        </div>
      </div>
    </PlayerShell>
  );
}
