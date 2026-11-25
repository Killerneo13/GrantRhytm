import { create } from "zustand";
import { cn } from "@/lib/cn";

type ToastTone = "info" | "success" | "error";
interface ToastItem { id: number; tone: ToastTone; message: string }

interface ToastState {
  toasts: ToastItem[];
  push: (message: string, tone?: ToastTone) => void;
  dismiss: (id: number) => void;
}

let nextId = 1;
export const useToasts = create<ToastState>((set, get) => ({
  toasts: [],
  push: (message, tone = "info") => {
    const id = nextId++;
    set({ toasts: [...get().toasts, { id, tone, message }] });
    window.setTimeout(() => get().dismiss(id), 4000);
  },
  dismiss: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
}));

export const toast = {
  info: (m: string) => useToasts.getState().push(m, "info"),
  success: (m: string) => useToasts.getState().push(m, "success"),
  error: (m: string) => useToasts.getState().push(m, "error"),
};

export function ToastContainer() {
  const { toasts, dismiss } = useToasts();
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          role="status"
          className={cn(
            "pointer-events-auto flex items-start gap-3 rounded-2xl border px-4 py-3 text-sm font-medium shadow-lg",
            t.tone === "success" && "border-green bg-[#E4F6E1] text-green-ink",
            t.tone === "error" && "border-[#F2C4C6] bg-red-soft text-red",
            t.tone === "info" && "border-line bg-surface text-ink",
          )}
        >
          <span className="flex-1">{t.message}</span>
          <button type="button" aria-label="Dismiss" onClick={() => dismiss(t.id)} className="text-lg leading-none opacity-60 hover:opacity-100">×</button>
        </div>
      ))}
    </div>
  );
}
