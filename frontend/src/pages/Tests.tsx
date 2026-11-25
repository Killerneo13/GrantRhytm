import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { AttemptHistoryItem, MockTest, TestCurrent } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, Card, DataTable, EmptyState, ErrorState, Modal, Pill, SkeletonCard, toast, type Column } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

function Instructions({ test, onClose }: { test: MockTest; onClose: () => void }) {
  const navigate = useNavigate();
  const start = useMutation({
    mutationFn: () => api<TestCurrent>(`/mock-tests/${test.id}/attempts`, { method: "POST" }),
    onSuccess: (current) => navigate(`/tests/${current.attempt_id}`),
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Modal open onClose={onClose} title={test.title} wide
      footer={<><Button variant="ghost" onClick={onClose}>Not now</Button><Button arrow loading={start.isPending} onClick={() => start.mutate()}>Start the test</Button></>}>
      <div className="space-y-4 text-text">
        <p>{test.description}</p>
        <ol className="space-y-2">
          {test.sections.map((s, i) => (
            <li key={s.code} className="flex items-center justify-between rounded-2xl bg-hero px-4 py-3">
              <span className="font-semibold text-ink">{i + 1}. {s.name}</span>
              <span className="text-sm">2 modules · {s.questions} questions · {s.minutes} min</span>
            </li>
          ))}
        </ol>
        <div className="callout text-sm">
          <p className="mb-1 font-semibold">✦ How it works</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>Module 2 of each section is adaptive: it gets harder if you do well in module 1.</li>
            <li>The timer runs on the server. Leaving the page does not pause it — but you can come back and continue where you stopped.</li>
            <li>Before submitting a module you can review the questions you skipped or marked. After submitting you cannot go back.</li>
            <li>There is a {Math.round(test.break_sec / 60)}-minute break between the sections (you can skip it).</li>
            <li>Your score is an approximate estimate, not an official College Board score.</li>
          </ul>
        </div>
      </div>
    </Modal>
  );
}

export default function Tests() {
  const [open, setOpen] = useState<MockTest | null>(null);
  const tests = useQuery({ queryKey: ["mock-tests"], queryFn: () => api<MockTest[]>("/mock-tests") });
  const history = useQuery({ queryKey: ["test-history"], queryFn: () => api<AttemptHistoryItem[]>("/test-attempts") });

  const columns: Column<AttemptHistoryItem>[] = [
    { key: "t", header: "Test", cell: (a) => <span className="font-semibold">{a.title}</span> },
    { key: "d", header: "Started", cell: (a) => <span className="text-sm text-muted">{formatDateTime(a.started_at)}</span> },
    { key: "s", header: "R&W / Math", cell: (a) => (a.rw_scaled ? <span className="tabular-nums">{a.rw_scaled} / {a.math_scaled}</span> : "—"), hideOnMobile: true },
    {
      key: "total",
      header: "Total",
      cell: (a) => a.status === "finished"
        ? <Link to={`/tests/${a.id}/report`} className="font-display text-lg font-extrabold no-underline">{a.total_scaled}</Link>
        : <Link to={`/tests/${a.id}`}><Pill tone="yellow" dot>Resume</Pill></Link>,
    },
  ];

  return (
    <div>
      <PageHeader eyebrow="Practice tests" title="Adaptive practice tests">
        Same structure as the Digital SAT: two Reading and Writing modules, a break, two Math modules. Module 2 adapts to how you did in module 1.
      </PageHeader>
      {tests.isLoading && <SkeletonCard lines={4} />}
      {tests.isError && <ErrorState message={errorMessage(tests.error)} onRetry={() => tests.refetch()} />}
      <div className="grid gap-5 md:grid-cols-2">
        {tests.data?.map((t) => (
          <Card key={t.id} accent className="flex flex-col">
            <div className="mb-3 flex items-center justify-between gap-2">
              <p className="eyebrow">{t.total_questions} questions · {t.total_minutes} min</p>
              {t.last_total && <Pill tone="blue">Last score {t.last_total}</Pill>}
            </div>
            <h3 className="mb-2 text-2xl">{t.title}</h3>
            <p className="mb-5 flex-1 text-text">{t.description}</p>
            <div className="flex flex-wrap gap-3">
              {t.active_attempt_id ? (
                <Link to={`/tests/${t.active_attempt_id}`} className="no-underline"><Button arrow>Resume test</Button></Link>
              ) : (
                <Button arrow onClick={() => setOpen(t)}>{t.attempts_finished ? "Take again" : "Start"}</Button>
              )}
            </div>
          </Card>
        ))}
      </div>
      <h2 className="mb-4 mt-12 text-2xl">Your attempts</h2>
      {history.data && (
        <DataTable columns={columns} rows={history.data} rowKey={(a) => a.id}
          empty={<EmptyState title="No attempts yet" glyph="◷">Your scores will appear here after your first test.</EmptyState>} />
      )}
      {open && <Instructions test={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
