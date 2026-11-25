import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { SubmitModuleResult, TestCurrent } from "@/api/types";
import { NavigatorModal, QuestionGrid, type NavItem } from "@/components/player/Navigator";
import { PlayerShell } from "@/components/player/PlayerShell";
import { QuestionView } from "@/components/player/QuestionView";
import { Timer } from "@/components/player/Timer";
import { Button, ErrorState, Modal, toast } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";
import { FullPageLoader } from "@/features/auth/guards";
import { usePlayerUi } from "@/features/player/playerUiStore";
import { usePlayerHotkeys } from "@/features/player/useHotkeys";
import { useTestStore } from "@/features/tests/testStore";
import { formatDuration } from "@/lib/format";

function BreakScreen({ current, onContinue, loading }: { current: TestCurrent; onContinue: () => void; loading: boolean }) {
  const info = current.break_info!;
  const [left, setLeft] = useState(info.remaining_sec);
  useEffect(() => {
    const started = Date.now();
    const id = window.setInterval(() => setLeft(Math.max(0, info.remaining_sec - (Date.now() - started) / 1000)), 500);
    return () => window.clearInterval(id);
  }, [info.remaining_sec]);
  return (
    <div className="flex min-h-screen items-center justify-center bg-hero px-4">
      <div className="card-accent w-full max-w-lg p-8 text-center">
        <p className="eyebrow mb-2">{current.title}</p>
        <h1 className="mb-3 text-4xl">Take a break</h1>
        <p className="mb-6 text-text">Reading and Writing is done. Stretch, drink some water. {info.next_section} starts when you are ready.</p>
        <p className="mb-1 font-mono text-6xl font-bold tabular-nums text-ink" aria-live="off">{formatDuration(left)}</p>
        <p className="mb-8 text-sm text-muted">{left > 0 ? "Break time remaining" : "The break is over"}</p>
        <Button size="lg" arrow loading={loading} onClick={onContinue}>{left > 0 ? "Skip break and continue" : "Resume testing"}</Button>
      </div>
    </div>
  );
}

