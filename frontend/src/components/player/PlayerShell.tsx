import type { ReactNode } from "react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CalculatorWindow, openCalculator } from "./Calculator";
import { ReferenceSheet } from "./ReferenceSheet";

/** Каркас экзаменационного интерфейса: спокойный белый фон, верхняя и нижняя панели. */
export function PlayerShell({ title, subtitle, timer, isMath, exitTo, exitLabel = "Exit", bottomLeft, bottomCenter, bottomRight, children }: {
  title: string;
  subtitle?: string;
  timer?: ReactNode;
  isMath: boolean;
  exitTo?: string;
  exitLabel?: string;
  bottomLeft?: ReactNode;
  bottomCenter?: ReactNode;
  bottomRight?: ReactNode;
  children: ReactNode;
}) {
  const [calcOpen, setCalcOpen] = useState(false);
  const [refOpen, setRefOpen] = useState(false);
  return (
    <div className="flex min-h-screen flex-col bg-surface">
      <header className="sticky top-0 z-30 border-b-2 border-ink bg-surface">
        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-4 py-2.5 sm:px-6">
          <div className="min-w-0">
            <p className="truncate font-display text-base font-extrabold text-ink sm:text-lg">{title}</p>
            {subtitle && <p className="truncate text-xs text-muted">{subtitle}</p>}
          </div>
          <div>{timer}</div>
          <div className="flex items-center justify-end gap-1 sm:gap-2">
            {isMath && (
              <>
                <button type="button" onClick={() => openCalculator(setCalcOpen)} className="rounded-lg px-2 py-1 text-xs font-semibold text-ink hover:bg-hero sm:text-sm">
                  ▦ Calculator
                </button>
                <button type="button" onClick={() => setRefOpen(true)} className="rounded-lg px-2 py-1 text-xs font-semibold text-ink hover:bg-hero sm:text-sm">
                  ∑ Reference
                </button>
              </>
            )}
            {exitTo && (
              <Link to={exitTo} className="rounded-lg px-2 py-1 text-xs font-semibold text-muted no-underline hover:bg-hero hover:text-ink sm:text-sm">
                {exitLabel}
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 px-4 py-6 sm:px-8 sm:py-8">{children}</main>

      <footer className="sticky bottom-0 z-30 border-t-2 border-ink bg-surface">
        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 px-4 py-2.5 sm:px-6">
          <div className="min-w-0 truncate text-sm text-muted">{bottomLeft}</div>
          <div>{bottomCenter}</div>
          <div className="flex justify-end gap-2">{bottomRight}</div>
        </div>
      </footer>

      <CalculatorWindow open={calcOpen} onClose={() => setCalcOpen(false)} />
      <ReferenceSheet open={refOpen} onClose={() => setRefOpen(false)} />
    </div>
  );
}
