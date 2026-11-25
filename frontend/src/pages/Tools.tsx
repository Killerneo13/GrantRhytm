import { Link } from "react-router-dom";
import { PageHeader } from "@/components/layout/AppLayout";
import { Card } from "@/components/ui";

const TOOLS = [
  { to: "/tools/score-calculator", glyph: "∑", title: "Score calculator", text: "Enter correct answers per module and get an approximate 400–1600 score.", tone: "blue" as const },
  { to: "/tools/study-plan", glyph: "▦", title: "Study plan", text: "Daily questions and words until your SAT date, with focus skills for each week.", tone: "olive" as const },
];

export default function Tools() {
  return (
    <div>
      <PageHeader eyebrow="Tools" title="Plan and estimate" />
      <div className="grid gap-5 md:grid-cols-2">
        {TOOLS.map((t) => (
          <Card key={t.to} tone={t.tone} className="flex flex-col">
            <span aria-hidden className="mb-4 font-display text-4xl font-extrabold text-ink">{t.glyph}</span>
            <h3 className="mb-2 text-xl">{t.title}</h3>
            <p className="mb-5 flex-1 text-text">{t.text}</p>
            <Link to={t.to} className="link-arrow">Open →</Link>
          </Card>
        ))}
      </div>
    </div>
  );
}