export default function TestPlayer() {
  const { attemptId } = useParams();
  const id = Number(attemptId);
  const navigate = useNavigate();
  const user = useAuth((s) => s.user);
  const { timerHidden, setTimerHidden } = usePlayerUi();
  const { current, index, answers, saving, saveError, load, goTo, update, flushTime } = useTestStore();
  const [navOpen, setNavOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const initial = useQuery({
    queryKey: ["test-current", id],
    queryFn: () => api<TestCurrent>(`/test-attempts/${id}/current`),
    gcTime: 0,
  });
  useEffect(() => {
    if (initial.data) load(initial.data);
  }, [initial.data, load]);

  const submit = useMutation({
    mutationFn: () => {
      flushTime();
      return api<SubmitModuleResult>(`/test-attempts/${id}/submit-module`, {
        method: "POST",
        body: { module_attempt_id: current?.module?.module_attempt_id },
      });
    },
    onSuccess: (result) => {
      setConfirmOpen(false);
      if (result.next === "finished") {
        navigate(`/tests/${id}/report`, { replace: true });
        return;
      }
      load(result.current);
      if (result.next === "module") toast.info(`Module ${result.current.module?.module_no} of ${result.current.module?.section_name} started`);
    },
    onError: async (e) => {
      toast.error(errorMessage(e));
      load(await api<TestCurrent>(`/test-attempts/${id}/current`));   // сервер — источник истины
    },
  });

  const resume = useMutation({
    mutationFn: () => api<TestCurrent>(`/test-attempts/${id}/continue`, { method: "POST" }),
    onSuccess: (c) => load(c),
    onError: (e) => toast.error(errorMessage(e)),
  });

  const module = current?.attempt_id === id ? current.module : null;
  const total = module?.questions.length ?? 0;
  const onReview = index >= total;                       // экран «Check your work» после последнего вопроса
  const item = module?.questions[Math.min(index, total - 1)];
  const answer = item ? answers[item.question.id] : undefined;

  const navItems: NavItem[] = useMemo(
    () => module?.questions.map(({ position, question }) => {
      const a = answers[question.id];
      return { number: position, answered: Boolean(a?.selected || a?.spr.trim()), marked: Boolean(a?.flagged) };
    }) ?? [],
    [module, answers],
  );

  usePlayerHotkeys({
    enabled: Boolean(item) && !onReview,
    onChoice: (label) => item?.question.qtype === "mcq" && update(item.question.id, { selected: label }),
    onEnter: () => goTo(index + 1),
    onPrev: () => index > 0 && goTo(index - 1),
    onNext: () => index < total && goTo(index + 1),
  });

  if (initial.isLoading || (!current && !initial.isError)) return <FullPageLoader />;
  if (initial.isError) return <div className="container-page py-16"><ErrorState message={errorMessage(initial.error)} onRetry={() => initial.refetch()} /></div>;
  if (!current || current.attempt_id !== id) return <FullPageLoader />;
  if (current.stage === "finished") return <Navigate to={`/tests/${id}/report`} replace />;
  if (current.stage === "break") return <BreakScreen current={current} onContinue={() => resume.mutate()} loading={resume.isPending} />;
  if (!module || !item) return <FullPageLoader />;

  const unanswered = navItems.filter((n) => !n.answered).length;
  const flagged = navItems.filter((n) => n.marked).length;

  return (
    <PlayerShell
      title={`Section ${module.section_code === "RW" ? 1 : 2}, Module ${module.module_no}: ${module.section_name}`}
      subtitle={`${current.title} · module ${module.index} of ${module.total_modules}`}
      isMath={module.section_code === "MATH"}
      exitTo="/tests"
      exitLabel="Save & exit"
      timer={
        <Timer
          key={module.module_attempt_id}
          mode="countdown"
          seconds={module.remaining_sec}
          hidden={timerHidden}
          onToggle={() => setTimerHidden(!timerHidden)}
          onExpire={() => !submit.isPending && submit.mutate()}
        />
      }
      bottomLeft={saveError ? <span className="text-red">Not saved: {saveError}</span> : saving ? "Saving…" : user?.full_name}
      bottomCenter={
        <button type="button" onClick={() => setNavOpen(true)} className="rounded-lg bg-ink px-3 py-1.5 text-sm font-semibold text-white">
          {onReview ? "Check your work" : `Question ${index + 1} of ${total}`} ▾
        </button>
      }
      bottomRight={
        <>
          <Button size="sm" variant="secondary" disabled={index === 0} onClick={() => goTo(index - 1)}>Back</Button>
          {onReview
            ? <Button size="sm" onClick={() => setConfirmOpen(true)}>Submit module</Button>
            : <Button size="sm" onClick={() => goTo(index + 1)}>Next</Button>}
        </>
      }
    >
      {onReview ? (
        <div className="mx-auto max-w-3xl text-center">
          <p className="eyebrow mb-2">Check your work</p>
          <h1 className="mb-3 text-4xl">Review before you submit</h1>
          <p className="mb-8 text-text">
            {unanswered ? `${unanswered} unanswered` : "All questions answered"} · {flagged} marked for review. Click a number to go back to it.
            After you submit this module, you cannot return to it.
          </p>
          <div className="card mx-auto p-6 text-left"><QuestionGrid items={navItems} current={-1} onJump={goTo} /></div>
        </div>
      ) : (
        <div className="mx-auto max-w-6xl">
          <QuestionView
            key={item.question.id}
            question={item.question}
            number={item.position}
            storeKey={`test-${id}:${item.question.id}`}
            selected={answer?.selected ?? null}
            onSelect={(label) => update(item.question.id, { selected: label })}
            spr={answer?.spr ?? ""}
            onSpr={(v) => update(item.question.id, { spr: v }, false)}
            marked={answer?.flagged ?? false}
            onToggleMark={() => update(item.question.id, { flagged: !answer?.flagged })}
          />
        </div>
      )}

      <NavigatorModal
        open={navOpen}
        onClose={() => setNavOpen(false)}
        items={navItems}
        current={index}
        onJump={goTo}
        title={`${module.section_name} · Module ${module.module_no}`}
        footer={<Button variant="secondary" onClick={() => { setNavOpen(false); goTo(total); }}>Go to review page</Button>}
      />
      <Modal
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        title="Submit this module?"
        footer={<><Button variant="ghost" onClick={() => setConfirmOpen(false)}>Keep working</Button><Button arrow loading={submit.isPending} onClick={() => submit.mutate()}>Submit</Button></>}
      >
        <p className="text-text">
          {unanswered ? `You have ${unanswered} unanswered question${unanswered === 1 ? "" : "s"}; they will count as incorrect. ` : ""}
          You will not be able to come back to this module.
        </p>
      </Modal>
    </PlayerShell>
  );
}
