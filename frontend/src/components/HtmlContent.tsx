import DOMPurify from "dompurify";
import renderMathInElement from "katex/contrib/auto-render";
import { useLayoutEffect, useMemo, useRef } from "react";
import { cn } from "@/lib/cn";

/** Разрешаем обычную разметку, таблицы, MathML и простые SVG — как белый список nh3 на бэкенде. */
const PURIFY_CONFIG = {
  USE_PROFILES: { html: true, svg: true, mathMl: true },
  FORBID_TAGS: ["style", "script", "iframe", "form", "input"],
  FORBID_ATTR: ["style", "onerror", "onload"],
};

export function sanitize(html: string): string {
  return DOMPurify.sanitize(html, PURIFY_CONFIG) as string;
}

/**
 * Безопасный вывод HTML вопроса: DOMPurify чистит разметку,
 * затем KaTeX превращает \( … \) и \[ … \] в формулы.
 */
export function HtmlContent({ html, className, as: Tag = "div" }: { html: string | null | undefined; className?: string; as?: "div" | "span" }) {
  const ref = useRef<HTMLDivElement>(null);
  const clean = useMemo(() => sanitize(html ?? ""), [html]);

  useLayoutEffect(() => {
    if (!ref.current) return;
    renderMathInElement(ref.current, {
      delimiters: [
        { left: "\\(", right: "\\)", display: false },
        { left: "\\[", right: "\\]", display: true },
      ],
      throwOnError: false,
    });
  }, [clean]);

  return <Tag ref={ref as React.RefObject<HTMLDivElement>} className={cn("prose-q", className)} dangerouslySetInnerHTML={{ __html: clean }} />;
}
