import type { ReactNode } from "react";

export function EmptyState({ glyph = "✦", title, children, action }: {
  glyph?: string; title: string; children?: ReactNode; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-card border border-dashed border-line bg-surface px-6 py-12 text-center">
      <span aria-hidden className="mb-3 font-serif text-4xl text-primary">{glyph}</span>
      <h3 className="mb-2 text-xl">{title}</h3>
      {children && <div className="mb-5 max-w-md text-muted">{children}</div>}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-card border border-[#F2C4C6] bg-red-soft px-6 py-8 text-center">
      <p className="mb-1 font-display text-lg font-bold text-ink">Something went wrong</p>
      <p className="mb-4 text-sm text-text">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="rounded-pill border-[1.5px] border-ink bg-surface px-4 py-1.5 text-sm font-semibold text-ink">
          Try again
        </button>
      )}
    </div>
  );
}
