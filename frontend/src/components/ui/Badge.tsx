import type { Difficulty } from "@/api/types";
import { Pill } from "./Pill";

const map: Record<Difficulty, { tone: "green" | "yellow" | "red"; label: string }> = {
  easy: { tone: "green", label: "Easy" },
  medium: { tone: "yellow", label: "Medium" },
  hard: { tone: "red", label: "Hard" },
};

export function DifficultyBadge({ difficulty }: { difficulty: Difficulty }) {
  const { tone, label } = map[difficulty];
  return <Pill tone={tone}>{label}</Pill>;
}

export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "blue" | "ink" }) {
  return <Pill tone={tone}>{children}</Pill>;
}

export function StatusMark({ status }: { status: "unattempted" | "correct" | "incorrect" }) {
  if (status === "correct") return <span className="font-bold text-green-ink" aria-label="Correct">✓</span>;
  if (status === "incorrect") return <span className="font-bold text-red" aria-label="Incorrect">✗</span>;
  return <span className="text-muted" aria-label="Not attempted">—</span>;
}
