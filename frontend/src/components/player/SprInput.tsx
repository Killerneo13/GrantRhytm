import katex from "katex";
import { useId, useMemo } from "react";
import type { Reveal } from "@/api/types";
import { cn } from "@/lib/cn";

const FRACTION = /^(-?\d+)\/(\d+)$/;

function previewHtml(value: string): string {
  const v = value.trim();
  const match = FRACTION.exec(v);
  const tex = match ? `${match[1].startsWith("-") ? "-" : ""}\\dfrac{${match[1].replace("-", "")}}{${match[2]}}` : v.replace(/-/g, "-");
  try {
    return katex.renderToString(tex || "\;", { throwOnError: false });
  } catch {
    return v;
  }
}

/** Поле ответа SPR с подсказкой формата и живым превью (дробь 3/4 показывается как ¾). */
export function SprInput({ value, onChange, disabled, reveal, isCorrect }: {
  value: string; onChange: (value: string) => void; disabled?: boolean; reveal?: Reveal | null; isCorrect?: boolean | null;
}) {
  const id = useId();
  const preview = useMemo(() => previewHtml(value), [value]);
  const tooLong = value.replace(/^-/, "").length > 5;
  return (
    <div className="space-y-3">
      <label htmlFor={id} className="text-sm font-semibold text-ink">Your answer</label>
      <div className="flex flex-wrap items-center gap-4">
        <input
          id={id}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value.slice(0, 7))}
          inputMode="decimal"
          autoComplete="off"
          className={cn(
            "input w-40 font-mono text-lg",
            reveal && (isCorrect ? "border-[#3FA136] bg-[#E4F6E1]" : "border-red bg-red-soft"),
          )}
          aria-describedby={`${id}-hint`}
        />
        <div className="flex min-h-[44px] min-w-[80px] items-center rounded-input bg-hero px-4" aria-label="Answer preview">
          <span className="text-xl text-ink" dangerouslySetInnerHTML={{ __html: preview }} />
        </div>
      </div>
      <p id={`${id}-hint`} className={cn("text-xs", tooLong ? "text-red" : "text-muted")}>
        Enter a number, a fraction like 3/4 or a decimal like .75. Up to 5 characters (6 with a minus sign). Don’t use
        commas, % or units.
      </p>
      {reveal?.accepted_answers && (
        <p className="text-sm text-ink">
          Correct answer{reveal.accepted_answers.length > 1 && "s"}: <b>{reveal.accepted_answers.join(" or ")}</b>
        </p>
      )}
    </div>
  );
}
