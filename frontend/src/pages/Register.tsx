import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { SatDates, TokenResponse } from "@/api/types";
import { Button, Card, Input, ProgressBar, Textarea } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";
import { cn } from "@/lib/cn";

type DateChoice = string | "other" | "unsure" | null;
const STEP_TITLES = ["When is your SAT?", "Where are you now, and where are you going?", "Your goal, in one sentence"];

function ScoreField({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <label htmlFor={label} className="text-sm font-semibold text-ink">{label}</label>
        <span className="font-display text-3xl font-extrabold tracking-tightest text-ink">{value}</span>
      </div>
      <input
        id={label}
        type="range"
        min={400}
        max={1600}
        step={10}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-[var(--primary)]"
      />
      <div className="flex justify-between text-xs text-muted"><span>400</span><span>1600</span></div>
    </div>
  );
}

export default function Register() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const setSession = useAuth((s) => s.setSession);
  const { data: dates } = useQuery({ queryKey: ["sat-dates"], queryFn: () => api<SatDates>("/public/sat-dates", { auth: false }) });

  const initial = params.get("sat_date");
  const [step, setStep] = useState(0);
  const [dateChoice, setDateChoice] = useState<DateChoice>(initial === "other" ? "other" : initial);
  const [otherDate, setOtherDate] = useState("");
  const [current, setCurrent] = useState(1100);
  const [target, setTarget] = useState(1400);
  const [goal, setGoal] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const satDate = dateChoice === "other" ? otherDate || null : dateChoice === "unsure" ? null : dateChoice;
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Almaty";

  const register = useMutation({
    mutationFn: () =>
      api<TokenResponse>("/auth/register", {
        method: "POST",
        auth: false,
        body: {
          email, password, full_name: fullName, sat_date: satDate, current_score: current,
          target_score: target, goal_text: goal || null, timezone,
        },
      }),
    onSuccess: (data) => {
      setSession(data);
      navigate("/dashboard", { replace: true });
    },
  });

  const canContinue = step === 0 ? dateChoice !== null && (dateChoice !== "other" || otherDate) : step === 1 ? target >= current : true;

  return (
    <div className="container-page flex justify-center py-12">
      <Card accent className="w-full max-w-xl p-7 sm:p-9">
        <div className="mb-6">
          <p className="eyebrow mb-3">Step {step + 1} of 3</p>
          <ProgressBar value={step + 1} max={3} label="Registration progress" />
        </div>
        <h1 className="mb-6 text-[clamp(1.8rem,4vw,2.6rem)]">{STEP_TITLES[step]}</h1>

        {step === 0 && (
          <div>
            <div className="mb-4 flex flex-wrap gap-2" role="radiogroup" aria-label="SAT date">
              {dates?.dates.map((d) => (
                <button
                  key={d.date}
                  type="button"
                  role="radio"
                  aria-checked={dateChoice === d.date}
                  onClick={() => setDateChoice(d.date)}
                  className={cn("rounded-pill border-[1.5px] px-4 py-2 text-sm font-semibold",
                    dateChoice === d.date ? "border-primary bg-primary-soft text-primary" : "border-line text-ink hover:border-ink")}
                >
                  {d.label}
                </button>
              ))}
              {(["other", "unsure"] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  role="radio"
                  aria-checked={dateChoice === v}
                  onClick={() => setDateChoice(v)}
                  className={cn("rounded-pill border-[1.5px] px-4 py-2 text-sm font-semibold",
                    dateChoice === v ? "border-primary bg-primary-soft text-primary" : "border-line text-ink hover:border-ink")}
                >
                  {v === "other" ? "Other" : "Not sure yet"}
                </button>
              ))}
            </div>
            {dateChoice === "other" && (
              <Input label="Your test date" type="date" value={otherDate} min={new Date().toISOString().slice(0, 10)} onChange={(e) => setOtherDate(e.target.value)} />
            )}
            {dates && <p className="mt-3 text-xs text-muted">{dates.note}</p>}
          </div>
        )}

        {step === 1 && (
          <div className="space-y-8">
            <ScoreField label="Current score (or your best guess)" value={current} onChange={setCurrent} />
            <ScoreField label="Target score" value={target} onChange={setTarget} />
            {target < current && <p className="text-sm text-red">The target should not be lower than your current score.</p>}
            <p className="callout text-sm">✦ The gap is {Math.max(0, target - current)} points. Your study plan will size daily practice to close it.</p>
          </div>
        )}

        {step === 2 && (
          <form
            id="register-form"
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              register.mutate();
            }}
          >
            <Textarea
              label="Goal"
              placeholder="e.g. Score 1450 to apply for a scholarship at a US university"
              maxLength={200}
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              hint={`${goal.length}/200`}
            />
            <Input label="Full name" autoComplete="name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            <Input label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input
              label="Password"
              type="password"
              autoComplete="new-password"
              required
              minLength={8}
              hint="At least 8 characters with letters and digits"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {register.isError && <p role="alert" className="rounded-input bg-red-soft px-3 py-2 text-sm text-red">{errorMessage(register.error)}</p>}
          </form>
        )}

        <div className="mt-8 flex items-center justify-between gap-3">
          {step > 0 ? (
            <Button variant="ghost" onClick={() => setStep(step - 1)}>← Back</Button>
          ) : (
            <Link to="/login" className="text-sm">I already have an account</Link>
          )}
          {step < 2 ? (
            <Button arrow disabled={!canContinue} onClick={() => setStep(step + 1)}>Continue</Button>
          ) : (
            <Button type="submit" form="register-form" arrow loading={register.isPending}>Create account</Button>
          )}
        </div>
      </Card>
    </div>
  );
}
