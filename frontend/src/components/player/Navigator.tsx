import { Button, Modal } from "@/components/ui";
import { cn } from "@/lib/cn";

export interface NavItem {
  number: number;
  answered: boolean;
  marked: boolean;
  correct?: boolean | null;
}

/** Сетка вопросов: отвечено / не отвечено / отмечено. Используется и как «Check your work». */
export function QuestionGrid({ items, current, onJump }: { items: NavItem[]; current?: number; onJump: (index: number) => void }) {
  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded border border-dashed border-ink" />Unanswered</span>
        <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-primary" />Answered</span>
        <span className="flex items-center gap-1.5"><span className="text-red">⚑</span>For review</span>
      </div>
      <div className="grid grid-cols-6 gap-2 sm:grid-cols-9">
        {items.map((item, index) => (
          <button
            key={item.number}
            type="button"
            onClick={() => onJump(index)}
            aria-label={`Question ${item.number}${item.answered ? ", answered" : ", unanswered"}${item.marked ? ", marked for review" : ""}`}
            aria-current={current === index ? "step" : undefined}
            className={cn(
              "relative flex h-10 items-center justify-center rounded-lg text-sm font-bold",
              item.answered ? "bg-primary text-white" : "border-[1.5px] border-dashed border-ink text-ink",
              item.correct === true && "bg-[#3FA136]",
              item.correct === false && "bg-red",
              current === index && "ring-2 ring-ink ring-offset-2",
            )}
          >
            {item.number}
            {item.marked && <span className="absolute -right-1 -top-2 text-sm text-red" aria-hidden>⚑</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

export function NavigatorModal({ open, onClose, items, current, onJump, title, footer }: {
  open: boolean; onClose: () => void; items: NavItem[]; current: number; onJump: (index: number) => void;
  title: string; footer?: React.ReactNode;
}) {
  return (
    <Modal open={open} onClose={onClose} title={title} wide footer={footer ?? <Button variant="secondary" onClick={onClose}>Close</Button>}>
      <QuestionGrid items={items} current={current} onJump={(i) => { onJump(i); onClose(); }} />
    </Modal>
  );
}
