import { create } from "zustand";
import { api } from "@/api/client";
import type { TestCurrent } from "@/api/types";

/**
 * Состояние плеера пробного теста (Zustand).
 * Источник истины — сервер: при загрузке и после каждого модуля состояние берётся из
 * GET /test-attempts/{id}/current. Локально хранится только то, что ученик меняет прямо сейчас,
 * и сразу автосохраняется (PUT /answers). Поэтому перезагрузка страницы ничего не теряет.
 */
export interface LocalAnswer {
  selected: string | null;
  spr: string;
  flagged: boolean;
}

interface TestState {
  attemptId: number | null;
  current: TestCurrent | null;
  index: number;
  answers: Record<number, LocalAnswer>;
  shownAt: number;
  saving: number;
  saveError: string | null;
  load: (current: TestCurrent) => void;
  goTo: (index: number) => void;
  update: (questionId: number, patch: Partial<LocalAnswer>, saveNow?: boolean) => void;
  flushTime: () => void;
}

const timers: Record<number, number> = {};

// Позиция внутри модуля переживает перезагрузку страницы (ответы и так на сервере).
const positionKey = (moduleAttemptId: number) => `qadam.test-position.${moduleAttemptId}`;
function readPosition(moduleAttemptId: number | undefined): number {
  if (!moduleAttemptId) return 0;
  try { return Number(sessionStorage.getItem(positionKey(moduleAttemptId)) ?? 0) || 0; } catch { return 0; }
}
function writePosition(moduleAttemptId: number | undefined, index: number) {
  if (!moduleAttemptId) return;
  try { sessionStorage.setItem(positionKey(moduleAttemptId), String(index)); } catch { /* приватный режим */ }
}

export const useTestStore = create<TestState>((set, get) => {
  const save = async (questionId: number) => {
    const { attemptId, answers, shownAt } = get();
    if (!attemptId) return;
    const a = answers[questionId];
    const spent = Date.now() - shownAt;
    set({ shownAt: Date.now(), saving: get().saving + 1 });
    try {
      await api(`/test-attempts/${attemptId}/answers`, {
        method: "PUT",
        body: {
          question_id: questionId,
          selected_label: a.selected,
          spr_response: a.spr.trim() || null,
          is_flagged: a.flagged,
          time_spent_ms: Math.max(0, spent),
        },
      });
      set({ saveError: null });
    } catch (e) {
      set({ saveError: e instanceof Error ? e.message : "Could not save" });
    } finally {
      set({ saving: get().saving - 1 });
    }
  };

  return {
    attemptId: null,
    current: null,
    index: 0,
    answers: {},
    shownAt: Date.now(),
    saving: 0,
    saveError: null,

    load: (current) => {
      const answers: Record<number, LocalAnswer> = {};
      current.module?.questions.forEach(({ question }) => (answers[question.id] = { selected: null, spr: "", flagged: false }));
      current.module?.answers.forEach((a) => {
        answers[a.question_id] = { selected: a.selected_label, spr: a.spr_response ?? "", flagged: a.is_flagged };
      });
      set({ attemptId: current.attempt_id, current, answers, index: readPosition(current.module?.module_attempt_id), shownAt: Date.now() });
    },

    goTo: (index) => {
      get().flushTime();
      writePosition(get().current?.module?.module_attempt_id, index);
      set({ index, shownAt: Date.now() });
    },

    update: (questionId, patch, saveNow = true) => {
      set({ answers: { ...get().answers, [questionId]: { ...get().answers[questionId], ...patch } } });
      window.clearTimeout(timers[questionId]);
      // Выбор варианта и флажок сохраняются сразу, ввод SPR — через 700 мс после последней клавиши.
      timers[questionId] = window.setTimeout(() => void save(questionId), saveNow ? 0 : 700);
    },

    /** При уходе с вопроса досылаем потраченное время, если ответ уже был. */
    flushTime: () => {
      const { current, index, answers } = get();
      const q = current?.module?.questions[index]?.question;
      if (!q) return;
      const a = answers[q.id];
      if (a && (a.selected || a.spr || a.flagged) && Date.now() - get().shownAt > 1500) void save(q.id);
    },
  };
});
