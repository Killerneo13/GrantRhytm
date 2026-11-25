import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

/**
 * Состояние интерфейса плеера, общее для практики и тестов:
 * зачёркнутые варианты, отметки «Mark for review», скрытый таймер.
 * Ключ вопроса — `${context}:${questionId}`, например "practice-12:31" или "test-5:31".
 * Хранится в sessionStorage: переживает перезагрузку страницы, но не закрытие вкладки.
 */
interface PlayerUiState {
  eliminated: Record<string, string[]>;
  marked: Record<string, boolean>;
  eliminatorOn: boolean;
  timerHidden: boolean;
  toggleEliminated: (key: string, label: string) => void;
  clearEliminated: (key: string, label: string) => void;
  toggleMarked: (key: string) => void;
  setEliminatorOn: (on: boolean) => void;
  setTimerHidden: (hidden: boolean) => void;
}

export const usePlayerUi = create<PlayerUiState>()(
  persist(
    (set, get) => ({
      eliminated: {},
      marked: {},
      eliminatorOn: false,
      timerHidden: false,
      toggleEliminated: (key, label) => {
        const current = get().eliminated[key] ?? [];
        const next = current.includes(label) ? current.filter((l) => l !== label) : [...current, label];
        set({ eliminated: { ...get().eliminated, [key]: next } });
      },
      clearEliminated: (key, label) => {
        const current = get().eliminated[key] ?? [];
        if (current.includes(label)) set({ eliminated: { ...get().eliminated, [key]: current.filter((l) => l !== label) } });
      },
      toggleMarked: (key) => set({ marked: { ...get().marked, [key]: !get().marked[key] } }),
      setEliminatorOn: (on) => set({ eliminatorOn: on }),
      setTimerHidden: (hidden) => set({ timerHidden: hidden }),
    }),
    { name: "qadam.player-ui", storage: createJSONStorage(() => sessionStorage) },
  ),
);
