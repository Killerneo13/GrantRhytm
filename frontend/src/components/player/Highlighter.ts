/**
 * Подсветка текста пассажа: выделенный мышью фрагмент оборачивается в <mark class="hl">.
 * Клик по подсветке убирает её. Подсветка живёт в DOM, пока открыт вопрос.
 */
export function highlightSelection(root: HTMLElement): boolean {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) return false;
  const range = selection.getRangeAt(0);
  if (!root.contains(range.commonAncestorContainer)) return false;
  const mark = document.createElement("mark");
  mark.className = "hl";
  try {
    range.surroundContents(mark);           // простой случай: выделение внутри одного элемента
  } catch {
    mark.appendChild(range.extractContents()); // выделение пересекает границы тегов
    range.insertNode(mark);
  }
  selection.removeAllRanges();
  return true;
}

export function removeHighlight(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  if (!el || el.tagName !== "MARK" || !el.classList.contains("hl")) return false;
  const parent = el.parentNode;
  if (!parent) return false;
  while (el.firstChild) parent.insertBefore(el.firstChild, el);
  parent.removeChild(el);
  return true;
}
