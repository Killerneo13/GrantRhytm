import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Link, type LinkProps } from "react-router-dom";
import { cn } from "@/lib/cn";

type Variant = "primary" | "secondary" | "accent" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const base =
  "inline-flex items-center justify-center gap-2 rounded-pill font-semibold no-underline transition " +
  "disabled:cursor-not-allowed disabled:opacity-50 select-none whitespace-nowrap";

const variants: Record<Variant, string> = {
  // Главная: синяя, с «подставкой» снизу; при нажатии сдвигается на 2px вниз.
  primary:
    "bg-primary text-white border-b-4 border-primary-dark hover:brightness-110 " +
    "active:translate-y-[2px] active:border-b-2",
  secondary: "border-[1.5px] border-ink bg-surface text-ink hover:bg-hero",
  accent: "bg-green text-green-ink hover:brightness-95",
  ghost: "text-ink hover:bg-hero",
  danger: "bg-red text-white hover:brightness-110",
};

const sizes: Record<Size, string> = {
  sm: "px-3.5 py-1.5 text-sm",
  md: "px-5 py-2.5 text-[15px]",
  lg: "px-7 py-3.5 text-base",
};

function arrowFor(variant: Variant): string | null {
  return variant === "primary" ? "→" : variant === "accent" ? "↗" : null;
}

interface CommonProps {
  variant?: Variant;
  size?: Size;
  arrow?: boolean;
  loading?: boolean;
  children: ReactNode;
  className?: string;
}

export type ButtonProps = CommonProps & ButtonHTMLAttributes<HTMLButtonElement>;

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", arrow = false, loading = false, className, children, disabled, ...rest },
  ref,
) {
  const arrowChar = arrow ? arrowFor(variant) : null;
  return (
    <button
      ref={ref}
      className={cn(base, variants[variant], sizes[size], className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />}
      {children}
      {arrowChar && <span aria-hidden>{arrowChar}</span>}
    </button>
  );
});

export function ButtonLink({
  variant = "primary",
  size = "md",
  arrow = false,
  className,
  children,
  ...rest
}: CommonProps & LinkProps) {
  const arrowChar = arrow ? arrowFor(variant) : null;
  return (
    <Link className={cn(base, variants[variant], sizes[size], className)} {...rest}>
      {children}
      {arrowChar && <span aria-hidden>{arrowChar}</span>}
    </Link>
  );
}
