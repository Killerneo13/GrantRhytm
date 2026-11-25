import { useQuery } from "@tanstack/react-query";
import { api, errorMessage } from "@/api/client";
import type { Leaderboard as Board } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Card, EmptyState, ErrorState, SkeletonCard } from "@/components/ui";
import { cn } from "@/lib/cn";
import { formatDate, formatDateTime } from "@/lib/format";

const MEDALS: Record<number, string> = { 1: "bg-[#F6C744]", 2: "bg-[#C9CED8]", 3: "bg-[#D9A06A]" };

export default function Leaderboard() {
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ["leaderboard"], queryFn: () => api<Board>("/leaderboard") });
  return (
    <div>
      <PageHeader eyebrow="Leaderboard" title="This week’s top learners">
        XP earned since Monday {data?.week_starts_at && `(${formatDate(data.week_starts_at)})`}: correct answers, finished sessions and tests, reviewed words.
      </PageHeader>
      {isLoading && <SkeletonCard lines={8} />}
      {isError && <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />}
      {data && data.entries.length === 0 && <EmptyState title="No one on the board yet" glyph="★">Answer a question to become the first.</EmptyState>}
      {data && data.entries.length > 0 && (
        <Card padded={false} className="overflow-hidden">
          <ol>
            {data.entries.map((e) => (
              <li key={e.user_id} aria-current={e.is_me ? "true" : undefined}
                className={cn("flex items-center gap-4 border-b border-line px-5 py-3.5 last:border-0", e.is_me && "bg-primary-soft")}>
                <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-display font-extrabold text-ink", MEDALS[e.rank] ?? "bg-hero")}>{e.rank}</span>
                <span className="min-w-0 flex-1 truncate font-semibold text-ink">{e.full_name}{e.is_me && <span className="ml-2 text-sm text-primary">(you)</span>}</span>
                <span className="hidden text-sm text-muted sm:block">{e.total_xp.toLocaleString()} total</span>
                <span className="w-24 text-right font-display text-xl font-extrabold text-ink">{e.weekly_xp}<span className="ml-1 text-sm">XP</span></span>
              </li>
            ))}
          </ol>
        </Card>
      )}
      {data?.me && !data.entries.some((e) => e.is_me) && (
        <p className="mt-4 text-sm">Your place: <b>#{data.me.rank}</b> with {data.me.weekly_xp} XP</p>
      )}
      {data?.refreshed_at && <p className="mt-4 text-xs text-muted">Updated {formatDateTime(data.refreshed_at)} · refreshes every few minutes (materialized view).</p>}
    </div>
  );
}
