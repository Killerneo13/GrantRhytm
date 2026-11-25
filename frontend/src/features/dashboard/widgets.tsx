import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import type { AccuracyRow, ActivityDay, Dashboard, RecentItem, WeakSkill } from "@/api/types";
import { ButtonLink, Card, CardHeader, Pill, ProgressBar, ProgressRing } from "@/components/ui";
import { cn } from "@/lib/cn";
import { formatDate, formatDateTime, pct } from "@/lib/format";
import { useMediaQuery } from "@/lib/useMediaQuery";

export function accuracyTone(acc: number | null): "none" | "low" | "mid" | "high" {
  if (acc === null) return "none";
  return acc < 50 ? "low" : acc < 70 ? "mid" : "high";
}

export function PredictionCard({ d }: { d: Dashboard }) {
  const p = d.prediction;
  return (
    <Card accent className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <ProgressRing value={p.total ?? 0} max={1600} marker={d.target_score} label={`Predicted score ${p.total ?? "not available"} of 1600`}>
        <span className="eyebrow">Estimate</span>
        <span className="font-display text-4xl font-extrabold tracking-tightest text-ink">{p.total ?? "—"}</span>
        {p.low !== null && <span className="text-xs text-muted">{p.low}–{p.high}</span>}
      </ProgressRing>
      <div className="flex-1 text-center sm:text-left">
        <p className="eyebrow mb-1">Predicted score vs. target</p>
        {p.total !== null ? (
          <>
            <p className="mb-2 text-lg text-ink">
              <b>{p.total}</b> now · target <b>{d.target_score ?? "not set"}</b>
              {d.target_score && p.total < d.target_score && <> · <span className="text-primary">{d.target_score - p.total} to go</span></>}
            </p>
            <p className="text-sm text-text">R&W {p.rw} · Math {p.math}</p>
            <p className="mt-2 text-xs text-muted">
              {p.source === "test" ? "From your latest practice test. " : "From your difficulty-weighted accuracy. "}
              {p.note}.
            </p>
          </>
        ) : (
          <p className="text-sm text-text">Answer at least 5 questions in each section or take the diagnostic test to get an estimate.</p>
        )}
        <div className="mt-4 flex flex-wrap justify-center gap-2 sm:justify-start">
          <ButtonLink to="/tests" size="sm" variant="secondary">Take a practice test</ButtonLink>
        </div>
      </div>
    </Card>
  );
}

export function CountdownCard({ d }: { d: Dashboard }) {
  return (
    <Card tone="blue">
      <p className="eyebrow mb-1 text-primary-dark">Test day</p>
      {d.days_to_sat !== null ? (
        <>
          <p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{d.days_to_sat}</p>
          <p className="text-sm text-text">days until {formatDate(d.sat_date)}</p>
        </>
      ) : (
        <>
          <p className="mb-2 font-display text-2xl font-extrabold text-ink">No date yet</p>
          <Link to="/profile" className="text-sm font-semibold">Set your SAT date →</Link>
        </>
      )}
    </Card>
  );
}

export function StreakCard({ streak }: { streak: number }) {
  return (
    <Card tone="yellow">
      <p className="eyebrow mb-1 text-yellow-ink">Streak</p>
      <p className="font-display text-5xl font-extrabold tracking-tightest text-ink">
        {streak}
        <span aria-hidden className="ml-1 text-3xl">✦</span>
      </p>
      <p className="text-sm text-text">{streak === 1 ? "day" : "days"} in a row{streak === 0 && " — answer one question to start"}</p>
    </Card>
  );
}

export function DailyGoalCard({ d }: { d: Dashboard }) {
  const g = d.daily_goal;
  return (
    <Card>
      <CardHeader eyebrow="Today" title="Daily goal" action={<Link to="/tools/study-plan" className="text-sm font-semibold">Plan →</Link>} />
      <div className="space-y-4">
        <div>
          <div className="mb-1.5 flex justify-between text-sm"><span className="font-semibold text-ink">Questions</span><span className="tabular-nums text-muted">{g.questions_done}/{g.questions_goal}</span></div>
          <ProgressBar value={g.questions_done} max={g.questions_goal} tone={g.questions_done >= g.questions_goal ? "green" : "primary"} label="Questions today" />
        </div>
        <div>
          <div className="mb-1.5 flex justify-between text-sm"><span className="font-semibold text-ink">Words</span><span className="tabular-nums text-muted">{g.words_done}/{g.words_goal}</span></div>
          <ProgressBar value={g.words_done} max={Math.max(g.words_goal, 1)} tone={g.words_done >= g.words_goal ? "green" : "primary"} label="Words today" />
        </div>
      </div>
    </Card>
  );
}

