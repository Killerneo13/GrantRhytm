import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import type { PublicOverview, SatDates, TopicCard } from "@/api/types";
import { BRAND } from "@/app/brand";
import { Button, ButtonLink, Card, Pill, Skeleton } from "@/components/ui";
import type { CardTone } from "@/components/ui/Card";
import { cn } from "@/lib/cn";

const TOPIC_TONES: CardTone[] = ["blue", "lavender", "olive", "yellow"];

function StartPlanCard() {
  const navigate = useNavigate();
  const { data } = useQuery({ queryKey: ["sat-dates"], queryFn: () => api<SatDates>("/public/sat-dates", { auth: false }) });
  const [choice, setChoice] = useState<string | null>(null);

  const go = () => {
    const query = choice && choice !== "other" ? `?sat_date=${choice}` : choice === "other" ? "?sat_date=other" : "";
    navigate(`/register${query}`);
  };

  return (
    <Card accent className="w-full max-w-md p-6 sm:p-7">
      <p className="eyebrow mb-2">Start your plan</p>
      <h3 className="mb-1 text-2xl">When is your SAT?</h3>
      <p className="mb-5 text-sm text-muted">We’ll split the work into daily steps until test day.</p>
      <div className="mb-3 flex flex-wrap gap-2" role="radiogroup" aria-label="SAT date">
        {data
          ? data.dates.map((d) => (
              <button
                key={d.date}
                type="button"
                role="radio"
                aria-checked={choice === d.date}
                onClick={() => setChoice(d.date)}
                className={cn(
                  "rounded-pill border-[1.5px] px-3.5 py-1.5 text-sm font-semibold transition",
                  choice === d.date ? "border-primary bg-primary-soft text-primary" : "border-line bg-surface text-ink hover:border-ink",
                )}
              >
                {d.label}
              </button>
            ))
          : Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8 w-28 rounded-pill" />)}
        <button
          type="button"
          role="radio"
          aria-checked={choice === "other"}
          onClick={() => setChoice("other")}
          className={cn(
            "rounded-pill border-[1.5px] px-3.5 py-1.5 text-sm font-semibold",
            choice === "other" ? "border-primary bg-primary-soft text-primary" : "border-line bg-surface text-ink hover:border-ink",
          )}
        >
          Other
        </button>
      </div>
      {data && <p className="mb-5 text-xs text-muted">{data.note}</p>}
      <Button arrow className="w-full" onClick={go}>
        Build my plan
      </Button>
    </Card>
  );
}

function LiveNumbers({ data }: { data?: PublicOverview }) {
  const items = [
    { label: "original questions", value: data?.questions },
    { label: "SAT words with RU/KZ", value: data?.words },
    { label: "students practicing", value: data?.students },
    { label: "answers checked", value: data?.answers },
  ];
  return (
    <section aria-label="Live numbers" className="border-y border-line bg-surface">
      <div className="container-page grid grid-cols-2 gap-6 py-8 md:grid-cols-4">
        {items.map((item) => (
          <div key={item.label}>
            <p className="font-display text-4xl font-extrabold tracking-tightest text-ink">
              {item.value === undefined ? <Skeleton className="h-9 w-20" /> : item.value.toLocaleString()}
            </p>
            <p className="text-sm text-muted">{item.label}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function TopicCardView({ topic, tone }: { topic: TopicCard; tone: CardTone }) {
  const isMath = topic.section_code === "MATH";
  return (
    <Card tone={tone} className="flex h-full flex-col">
      <div className="mb-6 flex items-start justify-between gap-3">
        <span aria-hidden className={cn("text-4xl font-bold text-ink", topic.glyph === "Aa" ? "font-serif" : "font-display")}>
          {topic.glyph}
        </span>
        <Pill tone="ink" dot>{isMath ? "Math" : "Reading & Writing"}</Pill>
      </div>
      <h3 className="mb-2 text-xl">{topic.title}</h3>
      <p className="mb-5 flex-1 text-[15px] text-text">{topic.summary}</p>
      <p className="mb-4 text-sm text-muted">
        {topic.question_count} questions
        {topic.accuracy_pct !== null && <> · {Math.round(topic.accuracy_pct)}% avg. accuracy</>}
        {topic.learners > 0 && <> · {topic.learners} learners</>}
      </p>
      <Link to={`/lessons/${topic.slug}`} className="link-arrow">
        Explore →
      </Link>
    </Card>
  );
}

const STEPS = [
  { n: "01", title: "Set your goal", text: "Pick your test date and target score. Qadam turns the gap into a daily plan of questions and words." },
  { n: "02", title: "Practice one skill at a time", text: "Filter the question bank by the 29 official skills, learn the rule in a short lesson, and drill your weak spots." },
  { n: "03", title: "Test and track", text: "Take an adaptive practice test, see your estimated score, and let the dashboard show what to fix next." },
];

export default function Landing() {
  const { data, isError } = useQuery({
    queryKey: ["public-overview"],
    queryFn: () => api<PublicOverview>("/public/overview", { auth: false }),
  });

  return (
    <>
      <section className="bg-hero">
        <div className="container-page grid items-center gap-12 py-16 md:py-24 lg:grid-cols-[1.25fr_1fr]">
          <div>
            <p className="eyebrow mb-5">Free Digital SAT prep · made in Kazakhstan</p>
            <h1 className="mb-6">
              Your SAT score, one <span className="text-primary">step</span> at a time.
            </h1>
            <p className="mb-8 max-w-xl text-lg text-text">
              {BRAND.name} brings practice questions, an adaptive mock test, SAT vocabulary with Russian and Kazakh
              translations and honest analytics into one place — and remembers every answer you give.
            </p>
            <div className="flex flex-wrap gap-3">
              <ButtonLink to="/register" size="lg" arrow>Start practicing</ButtonLink>
              <ButtonLink to="/login" size="lg" variant="secondary">I have an account</ButtonLink>
            </div>
          </div>
          <div className="flex justify-center lg:justify-end">
            <StartPlanCard />
          </div>
        </div>
      </section>

      <LiveNumbers data={data} />

      <section id="topics" className="container-page scroll-mt-20 py-20">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="eyebrow mb-3">Lessons</p>
            <h2>One skill at a time</h2>
          </div>
          <p className="max-w-md text-text">
            Each topic is a short rule, a few practice questions and the traps the test writers use. Stats below are live
            from the database.
          </p>
        </div>
        {isError && <p className="text-red">Could not load topics.</p>}
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {data
            ? data.topics.map((t, i) => <TopicCardView key={t.slug} topic={t} tone={TOPIC_TONES[i % TOPIC_TONES.length]} />)
            : Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-72 rounded-card" />)}
        </div>
      </section>

      <section id="how" className="scroll-mt-20 bg-surface py-20">
        <div className="container-page">
          <p className="eyebrow mb-3">How it works</p>
          <h2 className="mb-12">Three steps to test day</h2>
          <ol className="grid gap-8 md:grid-cols-3">
            {STEPS.map((s) => (
              <li key={s.n} className="border-t-[1.5px] border-ink pt-5">
                <p className="mb-3 font-display text-5xl font-extrabold tracking-tightest text-primary">{s.n}</p>
                <h3 className="mb-2 text-xl">{s.title}</h3>
                <p className="text-text">{s.text}</p>
              </li>
            ))}
          </ol>
          <div className="mt-12">
            <ButtonLink to="/register" variant="accent" arrow>Create a free account</ButtonLink>
          </div>
        </div>
      </section>
    </>
  );
}
