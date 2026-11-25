import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { ImportJob, ImportReport } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, Card, DataTable, Pill, Tabs, toast, type Column } from "@/components/ui";
import { AdminTabs } from "@/features/admin/AdminTabs";
import { formatDateTime } from "@/lib/format";

type Kind = "questions" | "vocab";

function ReportView({ report }: { report: ImportReport }) {
  const previewKeys = report.preview[0] ? Object.keys(report.preview[0]) : [];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <Pill tone={report.status === "completed" ? "green" : "red"} dot>{report.status}</Pill>
        <Pill tone="neutral">{report.rows_total} rows</Pill>
        <Pill tone="green">{report.rows_valid} valid</Pill>
        {report.rows_failed > 0 && <Pill tone="red">{report.rows_failed} with errors</Pill>}
        <Pill tone="blue">{report.dry_run ? "would insert" : "inserted"} {report.inserted} · {report.dry_run ? "would update" : "updated"} {report.updated}</Pill>
      </div>
      <div>
        <p className="eyebrow mb-2">Columns</p>
        <div className="flex flex-wrap gap-1.5 text-xs">
          {Object.entries(report.columns_mapped).map(([field, header]) => (
            <span key={field} className={`rounded-pill px-2.5 py-1 ${header ? "bg-[#E4F6E1] text-green-ink" : "bg-hero text-muted"}`}>{field} ← {header ?? "not found"}</span>
          ))}
        </div>
        {report.missing_required.length > 0 && <p className="mt-2 text-sm text-red">Missing required columns: {report.missing_required.join(", ")}. Edit data/import_mapping.yaml or upload a mapping file.</p>}
      </div>
      {report.errors.length > 0 && (
        <div>
          <p className="eyebrow mb-2">Errors</p>
          <div className="max-h-64 overflow-y-auto rounded-input border border-line">
            <table className="w-full text-left text-sm">
              <thead className="bg-bg text-xs uppercase text-muted"><tr><th className="px-3 py-2">Row</th><th className="px-3 py-2">Field</th><th className="px-3 py-2">Problem</th></tr></thead>
              <tbody>{report.errors.map((e, i) => <tr key={i} className="border-t border-line"><td className="px-3 py-2 font-mono">{e.row}</td><td className="px-3 py-2">{e.field ?? "—"}</td><td className="px-3 py-2 text-red">{e.message}</td></tr>)}</tbody>
            </table>
          </div>
        </div>
      )}
      {report.preview.length > 0 && (
        <div>
          <p className="eyebrow mb-2">Preview (first {report.preview.length} valid rows)</p>
          <div className="relative overflow-x-auto rounded-input border border-line">
            <table className="w-full text-left text-xs">
              <thead className="bg-bg uppercase text-muted"><tr>{previewKeys.map((k) => <th key={k} className="px-3 py-2">{k}</th>)}</tr></thead>
              <tbody>{report.preview.map((row, i) => <tr key={i} className="border-t border-line">{previewKeys.map((k) => <td key={k} className="max-w-[260px] truncate px-3 py-2">{String(row[k] ?? "")}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AdminImport() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>("questions");
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const jobs = useQuery({ queryKey: ["admin", "jobs"], queryFn: () => api<ImportJob[]>("/admin/import-jobs") });

  const run = useMutation({
    mutationFn: (dryRun: boolean) => {
      const form = new FormData();
      form.append("file", file!);
      if (mapping) form.append("mapping", mapping);
      return api<ImportReport>(`/admin/import/${kind}`, { method: "POST", form, query: { dry_run: dryRun } });
    },
    onSuccess: (r) => {
      setReport(r);
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      if (!r.dry_run && r.status === "completed") toast.success(`Imported: ${r.inserted} new, ${r.updated} updated`);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const jobColumns: Column<ImportJob>[] = [
    { key: "f", header: "File", cell: (j) => <span className="font-semibold">{j.filename}</span> },
    { key: "k", header: "Kind", cell: (j) => <span className="text-sm">{j.kind}{j.is_dry_run && " · dry run"}</span> },
    { key: "s", header: "Result", cell: (j) => <Pill tone={j.status === "completed" ? (j.rows_failed ? "yellow" : "green") : "red"}>{j.is_dry_run ? `${j.rows_total - j.rows_failed} valid` : `+${j.rows_inserted} / ~${j.rows_updated}`} · {j.rows_failed} err</Pill> },
    { key: "u", header: "By", cell: (j) => <span className="text-sm text-muted">{j.created_by_name ?? "CLI"}</span>, hideOnMobile: true },
    { key: "d", header: "When", cell: (j) => <span className="text-xs text-muted">{formatDateTime(j.started_at)}</span>, hideOnMobile: true },
  ];

  return (
    <div>
      <PageHeader eyebrow="Admin" title="Import CSV">
        Upload a CSV, check it with a dry run (nothing is saved), then import. Re-importing the same file updates rows by external ID instead of duplicating them.
      </PageHeader>
      <AdminTabs />
      <Card className="mb-6 space-y-5">
        <Tabs label="What to import" value={kind} onChange={(k) => { setKind(k); setReport(null); }} items={[{ value: "questions", label: "Questions" }, { value: "vocab", label: "Vocabulary" }]} />
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block">
            <span className="mb-1.5 block text-sm font-semibold text-ink">CSV file</span>
            <input ref={fileInput} type="file" accept=".csv,text/csv" className="input" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setReport(null); }} />
            <span className="mt-1 block text-xs text-muted">Try data/{kind === "questions" ? "sample_questions.csv or sample_questions_with_errors.csv" : "vocab.csv"} from the repository.</span>
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm font-semibold text-ink">Mapping (optional)</span>
            <input type="file" accept=".yaml,.yml" className="input" onChange={(e) => setMapping(e.target.files?.[0] ?? null)} />
            <span className="mt-1 block text-xs text-muted">Default: data/import_mapping.yaml on the server.</span>
          </label>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" disabled={!file} loading={run.isPending && run.variables === true} onClick={() => run.mutate(true)}>Check file (dry run)</Button>
          <Button arrow disabled={!file || !report?.dry_run || report.rows_valid === 0} loading={run.isPending && run.variables === false} onClick={() => run.mutate(false)}>
            Import {report?.dry_run ? report.rows_valid : ""} rows
          </Button>
        </div>
        {report && <ReportView report={report} />}
      </Card>
      <h2 className="mb-4 text-2xl">Import history</h2>
      {jobs.data && <DataTable columns={jobColumns} rows={jobs.data} rowKey={(j) => j.id} empty={<p className="text-muted">No imports yet.</p>} />}
    </div>
  );
}