export function DomainBars({ domains }: { domains: AccuracyRow[] }) {
  const narrow = useMediaQuery("(max-width: 640px)");
  // На узком экране подписи оси — коды доменов (INI, ALG…), полное название — во всплывающей подсказке.
  const data = domains.map((row) => ({
    name: narrow ? row.code : row.name, full: row.name, value: row.accuracy_pct ?? 0, attempts: row.attempts, section: row.section_code,
  }));
  return (
    <Card className="min-w-0">
      <CardHeader eyebrow="Accuracy" title="By domain" />
      <div className="h-[320px]" role="img" aria-label="Accuracy by domain bar chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24, top: 0, bottom: 0 }}>
            <CartesianGrid horizontal={false} stroke="#DDE3F0" />
            <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fill: "#6B7290", fontSize: 12 }} />
            <YAxis type="category" dataKey="name" width={narrow ? 44 : 128} tick={{ fill: "#0E1220", fontSize: 12 }} interval={0} />
            <ChartTooltip
              cursor={{ fill: "#EEF3FD" }}
              formatter={(value, _name, item) => {
                const row = item.payload as { attempts: number; full: string };
                return [`${Number(value).toFixed(1)}% (${row.attempts} answers)`, row.full];
              }}
            />
            <Bar dataKey="value" radius={[0, 8, 8, 0]} barSize={18}>
              {data.map((row) => (
                <Cell key={row.name} fill={row.section === "RW" ? "#2456E5" : "#6B4FA8"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex gap-4 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-primary" />Reading & Writing</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-purple" />Math</span>
      </div>
    </Card>
  );
}

const HEAT: Record<ReturnType<typeof accuracyTone>, string> = {
  none: "bg-hero text-muted",
  low: "bg-red-soft text-red",
  mid: "bg-yellow-soft text-yellow-ink",
  high: "bg-[#E4F6E1] text-green-ink",
};

export function SkillHeatmap({ skills }: { skills: AccuracyRow[] }) {
  const domains = Array.from(new Set(skills.map((s) => s.domain_name)));
  return (
    <Card>
      <CardHeader eyebrow="All 29 skills" title="Skill heatmap" action={<Link to="/questions" className="text-sm font-semibold">Bank →</Link>} />
      <div className="space-y-4">
        {domains.map((domain) => (
          <div key={domain}>
            <p className="mb-1.5 text-xs font-semibold text-muted">{domain}</p>
            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 md:grid-cols-4">
              {skills.filter((s) => s.domain_name === domain).map((s) => (
                <Link
                  key={s.code}
                  to={`/questions?skills=${s.code}`}
                  title={`${s.name}: ${pct(s.accuracy_pct)} (${s.attempts} answers)`}
                  className={cn("rounded-lg px-2.5 py-2 text-xs no-underline transition hover:ring-2 hover:ring-primary", HEAT[accuracyTone(s.accuracy_pct)])}
                >
                  <span className="block truncate font-semibold">{s.name}</span>
                  <span className="tabular-nums">{s.attempts ? pct(s.accuracy_pct) : "not started"}</span>
                </Link>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap gap-3 text-xs text-muted">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-red-soft ring-1 ring-red" />&lt; 50%</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-yellow-soft ring-1 ring-yellow-line" />50–69%</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#E4F6E1] ring-1 ring-green" />70%+</span>
      </div>
    </Card>
  );
}

const ACTIVITY_COLORS = ["#EEF3FD", "#DCE6FB", "#A9C0F4", "#5F86EC", "#2456E5"];
function activityLevel(day: ActivityDay): number {
  const n = day.questions + day.words;
  return n === 0 ? 0 : n < 10 ? 1 : n < 20 ? 2 : n < 30 ? 3 : 4;
}

export function ActivityCalendar({ days }: { days: ActivityDay[] }) {
  const weeks: ActivityDay[][] = [];
  days.forEach((day, i) => {
    if (i % 7 === 0) weeks.push([]);
    weeks[weeks.length - 1].push(day);
  });
  const activeDays = days.filter((d) => d.questions + d.words > 0).length;
  return (
    <Card>
      <CardHeader eyebrow="Last 12 weeks" title="Activity" action={<span className="text-sm text-muted">{activeDays} active days</span>} />
      <div className="flex gap-1 overflow-x-auto pb-1" role="img" aria-label={`Activity calendar: ${activeDays} active days in 12 weeks`}>
        <div className="mr-1 grid grid-rows-7 gap-1 text-[10px] text-muted">
          {["Mon", "", "Wed", "", "Fri", "", "Sun"].map((d, i) => <span key={i} className="h-4 leading-4">{d}</span>)}
        </div>
        {weeks.map((week, wi) => (
          <div key={wi} className="grid grid-rows-7 gap-1">
            {week.map((day) => (
              <span
                key={day.date}
                title={`${formatDate(day.date)}: ${day.questions} questions, ${day.words} words, ${day.xp} XP`}
                className="block h-4 w-4 rounded-[4px]"
                style={{ background: ACTIVITY_COLORS[activityLevel(day)] }}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-1.5 text-xs text-muted">
        Less {ACTIVITY_COLORS.map((c) => <span key={c} className="h-3 w-3 rounded-[3px]" style={{ background: c }} />)} More
      </div>
    </Card>
  );
}

export function WeakSkills({ weak, untried }: { weak: WeakSkill[]; untried: WeakSkill[] }) {
  return (
    <Card>
      <CardHeader eyebrow="Focus" title="Weakest skills" />
      {weak.length === 0 && <p className="mb-3 text-sm text-text">Answer at least 5 questions in a skill to see where you lose points.</p>}
      <ul className="space-y-3">
        {weak.map((s) => (
          <li key={s.code} className="flex items-center justify-between gap-3 rounded-2xl bg-red-soft px-4 py-3">
            <div className="min-w-0">
              <p className="truncate font-semibold text-ink">{s.name}</p>
              <p className="text-xs text-text">{s.domain_name} · {pct(s.accuracy_pct)} of {s.attempts}</p>
            </div>
            <ButtonLink to={`/questions?skills=${s.code}&practice=1`} size="sm" arrow>Practice now</ButtonLink>
          </li>
        ))}
      </ul>
      {untried.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-xs font-semibold text-muted">Not started yet</p>
          <div className="flex flex-wrap gap-2">
            {untried.map((s) => (
              <Link key={s.code} to={`/questions?skills=${s.code}`} className="no-underline"><Pill tone="lavender">{s.name}</Pill></Link>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

function recentLink(item: RecentItem): string {
  if (item.kind === "test") return item.status === "finished" ? `/tests/${item.id}/report` : `/tests/${item.id}`;
  return item.status === "active" ? `/practice/${item.id}` : `/practice/${item.id}/results`;
}

export function RecentSessions({ items }: { items: RecentItem[] }) {
  return (
    <Card>
      <CardHeader eyebrow="History" title="Recent sessions" />
      {items.length === 0 ? (
        <p className="text-sm text-text">No sessions yet. Start one from the question bank.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={`${item.kind}-${item.id}`}>
              <Link to={recentLink(item)} className="flex items-center justify-between gap-3 py-2.5 no-underline">
                <div className="min-w-0">
                  <p className="truncate font-semibold text-ink">{item.title}</p>
                  <p className="text-xs text-muted">{formatDateTime(item.started_at)}</p>
                </div>
                {item.kind === "test" ? (
                  <Pill tone={item.status === "finished" ? "blue" : "yellow"}>{item.score ?? item.status.replace("_", " ")}</Pill>
                ) : (
                  <Pill tone={item.status === "active" ? "yellow" : "green"}>
                    {item.status === "active" ? "in progress" : `${item.correct}/${item.total}`}
                  </Pill>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function WordsDueCard({ due }: { due: number }) {
  return (
    <Card tone="lavender">
      <p className="eyebrow mb-1 text-purple">Vocabulary</p>
      <p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{due}</p>
      <p className="mb-3 text-sm text-text">{due === 1 ? "word is" : "words are"} due for review</p>
      {due > 0 ? <Pill tone="lavender" dot>Due today</Pill> : <Pill tone="green" dot>All caught up</Pill>}
      <div className="mt-4"><ButtonLink to="/vocab/review" size="sm" variant="secondary">Review now</ButtonLink></div>
    </Card>
  );
}

export function RankCard({ d }: { d: Dashboard }) {
  const r = d.leaderboard;
  return (
    <Card tone="olive">
      <p className="eyebrow mb-1">This week</p>
      <p className="font-display text-5xl font-extrabold tracking-tightest text-ink">{r.weekly_xp}<span className="ml-1 text-2xl">XP</span></p>
      <p className="mb-3 text-sm text-text">
        {r.rank ? <>Rank <b>#{r.rank}</b> of {r.players}</> : "Not ranked yet"}
      </p>
      <Link to="/leaderboard" className="text-sm font-semibold">Leaderboard →</Link>
    </Card>
  );
}
