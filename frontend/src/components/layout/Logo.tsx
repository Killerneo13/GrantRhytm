import { Link } from "react-router-dom";
import { BRAND } from "@/app/brand";

/** Геометрический знак: три ступеньки («қадам» — шаг). */
export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="9" fill="var(--primary)" />
      <path d="M8 23h6v-6h6v-6h4" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5 no-underline" aria-label={`${BRAND.name} home`}>
      <LogoMark />
      <span className="font-display text-xl font-extrabold tracking-tightest text-ink">{BRAND.name}</span>
    </Link>
  );
}
