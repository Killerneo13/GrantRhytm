import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { ScoreEstimate } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Card, Select } from "@/components/ui";

type Variant = "auto" | "easier" | "harder";

function Counter({ label, value, max, onChange }: { label: string; value: number; max: number; onChange: (v: number) => void }) {
  return (
    <label className="block">
      <span className="mb-1.5 flex justify-between text-sm font-semibold text-ink"><span>{label}</span><span className="tabular-nums">{value}/{max}</span></span>
      <input type="range" min={0} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[var(--primary)]" />
    </label>
  );
}

export default function ScoreCalculator() {
  const [v, setV] = useState({ rw_module1: 18, rw_module2: 16, math_module1: 15, math_module2: 13, rw_variant: "auto" as Variant, math_variant: "auto" as Variant });
  const estimate = useMutation({ mutationFn: () => api<ScoreEstimate>("/tools/score-estimate", { method: "POST", body: v }) });
  // Пересчёт с небольшой задержкой при движении ползунков.
  useEffect(() => {
    const id = window.setTimeout(() => estimate.mutate(), 250);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(v)]);
  const r = estimate.data;

  const section = (code: "rw" | "math", name: string, max: number) => (
    <Card>
      <p className="eyebrow mb-4">{name}</p>
      <div className="space-y-5">
        <Counter label="Module 1 correct" value={v[`${code}_module1`]} max={max} onChange={(n) => setV({ ...v, [`${code}_module1`]: n })} />
        <Counter label="Module 2 correct" value={v[`${code}_module2`]} max={max} onChange={(n) => setV({ ...v, [`${code}_module2`]: n })} />
        <Select label="Module 2 difficulty" value={v[`${code}_variant`]} onChange={(e) => setV({ ...v, [`${code}_variant`]: e.target.value as Variant })}>
          <option value="auto">Automatic (≥ {r ? Math.round(r.threshold * 100) : 60}% in module 1 → harder)</option>
          <option value="harder">Harder</option>
          <option value="easier">Easier</option>
        </Select>
        {r && <p className="text-sm text-text">Module 2: <b>{r[code].variant}</b> · {r[code].percent}% correct → <b className="text-ink">{r[code].scaled}</b></p>}
      </div>
    </Card>
  );

  return (
    <div>
      <Link to="/tools" className="text-sm font-semibold no-underline">← Tools</Link>
      <PageHeader eyebrow="Score calculator" title="What would this score be?">
        A full Digital SAT has 27 Reading and Writing and 22 Math questions per module. Move the sliders to see an estimate.
      </PageHeader>
      <div className="grid gap-5 lg:grid-cols-[1fr_1fr_320px]">
        {section("rw", "Reading and Writing", 27)}
        {section("math", "Math", 22)}
        <Card accent className="flex flex-col justify-center text-center">
          <p className="eyebrow mb-1">Estimated total</p>
          <p className="font-display text-7xl font-extrabold tracking-tightest text-ink">{r?.total ?? "—"}</p>
          {r && <p className="text-sm text-muted">range {r.low}–{r.high}</p>}
          {estimate.isError && <p className="mt-2 text-sm text-red">{errorMessage(estimate.error)}</p>}
          <p className="mt-4 text-xs text-muted">{r?.note ?? "Approximate estimate, not an official College Board score"}.</p>
        </Card>
      </div>
    </div>
  );
}
