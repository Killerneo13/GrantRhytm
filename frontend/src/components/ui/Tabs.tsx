import { cn } from "@/lib/cn";

export interface TabItem<T extends string> {
  value: T;
  label: React.ReactNode;
}

/** Переключатель-пилюли (роль tablist, стрелки ←/→ переключают вкладки). */
export function Tabs<T extends string>({ items, value, onChange, className, label }: {
  items: TabItem<T>[]; value: T; onChange: (value: T) => void; className?: string; label?: string;
}) {
  const onKey = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    const next = (index + (event.key === "ArrowRight" ? 1 : items.length - 1)) % items.length;
    onChange(items[next].value);
  };
  return (
    <div role="tablist" aria-label={label} className={cn("inline-flex flex-wrap gap-1 rounded-pill bg-hero p-1", className)}>
      {items.map((item, index) => {
        const active = item.value === value;
        return (
          <button
            key={item.value}
            role="tab"
            type="button"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onKeyDown={(e) => onKey(e, index)}
            onClick={() => onChange(item.value)}
            className={cn(
              "rounded-pill px-4 py-1.5 text-sm font-semibold transition",
              active ? "bg-surface text-primary shadow-soft" : "text-text hover:text-ink",
            )}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
