import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { PracticeSession } from "@/api/types";
import { Button, Modal, Tabs } from "@/components/ui";
import { cn } from "@/lib/cn";

const COUNTS = [5, 10, 20, 30];

export function StartPracticeModal({ open, onClose, filters, available, questionIds, title = "Start practice" }: {
  open: boolean;
  onClose: () => void;
  filters?: Record<string, unknown>;
  available: number;
  questionIds?: number[];
  title?: string;
}) {
  const navigate = useNavigate();
  const [count, setCount] = useState(Math.min(10, Math.max(1, available)));
  const [mode, setMode] = useState<"practice" | "timed">("practice");
  const [minutes, setMinutes] = useState(15);

  // Модалка может открыться раньше, чем пришёл список (ссылка ?practice=1): подстраиваем число вопросов.
  useEffect(() => {
    setCount((c) => Math.min(Math.max(c, Math.min(10, available)), Math.max(1, available)));
  }, [available]);
  useEffect(() => {
    setMinutes(Math.max(1, Math.round((questionIds?.length ?? Math.min(count, available)) * 1.5)));
  }, [count, available, questionIds]);

  const create = useMutation({
    mutationFn: () =>
      api<PracticeSession>("/practice-sessions", {
        method: "POST",
        body: questionIds
          ? { question_ids: questionIds, mode, time_limit_sec: mode === "timed" ? minutes * 60 : null }
          : { filters, count, mode, time_limit_sec: mode === "timed" ? minutes * 60 : null },
      }),
    onSuccess: (session) => navigate(`/practice/${session.id}`),
  });

  const effective = questionIds ? questionIds.length : Math.min(count, available);
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button arrow loading={create.isPending} disabled={available === 0} onClick={() => create.mutate()}>Start</Button>
        </>
      }
    >
      <div className="space-y-6">
        {!questionIds && (
          <div>
            <p className="mb-2 text-sm font-semibold text-ink">Number of questions <span className="font-normal text-muted">({available} match your filters)</span></p>
            <div className="flex flex-wrap gap-2">
              {COUNTS.map((n) => (
                <button
                  key={n}
                  type="button"
                  disabled={n > available && n !== COUNTS[0]}
                  onClick={() => setCount(n)}
                  className={cn("rounded-pill border-[1.5px] px-4 py-1.5 text-sm font-semibold disabled:opacity-40",
                    count === n ? "border-primary bg-primary-soft text-primary" : "border-line text-ink hover:border-ink")}
                >
                  {n}
                </button>
              ))}
            </div>
          </div>
        )}
        <div>
          <p className="mb-2 text-sm font-semibold text-ink">Mode</p>
          <Tabs
            label="Mode"
            value={mode}
            onChange={setMode}
            items={[{ value: "practice", label: "Practice" }, { value: "timed", label: "Timed" }]}
          />
          <p className="mt-2 text-sm text-muted">
            {mode === "practice"
              ? "See the answer and explanation right after each question."
              : "Answers are revealed at the end, like on test day."}
          </p>
        </div>
        {mode === "timed" && (
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-ink">Time limit: {minutes} min</span>
            <input type="range" min={1} max={90} value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} className="w-full accent-[var(--primary)]" />
            <span className="text-xs text-muted">Real test pace: about {Math.round(effective * 1.2)}–{Math.round(effective * 1.6)} min for {effective} questions.</span>
          </label>
        )}
        {create.isError && <p role="alert" className="text-sm text-red">{errorMessage(create.error)}</p>}
      </div>
    </Modal>
  );
}
