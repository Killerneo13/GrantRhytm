import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { AdminChoice, AdminQuestion, TaxonomySection } from "@/api/types";
import { HtmlContent } from "@/components/HtmlContent";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, Card, Checkbox, ErrorState, Input, Modal, Select, SkeletonCard, Textarea, toast } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

interface Form {
  external_id: string; skill_code: string; difficulty: string; qtype: "mcq" | "spr"; source: string; is_active: boolean;
  stimulus_html: string; stem_html: string; explanation_html: string; spr_answers: string; choices: AdminChoice[];
}
const EMPTY: Form = {
  external_id: "", skill_code: "BOU", difficulty: "medium", qtype: "mcq", source: "admin", is_active: true,
  stimulus_html: "", stem_html: "", explanation_html: "", spr_answers: "",
  choices: ["A", "B", "C", "D"].map((label, i) => ({ label, content_html: "", is_correct: i === 0 })),
};

function HtmlField({ label, value, onChange, rows = 4 }: { label: string; value: string; onChange: (v: string) => void; rows?: number }) {
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <Textarea label={label} rows={rows} className="font-mono text-sm" value={value} onChange={(e) => onChange(e.target.value)} />
      <div>
        <p className="mb-1.5 text-sm font-semibold text-muted">Live preview</p>
        <div className="min-h-[96px] rounded-input border border-dashed border-line bg-surface p-3">
          {value.trim() ? <HtmlContent html={value} /> : <span className="text-sm text-muted">Nothing yet</span>}
        </div>
      </div>
    </div>
  );
}

