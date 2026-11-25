import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError, errorMessage } from "@/api/client";
import type { AnswerResult, PracticeSession, SessionResults } from "@/api/types";
import { NavigatorModal, QuestionGrid, type NavItem } from "@/components/player/Navigator";
import { PlayerShell } from "@/components/player/PlayerShell";
import { QuestionView } from "@/components/player/QuestionView";
import { Timer } from "@/components/player/Timer";
import { Button, ErrorState, Modal, toast } from "@/components/ui";
import { FullPageLoader } from "@/features/auth/guards";
import { usePlayerUi } from "@/features/player/playerUiStore";
import { usePlayerHotkeys } from "@/features/player/useHotkeys";
import { useAuth } from "@/features/auth/authStore";
import { Feedback } from "./QuestionPage";

const MODE_TITLE = { practice: "Practice", timed: "Timed practice", mistakes_review: "Mistakes review" } as const;

export default function PracticePlayer() {
  const { id } = useParams();
  const sessionId = Number(id);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuth((s) => s.user);
  const { marked, timerHidden, setTimerHidden } = usePlayerUi();
  const [drafts, setDrafts] = useState<Record<number, { selected: string | null; spr: string }>>({});
  const [navOpen, setNavOpen] = useState(false);
  const [finishOpen, setFinishOpen] = useState(false);
  const shownAt = useRef(Date.now());

  const key = ["practice", sessionId];
  const { data: session, isLoading, isError, error, refetch } = useQuery({
    queryKey: key,
    queryFn: () => api<PracticeSession>(`/practice-sessions/${sessionId}`),
  });

  const index = Math.min(Math.max(Number(params.get("n") ?? 1) - 1, 0), (session?.question_count ?? 1) - 1);
  const item = session?.items[index];
  const qid = item?.question.id ?? 0;
  const draft = drafts[qid] ?? { selected: item?.answer?.selected_label ?? null, spr: item?.answer?.spr_response ?? "" };
  const setDraft = (patch: Partial<typeof draft>) => setDrafts({ ...drafts, [qid]: { ...draft, ...patch } });

  useEffect(() => {
    shownAt.current = Date.now();
  }, [qid]);

  const goTo = useCallback(
    (i: number) => session && i >= 0 && i < session.question_count && setParams({ n: String(i + 1) }, { replace: true }),
    [session, setParams],
  );

  const finish = useMutation({
    mutationFn: () => api<SessionResults>(`/practice-sessions/${sessionId}/finish`, { method: "POST" }),
    onSuccess: (results) => {
      queryClient.setQueryData(["practice-results", sessionId], results);
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      navigate(`/practice/${sessionId}/results`, { replace: true });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const submit = useMutation({
    mutationFn: () =>
      api<AnswerResult>(`/practice-sessions/${sessionId}/answers`, {
        method: "POST",
        body: {
          question_id: qid,
          ...(item?.question.qtype === "mcq" ? { selected_label: draft.selected } : { spr_response: draft.spr }),
          time_spent_ms: Date.now() - shownAt.current,
        },
      }),
    onSuccess: (result) => {
      if (result.xp_awarded) toast.success(`+${result.xp_awarded} XP`);
      queryClient.invalidateQueries({ queryKey: key });
      if (session?.mode === "timed" && index < (session?.question_count ?? 0) - 1) goTo(index + 1);
    },
    onError: (e) => {
      if (e instanceof ApiError && e.code === "time_up") navigate(`/practice/${sessionId}/results`, { replace: true });
      else toast.error(errorMessage(e));
    },
  });

  const navItems: NavItem[] = useMemo(
    () => session?.items.map((it) => ({
      number: it.position,
      answered: Boolean(it.answer),
      marked: Boolean(marked[`practice-${sessionId}:${it.question.id}`]),
      correct: it.answer?.is_correct ?? null,
    })) ?? [],
    [session, marked, sessionId],
  );

  const answered = Boolean(item?.answer);
  const canSubmit = !answered && (item?.question.qtype === "mcq" ? Boolean(draft.selected) : draft.spr.trim().length > 0);
  usePlayerHotkeys({
    enabled: Boolean(item),
    onChoice: (label) => !answered && item?.question.qtype === "mcq" && setDraft({ selected: label }),
    onEnter: () => (canSubmit ? submit.mutate() : goTo(index + 1)),
    onPrev: () => goTo(index - 1),
    onNext: () => goTo(index + 1),
  });

  if (isLoading) return <FullPageLoader />;
  if (isError || !session) return <div className="container-page py-16"><ErrorState message={errorMessage(error)} onRetry={() => refetch()} /></div>;
  if (session.status !== "active") return <Navigate to={`/practice/${sessionId}/results`} replace />;
  if (!item) return null;

  const isMath = item.question.skill.section_code === "MATH";
  const unanswered = navItems.filter((n) => !n.answered).length;
  const isLast = index === session.question_count - 1;

  return (
    <PlayerShell
      title={MODE_TITLE[session.mode]}
      subtitle={`${item.question.skill.section_code === "RW" ? "Reading and Writing" : "Math"} · ${item.question.skill.name}`}
      isMath={isMath}
      exitTo="/questions"
      timer={
        <Timer
          mode={session.remaining_sec !== null ? "countdown" : "elapsed"}
          seconds={session.remaining_sec ?? Math.max(0, (Date.now() - new Date(session.started_at).getTime()) / 1000)}
          onExpire={() => finish.mutate()}
          hidden={timerHidden}
          onToggle={() => setTimerHidden(!timerHidden)}
        />
      }
      bottomLeft={user?.full_name}
      bottomCenter={
        <button type="button" onClick={() => setNavOpen(true)} className="rounded-lg bg-ink px-3 py-1.5 text-sm font-semibold text-white">
          Question {index + 1} of {session.question_count} ▾
        </button>
      }
      bottomRight={
        <>
          <Button size="sm" variant="secondary" disabled={index === 0} onClick={() => goTo(index - 1)}>Back</Button>
          {!answered ? (
            <Button size="sm" disabled={!canSubmit} loading={submit.isPending} onClick={() => submit.mutate()}>
              {session.mode === "timed" ? "Submit" : "Check"}
            </Button>
          ) : isLast ? (
            <Button size="sm" onClick={() => setFinishOpen(true)}>Finish</Button>
          ) : (
            <Button size="sm" onClick={() => goTo(index + 1)}>Next</Button>
          )}
        </>
      }
    >
      <div className="mx-auto max-w-6xl">
        <QuestionView
          key={item.question.id}
          question={item.question}
          number={item.position}
          storeKey={`practice-${sessionId}:${item.question.id}`}
          selected={draft.selected}
          onSelect={(label) => !answered && setDraft({ selected: label })}
          spr={draft.spr}
          onSpr={(v) => setDraft({ spr: v })}
          reveal={item.reveal}
          isCorrect={item.answer?.is_correct}
          locked={answered}
        />
        <div className="mx-auto max-w-3xl">
          {item.answer && item.reveal && <Feedback result={{ is_correct: Boolean(item.answer.is_correct), explanation_html: item.reveal.explanation_html }} />}
          {item.answer && !item.reveal && (
            <p className="mt-6 rounded-input bg-hero px-4 py-3 text-sm text-text">Answer saved. Results and explanations appear when you finish.</p>
          )}
          <div className="mt-8 flex justify-end">
            <Button variant="secondary" size="sm" onClick={() => setFinishOpen(true)}>Finish session</Button>
          </div>
        </div>
      </div>

      <NavigatorModal open={navOpen} onClose={() => setNavOpen(false)} items={navItems} current={index} onJump={goTo} title="Questions" />
      <Modal
        open={finishOpen}
        onClose={() => setFinishOpen(false)}
        title="Check your work"
        wide
        footer={
          <>
            <Button variant="ghost" onClick={() => setFinishOpen(false)}>Keep working</Button>
            <Button arrow loading={finish.isPending} onClick={() => finish.mutate()}>Finish and see results</Button>
          </>
        }
      >
        <p className="mb-4 text-text">
          {unanswered === 0 ? "You have answered every question." : `${unanswered} question${unanswered === 1 ? " is" : "s are"} still unanswered and will count as incorrect.`}
        </p>
        <QuestionGrid items={navItems} current={index} onJump={(i) => { goTo(i); setFinishOpen(false); }} />
      </Modal>
    </PlayerShell>
  );
}
