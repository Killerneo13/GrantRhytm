import type { Choice, Reveal } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { cn } from "@/lib/cn";

interface Props {
  choices: Choice[];
  selected: string | null;
  onSelect: (label: string) => void;
  eliminated: string[];
  onToggleEliminate: (label: string) => void;
  eliminatorOn: boolean;
  reveal?: Reveal | null;
  disabled?: boolean;
}

/** Варианты A–D. В режиме eliminator справа от варианта — кнопка зачёркивания. */
export function ChoiceList({ choices, selected, onSelect, eliminated, onToggleEliminate, eliminatorOn, reveal, disabled }: Props) {
  return (
    <div role="radiogroup" aria-label="Answer choices" className="space-y-3">
      {choices.map((choice) => {
        const isSelected = selected === choice.label;
        const isEliminated = eliminated.includes(choice.label);
        const isCorrect = reveal?.correct_label === choice.label;
        const isWrongPick = Boolean(reveal) && isSelected && !isCorrect;
        return (
          <div key={choice.label} className="flex items-stretch gap-2">
            <button
              type="button"
              role="radio"
              aria-checked={isSelected}
              disabled={disabled}
              onClick={() => onSelect(choice.label)}
              className={cn(
                "group flex flex-1 items-start gap-3 rounded-2xl border-[1.5px] bg-surface px-4 py-3 text-left transition",
                !reveal && isSelected && "border-primary bg-primary-soft",
                !reveal && !isSelected && "border-line hover:border-ink",
                isCorrect && "border-[#3FA136] bg-[#E4F6E1]",
                isWrongPick && "border-red bg-red-soft",
                reveal && !isCorrect && !isWrongPick && "border-line opacity-70",
                disabled && "cursor-default",
              )}
            >
              <span
                className={cn(
                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-[1.5px] text-sm font-bold",
                  isSelected ? "border-primary bg-primary text-white" : "border-ink text-ink",
                  isCorrect && "border-[#3FA136] bg-[#3FA136] text-white",
                  isWrongPick && "border-red bg-red text-white",
                )}
              >
                {isCorrect ? "✓" : isWrongPick ? "✗" : choice.label}
              </span>
              <HtmlContent html={choice.content_html} className={cn("flex-1 pt-0.5", isEliminated && "text-muted line-through")} />
            </button>
            {eliminatorOn && !reveal && (
              <button
                type="button"
                onClick={() => onToggleEliminate(choice.label)}
                aria-label={isEliminated ? `Undo eliminate ${choice.label}` : `Eliminate ${choice.label}`}
                className={cn(
                  "w-12 shrink-0 rounded-2xl border-[1.5px] text-sm font-bold",
                  isEliminated ? "border-ink bg-ink text-white" : "border-line text-muted line-through hover:border-ink hover:text-ink",
                )}
              >
                {isEliminated ? "Undo" : choice.label}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
