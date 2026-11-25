import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type CardTone = "white" | "blue" | "lavender" | "olive" | "yellow" | "green" | "red";

const tones: Record<CardTone, string> = {
  white: "bg-surface border border-line",
  blue: "bg-primary-soft",
  lavender: "bg-lavender",
  olive: "bg-olive-soft",
  yellow: "bg-yellow-soft",
  green: "bg-[#E4F6E1]",
  red: "bg-red-soft",
};

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  tone?: CardTone;
  accent?: boolean;
  padded?: boolean;
  children: ReactNode;
}

/** accent = белая карточка с тёмной обводкой и сдвинутой голубой тенью. */
export function Card({ tone = "white", accent = false, padded = true, className, children, ...rest }: CardProps) {
  return (
    <div className={cn("min-w-0 rounded-card", accent ? "card-accent" : tones[tone], padded && "p-5 sm:p-6", className)} {...rest}>
      {children}
    </div>
  );
}

export function CardHeader({ eyebrow, title, action }: { eyebrow?: string; title: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
        <h3 className="text-lg">{title}</h3>
      </div>
      {action}
    </div>
  );
}
