import { useQuery } from "@tanstack/react-query";
import { api, errorMessage } from "@/api/client";
import type { Dashboard as DashboardData } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { ErrorState, Skeleton, SkeletonCard } from "@/components/ui";
import {
  ActivityCalendar,
  CountdownCard,
  DailyGoalCard,
  DomainBars,
  PredictionCard,
  RankCard,
  RecentSessions,
  SkillHeatmap,
  StreakCard,
  WeakSkills,
  WordsDueCard,
} from "@/features/dashboard/widgets";
import { greeting } from "@/lib/format";

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true">
      <Skeleton className="h-12 w-72" />
      <div className="grid gap-5 lg:grid-cols-3">
        <SkeletonCard className="lg:col-span-2" lines={4} />
        <SkeletonCard lines={3} />
      </div>
      <div className="grid gap-5 md:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} lines={2} />)}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { data: d, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<DashboardData>("/stats/dashboard"),
  });

  if (isLoading) return <DashboardSkeleton />;
  if (isError || !d) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;

  const firstName = d.full_name.split(" ")[0];
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Dashboard" title={<>{greeting()}, <span className="text-primary">{firstName}</span></>}>
        {d.totals.questions_answered > 0
          ? <>You have answered {d.totals.questions_answered} questions with {d.totals.accuracy_pct?.toFixed(0)}% accuracy and mastered {d.totals.words_mastered} words.</>
          : <>Welcome! Start with a few questions from the bank or take the diagnostic test.</>}
      </PageHeader>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2"><PredictionCard d={d} /></div>
        <DailyGoalCard d={d} />
      </div>

      <div className="grid grid-cols-2 gap-5 md:grid-cols-4">
        <CountdownCard d={d} />
        <StreakCard streak={d.streak} />
        <WordsDueCard due={d.words_due} />
        <RankCard d={d} />
      </div>

      <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
        <DomainBars domains={d.domains} />
        <WeakSkills weak={d.weak_skills} untried={d.untried_skills} />
      </div>

      <SkillHeatmap skills={d.skills} />

      <div className="grid gap-5 lg:grid-cols-2">
        <ActivityCalendar days={d.activity} />
        <RecentSessions items={d.recent} />
      </div>
    </div>
  );
}
