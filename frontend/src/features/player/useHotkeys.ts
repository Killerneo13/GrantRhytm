import { useEffect } from "react";

interface Handlers {
  onChoice?: (label: string) => void;
  onEnter?: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  enabled?: boolean;
}

/** A–D — выбор варианта, Enter — проверить/далее, ←/→ — навигация. Не мешает вводу текста. */
export function usePlayerHotkeys({ onChoice, onEnter, onPrev, onNext, enabled = true }: Handlers) {
  useEffect(() => {
    if (!enabled) return;
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (document.querySelector('[role="dialog"]')) return;
      if (event.key === "Enter" && onEnter && !(target?.tagName === "BUTTON" || target?.tagName === "TEXTAREA")) {
        event.preventDefault();
        onEnter();
        return;
      }
      if (typing) return;
      const key = event.key.toUpperCase();
      if (onChoice && ["A", "B", "C", "D"].includes(key)) {
        event.preventDefault();
        onChoice(key);
      } else if (event.key === "ArrowLeft" && onPrev) {
        onPrev();
      } else if (event.key === "ArrowRight" && onNext) {
        onNext();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onChoice, onEnter, onPrev, onNext, enabled]);
}
