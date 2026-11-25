import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export type PillTone = "neutral" | "blue" | "lavender" | "olive" | "yellow" | "green" | "red" | "ink";

const tones: Record<PillTone, string> = {
  neutral: "bg-hero text-text",
  blue: "bg-primary-soft text-primary-dark",
  lavender: "bg-lavender text-purple",
  olive: "bg-olive-soft text-[#4A5A1E]",
  yellow: "bg-yellow-soft text-yellow-ink",
  green: "bg-[#E4F6E1] text-green-ink",
  red: "bg-red-soft text-red",
  ink: "bg-ink text-white",
};

/** Пилюля статуса; dot — точка перед текстом («● Due today»). */
export function Pill({ tone = "neutral", dot = false, children, className }: {
  tone?: PillTone; dot?: boolean; children: ReactNode; className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-pill px-2.5 py-0.5 text-xs font-semibold", tones[tone], className)}>
      {dot && <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}
