import { useEffect, useRef, useState } from "react";

declare global {
  interface Window {
    Desmos?: { GraphingCalculator: (el: HTMLElement, options?: Record<string, unknown>) => { destroy: () => void } };
  }
}

const DESMOS_KEY = import.meta.env.VITE_DESMOS_API_KEY;
let scriptPromise: Promise<void> | null = null;

function loadDesmos(key: string): Promise<void> {
  if (window.Desmos) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `https://www.desmos.com/api/v1.10/calculator.js?apiKey=${encodeURIComponent(key)}`;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        scriptPromise = null;
        reject(new Error("Could not load Desmos"));
      };
      document.head.appendChild(script);
    });
  }
  return scriptPromise;
}

export const hasDesmosKey = Boolean(DESMOS_KEY);

/** Без ключа API кнопка открывает desmos.com/calculator в новой вкладке. */
export function openCalculator(setOpen: (open: boolean) => void) {
  if (hasDesmosKey) setOpen(true);
  else window.open("https://www.desmos.com/calculator", "_blank", "noopener");
}

/** Плавающее окно с графическим калькулятором Desmos (официальный API). Окно можно перетаскивать. */
export function CalculatorWindow({ open, onClose }: { open: boolean; onClose: () => void }) {
  const container = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [pos, setPos] = useState({ x: 24, y: 88 });
  const drag = useRef<{ dx: number; dy: number } | null>(null);

  useEffect(() => {
    if (!open || !DESMOS_KEY) return;
    let calculator: { destroy: () => void } | null = null;
    loadDesmos(DESMOS_KEY)
      .then(() => {
        if (container.current && window.Desmos) calculator = window.Desmos.GraphingCalculator(container.current, { keypad: true, expressions: true });
      })
      .catch((e: Error) => setError(e.message));
    return () => calculator?.destroy();
  }, [open]);

  if (!open) return null;
  return (
    <div
      role="dialog"
      aria-label="Graphing calculator"
      className="fixed z-40 flex h-[480px] w-[min(92vw,440px)] flex-col overflow-hidden rounded-2xl border-[1.5px] border-ink bg-surface shadow-2xl"
      style={{ left: pos.x, top: pos.y }}
    >
      <div
        className="flex cursor-move items-center justify-between bg-ink px-3 py-2 text-sm font-semibold text-white"
        onPointerDown={(e) => {
          drag.current = { dx: e.clientX - pos.x, dy: e.clientY - pos.y };
          (e.target as HTMLElement).setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => drag.current && setPos({ x: Math.max(0, e.clientX - drag.current.dx), y: Math.max(0, e.clientY - drag.current.dy) })}
        onPointerUp={() => (drag.current = null)}
      >
        <span>Calculator (Desmos)</span>
        <button type="button" onClick={onClose} aria-label="Close calculator" className="text-lg leading-none">×</button>
      </div>
      {error ? <p className="p-4 text-sm text-red">{error}</p> : <div ref={container} className="flex-1" />}
    </div>
  );
}
