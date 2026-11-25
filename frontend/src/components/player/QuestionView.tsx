import { useRef, useState } from "react";
import type { Choice, QType, Reveal, SkillRef, Source } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { usePlayerUi } from "@/features/player/playerUiStore";
import { cn } from "@/lib/cn";
import { ChoiceList } from "./ChoiceList";
import { highlightSelection, removeHighlight } from "./Highlighter";
import { SprInput } from "./SprInput";

export interface ViewQuestion {
  id: number;
  external_id: string | null;
  skill: SkillRef;
  qtype: QType;
  source: Source;
  stimulus_html: string | null;
  stem_html: string;
  choices: Choice[];
}

interface Props {
  question: ViewQuestion;
  number: number;
  storeKey: string;
  selected: string | null;
  onSelect: (label: string) => void;
  spr: string;
  onSpr: (value: string) => void;
  reveal?: Reveal | null;
  isCorrect?: boolean | null;
  locked?: boolean;
  showMark?: boolean;
  /** Если заданы — отметка хранится снаружи (в тесте — на сервере), иначе в usePlayerUi. */
  marked?: boolean;
  onToggleMark?: () => void;
}

export function SourceLine({ question }: { question: Pick<ViewQuestion, "source" | "external_id"> }) {
  if (question.source !== "collegeboard") return null;
  return (
    <p className="mt-4 text-xs text-muted">Source: College Board SAT Suite Question Bank · ID {question.external_id ?? "—"}</p>
  );
}

function Passage({ html }: { html: string }) {
  const [highlightOn, setHighlightOn] = useState(false);
  const [version, setVersion] = useState(0);
  const ref = useRef<HTMLDivElement>(null);
  return (
    <div>
      <div className="mb-3 flex justify-end gap-2">
        <button
          type="button"
          aria-pressed={highlightOn}
          onClick={() => setHighlightOn(!highlightOn)}
          className={cn("rounded-pill border px-3 py-1 text-xs font-semibold", highlightOn ? "border-ink bg-[#FFE58A] text-ink" : "border-line text-muted hover:text-ink")}
        >
          ✎ Highlight {highlightOn ? "on" : "off"}
        </button>
        <button type="button" onClick={() => setVersion(version + 1)} className="rounded-pill border border-line px-3 py-1 text-xs font-semibold text-muted hover:text-ink">
          Clear
        </button>
      </div>
      <div
        ref={ref}
        key={version}
        onMouseUp={() => highlightOn && ref.current && highlightSelection(ref.current)}
        onClick={(e) => highlightOn && removeHighlight(e.target)}
        className={cn(highlightOn && "cursor-text")}
      >
        <HtmlContent html={html} />
      </div>
    </div>
  );
}

/** Один вопрос в стиле экзамена: R&W — пассаж слева, вопрос справа (разделитель тянется); Math — одна колонка. */
export function QuestionView({ question, number, storeKey, selected, onSelect, spr, onSpr, reveal, isCorrect, locked, showMark = true, marked: markedProp, onToggleMark }: Props) {
  const { eliminated, marked, eliminatorOn, toggleEliminated, clearEliminated, toggleMarked, setEliminatorOn } = usePlayerUi();
  const isRW = question.skill.section_code === "RW";
  const split = isRW && Boolean(question.stimulus_html);
  const [leftPct, setLeftPct] = useState(50);
  const container = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);
  const isMarked = markedProp ?? Boolean(marked[storeKey]);

  const questionPane = (
    <div>
      <div className="mb-4 flex items-center gap-3 border-b-2 border-dashed border-line pb-3">
        <span className="flex h-8 min-w-8 items-center justify-center rounded-md bg-ink px-2 text-sm font-bold text-white">{number}</span>
        {showMark && (
          <button
            type="button"
            aria-pressed={isMarked}
            onClick={() => (onToggleMark ? onToggleMark() : toggleMarked(storeKey))}
            className={cn("flex items-center gap-1.5 rounded-pill px-2.5 py-1 text-sm font-semibold", isMarked ? "text-red" : "text-text hover:text-ink")}
          >
            <span aria-hidden>{isMarked ? "⚑" : "⚐"}</span> Mark for review
          </button>
        )}
        {question.qtype === "mcq" && !reveal && (
          <button
            type="button"
            aria-pressed={eliminatorOn}
            onClick={() => setEliminatorOn(!eliminatorOn)}
            title="Answer eliminator"
            className={cn("ml-auto rounded-md border-[1.5px] px-2 py-0.5 text-xs font-bold line-through", eliminatorOn ? "border-ink bg-ink text-white" : "border-line text-muted")}
          >
            ABC
          </button>
        )}
      </div>
      {!split && question.stimulus_html && <HtmlContent html={question.stimulus_html} className="mb-5" />}
      <HtmlContent html={question.stem_html} className="mb-5" />
      {question.qtype === "mcq" ? (
        <ChoiceList
          choices={question.choices}
          selected={selected}
          onSelect={(label) => {
            clearEliminated(storeKey, label);
            onSelect(label);
          }}
          eliminated={eliminated[storeKey] ?? []}
          onToggleEliminate={(label) => toggleEliminated(storeKey, label)}
          eliminatorOn={eliminatorOn}
          reveal={reveal}
          disabled={locked}
        />
      ) : (
        <SprInput value={spr} onChange={onSpr} disabled={locked} reveal={reveal} isCorrect={isCorrect} />
      )}
      <SourceLine question={question} />
    </div>
  );

  if (!split) return <div className="mx-auto max-w-3xl">{questionPane}</div>;

  return (
    <div
      ref={container}
      className="flex flex-col gap-6 md:flex-row md:gap-0"
      onPointerMove={(e) => {
        if (!dragging.current || !container.current) return;
        const rect = container.current.getBoundingClientRect();
        setLeftPct(Math.min(70, Math.max(30, ((e.clientX - rect.left) / rect.width) * 100)));
      }}
      onPointerUp={() => (dragging.current = false)}
      onPointerLeave={() => (dragging.current = false)}
    >
      <section aria-label="Passage" className="md:overflow-y-auto md:pr-6" style={{ flexBasis: `${leftPct}%` }}>
        <Passage html={question.stimulus_html ?? ""} />
      </section>
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize passage"
        tabIndex={0}
        onPointerDown={(e) => {
          dragging.current = true;
          (e.target as HTMLElement).setPointerCapture(e.pointerId);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") setLeftPct(Math.max(30, leftPct - 5));
          if (e.key === "ArrowRight") setLeftPct(Math.min(70, leftPct + 5));
        }}
        className="hidden w-3 shrink-0 cursor-col-resize items-center justify-center md:flex"
      >
        <span className="h-full w-[3px] rounded bg-line" />
      </div>
      <section aria-label="Question" className="min-w-0 flex-1 md:overflow-y-auto md:pl-6">
        {questionPane}
      </section>
    </div>
  );
}
