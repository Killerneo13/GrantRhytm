import { cn } from "@/lib/cn";

export function ProgressBar({ value, max = 100, tone = "primary", label, className }: {
  value: number; max?: number; tone?: "primary" | "green" | "yellow" | "red"; label?: string; className?: string;
}) {
  const ratio = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0;
  const color = { primary: "bg-primary", green: "bg-[#3FA136]", yellow: "bg-yellow-line", red: "bg-red" }[tone];
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={Math.round(value)}
      className={cn("h-2.5 w-full overflow-hidden rounded-pill bg-hero", className)}
    >
      <div className={cn("h-full rounded-pill transition-[width] duration-500", color)} style={{ width: `${ratio * 100}%` }} />
    </div>
  );
}

/** Кольцо прогресса; marker — вторая отметка (например, целевой балл). */
export function ProgressRing({ value, max, size = 168, stroke = 14, marker, children, label }: {
  value: number; max: number; size?: number; stroke?: number; marker?: number | null; children?: React.ReactNode; label?: string;
}) {
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const ratio = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0;
  const markerAngle = marker !== null && marker !== undefined ? (Math.min(1, marker / max) * 360 - 90) * (Math.PI / 180) : null;
  const center = size / 2;
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }} role="img" aria-label={label}>
      <svg width={size} height={size} className="-rotate-0">
        <circle cx={center} cy={center} r={radius} fill="none" stroke="var(--primary-soft)" strokeWidth={stroke} />
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="var(--primary)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - ratio)}
          transform={`rotate(-90 ${center} ${center})`}
          style={{ transition: "stroke-dashoffset 0.8s ease" }}
        />
        {markerAngle !== null && (
          <circle
            cx={center + radius * Math.cos(markerAngle)}
            cy={center + radius * Math.sin(markerAngle)}
            r={stroke / 2 + 2}
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth={2.5}
          />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  );
}
