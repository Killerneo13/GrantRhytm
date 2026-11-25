import type { WordStatus } from "@/api/types";
import { Pill } from "@/components/ui";

const TONES = { new: "neutral", learning: "yellow", review: "blue", mastered: "green" } as const;

export function StatusPill({ status, due }: { status: WordStatus; due?: boolean }) {
  if (due && status !== "new") return <Pill tone="red" dot>Due today</Pill>;
  return <Pill tone={TONES[status]} dot>{status[0].toUpperCase() + status.slice(1)}</Pill>;
}
