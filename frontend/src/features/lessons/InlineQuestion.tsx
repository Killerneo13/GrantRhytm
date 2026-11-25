import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { CheckResult, QuestionDetail } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { ChoiceList } from "@/components/player/ChoiceList";
import { SprInput } from "@/components/player/SprInput";
import { Button, DifficultyBadge, Pill, toast } from "@/components/ui";
import { Feedback } from "@/pages/QuestionPage";

/** Вопрос прямо на странице урока: ответ проверяет тот же POST /questions/{id}/check. */
export function InlineQuestion({ question, number }: { question: QuestionDetail; number: number }) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [spr, setSpr] = useState("");
  const [result, setResult] = useState<CheckResult | null>(null);
  const [startedAt] = useState(Date.now());
  const check = useMutation({
    mutationFn: () =>
      api<CheckResult>(`/questions/${question.id}/check`, {
        method: "POST",
        body: { ...(question.qtype === "mcq" ? { selected_label: selected } : { spr_response: spr }), time_spent_ms: Date.now() - startedAt },
      }),
    onSuccess: (r) => {
      setResult(r);
      if (r.xp_awarded) toast.success(`+${r.xp_awarded} XP`);
      queryClient.invalidateQueries({ queryKey: ["lessons"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const ready = question.qtype === "mcq" ? Boolean(selected) : spr.trim().length > 0;
  return (
    <div className="card p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="flex h-7 min-w-7 items-center justify-center rounded-md bg-ink px-2 text-sm font-bold text-white">{number}</span>
        <DifficultyBadge difficulty={question.difficulty} />
        {question.last_attempt && !result && (
          <Pill tone={question.last_attempt.is_correct ? "green" : "red"} dot>Last time {question.last_attempt.is_correct ? "correct" : "incorrect"}</Pill>
        )}
      </div>
      {question.stimulus_html && <HtmlContent html={question.stimulus_html} className="mb-4" />}
      <HtmlContent html={question.stem_html} className="mb-4" />
      {question.qtype === "mcq" ? (
        <ChoiceList choices={question.choices} selected={selected} onSelect={(l) => !result && setSelected(l)} eliminated={[]}
          onToggleEliminate={() => {}} eliminatorOn={false} reveal={result} disabled={Boolean(result)} />
      ) : (
        <SprInput value={spr} onChange={setSpr} disabled={Boolean(result)} reveal={result} isCorrect={result?.is_correct} />
      )}
      {!result ? (
        <div className="mt-4"><Button size="sm" disabled={!ready} loading={check.isPending} onClick={() => check.mutate()}>Check</Button></div>
      ) : (
        <Feedback result={result} />
      )}
    </div>
  );
}
