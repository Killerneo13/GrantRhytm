import katex from "katex";
import { Modal } from "@/components/ui";

const FORMULAS: { title: string; tex: string }[] = [
  { title: "Circle", tex: "A = \\pi r^2 \\qquad C = 2\\pi r" },
  { title: "Rectangle", tex: "A = \\ell w" },
  { title: "Triangle", tex: "A = \\tfrac{1}{2}bh" },
  { title: "Pythagorean theorem", tex: "c^2 = a^2 + b^2" },
  { title: "Special right triangles", tex: "30^\\circ\\!-\\!60^\\circ\\!-\\!90^\\circ:\; x,\\ x\\sqrt{3},\\ 2x \\qquad 45^\\circ\\!-\\!45^\\circ\\!-\\!90^\\circ:\; s,\\ s,\\ s\\sqrt{2}" },
  { title: "Rectangular prism", tex: "V = \\ell w h" },
  { title: "Cylinder", tex: "V = \\pi r^2 h" },
  { title: "Sphere", tex: "V = \\tfrac{4}{3}\\pi r^3" },
  { title: "Cone", tex: "V = \\tfrac{1}{3}\\pi r^2 h" },
  { title: "Pyramid", tex: "V = \\tfrac{1}{3}\\ell w h" },
];

const FACTS = [
  "The number of degrees of arc in a circle is 360.",
  "The number of radians of arc in a circle is 2π.",
  "The sum of the measures in degrees of the angles of a triangle is 180.",
];

export function ReferenceSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Modal open={open} onClose={onClose} title="Reference sheet" wide>
      <div className="grid gap-3 sm:grid-cols-2">
        {FORMULAS.map((f) => (
          <div key={f.title} className="rounded-2xl border border-line p-3">
            <p className="mb-1 text-xs font-semibold text-muted">{f.title}</p>
            <div className="overflow-x-auto text-ink" dangerouslySetInnerHTML={{ __html: katex.renderToString(f.tex, { throwOnError: false }) }} />
          </div>
        ))}
      </div>
      <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-text">
        {FACTS.map((fact) => <li key={fact}>{fact}</li>)}
      </ul>
    </Modal>
  );
}
