import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { api, errorMessage } from "@/api/client";
import type { AdminOverview as Overview } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, Card, ErrorState, Pill, SkeletonCard, toast } from "@/components/ui";
import { AdminTabs } from "@/features/admin/AdminTabs";
import { formatDate, formatDateTime, pct } from "@/lib/format";

export default function AdminOverview() {
  const queryClient = useQueryClient();
  const { data: o, isLoading, isError, error, refetch } = useQuery({ queryKey: ["admin", "overview"], queryFn: () => api<Overview>("/admin/overview") });
  const refresh = useMutation({
    mutationFn: () => api<{ refreshed_at: string }>("/admin/leaderboard/refresh", { method: "POST" }),
    onSuccess: () => { toast.success("Leaderboard refreshed"); queryClient.invalidateQueries({ queryKey: ["admin", "overview"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <div>
      <PageHeader eyebrow="Admin" title="Overview"
        action={<Button variant="secondary" loading={refresh.isPending} onClick={() => refresh.mutate()}>Refresh leaderboard</Button>} />
      <AdminTabs />
      {isLoading && <SkeletonCard lines={6} />}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      {o && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[
              { l: "Users", v: o.users, s: `${o.students} students · ${o.admins} admins` },
              { l: "Active (7 days)", v: o.active_users_7d, s: `${o.sessions_7d} sessions · ${o.tests_finished_7d} tests` },
              { l: "Questions", v: o.questions_active, s: `${o.questions_inactive} hidden · ${o.words} words` },
              { l: "Answers (7 days)", v: o.attempts_7d, s: `leaderboard ${o.leaderboard_refreshed_at ? formatDateTime(o.leaderboard_refreshed_at) : "—"}` },
            ].map((c) => (
              <Card key={c.l}><p className="eyebrow mb-1">{c.l}</p><p className="font-display text-4xl font-extrabold tracking-tightest text-ink">{c.v}</p><p className="text-xs text-muted">{c.s}</p></Card>
            ))}
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <p className="eyebrow mb-3">Answers per day</p>
              <div className="h-[240px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={o.by_day.map((d) => ({ ...d, day: formatDate(d.date, { month: "short", day: "numeric" }) }))}>
                    <CartesianGrid vertical={false} stroke="#DDE3F0" />
                    <XAxis dataKey="day" tick={{ fontSize: 12, fill: "#6B7290" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#6B7290" }} />
                    <ChartTooltip />
                    <Bar dataKey="answers" name="Answers" fill="#2456E5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card>
              <p className="eyebrow mb-3">Hardest questions (≥ 5 answers)</p>
              <ul className="divide-y divide-line">
                {o.hardest.map((h) => (
                  <li key={h.id} className="flex items-center justify-between gap-3 py-2.5">
                    <Link to={`/admin/questions/${h.id}`} className="min-w-0 truncate font-semibold no-underline">{h.external_id ?? `#${h.id}`} · {h.skill}</Link>
                    <Pill tone="red">{pct(h.accuracy_pct)} of {h.attempts}</Pill>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
          <Card>
            <div className="mb-3 flex items-center justify-between"><p className="eyebrow">Recent imports</p><Link to="/admin/import" className="text-sm font-semibold">Import →</Link></div>
            {o.recent_imports.length === 0 ? <p className="text-sm text-muted">No imports yet.</p> : (
              <ul className="divide-y divide-line text-sm">
                {o.recent_imports.map((j) => (
                  <li key={j.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span className="font-semibold text-ink">{j.filename}</span>
                    <span className="text-muted">{j.kind} · {j.is_dry_run ? "dry run" : `+${j.rows_inserted} / ~${j.rows_updated}`} · {j.rows_failed} errors · {formatDateTime(j.started_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
