import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { formatDuration } from "@/lib/format";

/**
 * countdown: оставшееся время приходит С СЕРВЕРА (remaining_sec), здесь только отображение.
 * elapsed: сколько прошло с начала (для практики без лимита).
 */
export function Timer({ mode, seconds, onExpire, hidden, onToggle }: {
  mode: "countdown" | "elapsed"; seconds: number; onExpire?: () => void; hidden: boolean; onToggle: () => void;
}) {
  const startedAt = useRef(Date.now());
  const base = useRef(seconds);
  const [now, setNow] = useState(Date.now());
  const fired = useRef(false);

  useEffect(() => {
    startedAt.current = Date.now();
    base.current = seconds;
    fired.current = false;
  }, [seconds]);

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(id);
  }, []);

  const passed = (now - startedAt.current) / 1000;
  const value = mode === "countdown" ? Math.max(0, base.current - passed) : base.current + passed;

  useEffect(() => {
    if (mode === "countdown" && value <= 0 && !fired.current) {
      fired.current = true;
      onExpire?.();
    }
  }, [mode, value, onExpire]);

  const warning = mode === "countdown" && value <= 300;
  return (
    <div className="flex flex-col items-center">
      <span
        aria-live={warning ? "polite" : "off"}
        className={cn("font-mono text-lg font-bold tabular-nums", warning ? "text-red" : "text-ink", hidden && "invisible")}
      >
        {formatDuration(value)}
      </span>
      <button type="button" onClick={onToggle} className="rounded-pill px-2 text-[11px] font-semibold text-muted hover:text-ink">
        {hidden ? "Show" : "Hide"}
      </button>
    </div>
  );
}