export default function AdminQuestionEdit() {
  const { id } = useParams();
  const isNew = id === "new";
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<Form>(EMPTY);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const taxonomy = useQuery({ queryKey: ["taxonomy"], queryFn: () => api<TaxonomySection[]>("/taxonomy") });
  const existing = useQuery({ queryKey: ["admin", "question", id], queryFn: () => api<AdminQuestion>(`/admin/questions/${id}`), enabled: !isNew });

  useEffect(() => {
    const q = existing.data;
    if (!q) return;
    setForm({
      external_id: q.external_id ?? "", skill_code: q.skill.code, difficulty: q.difficulty, qtype: q.qtype, source: q.source,
      is_active: q.is_active, stimulus_html: q.stimulus_html ?? "", stem_html: q.stem_html, explanation_html: q.explanation_html ?? "",
      spr_answers: (q.spr_answers ?? []).join(" | "), choices: q.choices.length ? q.choices : EMPTY.choices,
    });
  }, [existing.data]);

  const save = useMutation({
    mutationFn: () => {
      const body = {
        ...form, external_id: form.external_id || null, stimulus_html: form.stimulus_html || null, explanation_html: form.explanation_html || null,
        spr_answers: form.qtype === "spr" ? form.spr_answers.split("|").map((s) => s.trim()).filter(Boolean) : null,
        choices: form.qtype === "mcq" ? form.choices : [],
      };
      return isNew ? api<AdminQuestion>("/admin/questions", { method: "POST", body }) : api<AdminQuestion>(`/admin/questions/${id}`, { method: "PUT", body });
    },
    onSuccess: (q) => {
      toast.success(isNew ? "Question created" : "Question saved");
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      queryClient.setQueryData(["admin", "question", String(q.id)], q);
      if (isNew) navigate(`/admin/questions/${q.id}`, { replace: true });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: () => api<{ deleted: boolean; reason: string | null }>(`/admin/questions/${id}`, { method: "DELETE" }),
    onSuccess: (r) => { toast.info(r.deleted ? "Question deleted" : r.reason ?? "Hidden"); queryClient.invalidateQueries({ queryKey: ["admin"] }); navigate("/admin/questions"); },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (!isNew && existing.isLoading) return <SkeletonCard lines={10} />;
  if (!isNew && existing.isError) return <ErrorState message={errorMessage(existing.error)} onRetry={() => existing.refetch()} />;
  const set = (patch: Partial<Form>) => setForm({ ...form, ...patch });
  const setChoice = (i: number, patch: Partial<AdminChoice>) =>
    set({ choices: form.choices.map((c, j) => (j === i ? { ...c, ...patch } : patch.is_correct ? { ...c, is_correct: false } : c)) });
  const skills = taxonomy.data?.flatMap((s) => s.domains.flatMap((d) => d.skills.map((k) => ({ ...k, domain: d.name })))) ?? [];
  const q = existing.data;

  return (
    <div className="space-y-6">
      <Link to="/admin/questions" className="text-sm font-semibold no-underline">← Questions</Link>
      <PageHeader eyebrow="Admin" title={isNew ? "New question" : `Edit ${q?.external_id ?? `#${id}`}`}
        action={!isNew && <Button variant="danger" onClick={() => setConfirmDelete(true)}>Delete</Button>}>
        {q && <>Used in {q.attempts} answers{q.accuracy_pct !== null && ` · ${q.accuracy_pct}% correct`}. HTML is sanitised on the server (nh3) and again in the browser (DOMPurify). Math: <code>\( … \)</code>.</>}
      </PageHeader>
      <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Card className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Input label="External ID" maxLength={40} value={form.external_id} onChange={(e) => set({ external_id: e.target.value })} hint="Optional; used by CSV import" />
          <Select label="Skill" value={form.skill_code} onChange={(e) => set({ skill_code: e.target.value })}>
            {skills.map((s) => <option key={s.code} value={s.code}>{s.code} — {s.name}</option>)}
          </Select>
          <Select label="Difficulty" value={form.difficulty} onChange={(e) => set({ difficulty: e.target.value })}>
            <option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option>
          </Select>
          <Select label="Type" value={form.qtype} onChange={(e) => set({ qtype: e.target.value as Form["qtype"] })}>
            <option value="mcq">Multiple choice</option><option value="spr">Student-produced response</option>
          </Select>
          <Select label="Source" value={form.source} onChange={(e) => set({ source: e.target.value })}>
            <option value="admin">Admin</option><option value="original">Original</option><option value="collegeboard">College Board Question Bank</option>
          </Select>
          <div className="flex items-end pb-2"><Checkbox label="Active (visible to students)" checked={form.is_active} onChange={(v) => set({ is_active: v })} /></div>
        </Card>
        <Card className="space-y-5">
          <HtmlField label="Passage / stimulus (HTML)" value={form.stimulus_html} onChange={(v) => set({ stimulus_html: v })} rows={6} />
          <HtmlField label="Question (HTML)" value={form.stem_html} onChange={(v) => set({ stem_html: v })} />
          {form.qtype === "mcq" ? (
            <fieldset className="space-y-3">
              <legend className="mb-2 text-sm font-semibold text-ink">Choices (select the correct one)</legend>
              {form.choices.map((c, i) => (
                <div key={c.label} className="grid items-center gap-3 sm:grid-cols-[auto_1fr_1fr]">
                  <label className="flex items-center gap-2 font-bold"><input type="radio" name="correct" checked={c.is_correct} onChange={() => setChoice(i, { is_correct: true })} className="accent-[var(--primary)]" />{c.label}</label>
                  <input className="input font-mono text-sm" aria-label={`Choice ${c.label}`} value={c.content_html} onChange={(e) => setChoice(i, { content_html: e.target.value })} />
                  <div className="rounded-input bg-hero px-3 py-2"><HtmlContent html={c.content_html || "—"} /></div>
                </div>
              ))}
            </fieldset>
          ) : (
            <Input label="Accepted answers" hint="Separate with |, e.g. 3/10 | 0.3" value={form.spr_answers} onChange={(e) => set({ spr_answers: e.target.value })} />
          )}
          <HtmlField label="Explanation (HTML)" value={form.explanation_html} onChange={(v) => set({ explanation_html: v })} />
          <div className="flex justify-end"><Button type="submit" arrow loading={save.isPending}>{isNew ? "Create question" : "Save changes"}</Button></div>
        </Card>
      </form>
      {q && q.audit.length > 0 && (
        <Card>
          <p className="eyebrow mb-3">Audit history (question_audit)</p>
          <ul className="space-y-2 text-sm">
            {q.audit.map((a) => (
              <li key={a.id} className="rounded-xl bg-hero px-3 py-2">
                <b>{{ I: "Created", U: "Updated", D: "Deleted" }[a.action] ?? a.action}</b> by {a.changed_by_name ?? "system (seed/script)"} · {formatDateTime(a.changed_at)}
                {Object.keys(a.changes).length > 0 && a.action === "U" && (
                  <span className="text-muted"> — {Object.keys(a.changes).join(", ")}</span>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete this question?"
        footer={<><Button variant="ghost" onClick={() => setConfirmDelete(false)}>Cancel</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Delete</Button></>}>
        <p className="text-text">If students have already answered it, the question is hidden instead of deleted, so their history stays intact.</p>
      </Modal>
    </div>
  );
}
