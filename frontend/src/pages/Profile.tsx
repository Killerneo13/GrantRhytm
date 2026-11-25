import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { User } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { Button, Card, Input, Select, Textarea, toast } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";

const ZONES = ["Asia/Almaty", "Asia/Aqtobe", "Asia/Aqtau", "Asia/Atyrau", "Asia/Oral", "Asia/Qostanay", "Asia/Qyzylorda",
  "Asia/Tashkent", "Asia/Bishkek", "Europe/Moscow", "Europe/London", "America/New_York", "UTC"];

export default function Profile() {
  const user = useAuth((s) => s.user)!;
  const setUser = useAuth((s) => s.setUser);
  const [form, setForm] = useState({
    full_name: user.full_name, sat_date: user.sat_date ?? "", current_score: user.current_score ?? "",
    target_score: user.target_score ?? "", goal_text: user.goal_text ?? "", timezone: user.timezone,
  });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const zones = ZONES.includes(user.timezone) ? ZONES : [user.timezone, ...ZONES];

  const save = useMutation({
    mutationFn: () => api<User>("/auth/me", {
      method: "PATCH",
      body: {
        full_name: form.full_name, sat_date: form.sat_date || null, goal_text: form.goal_text || null, timezone: form.timezone,
        current_score: form.current_score === "" ? null : Number(form.current_score),
        target_score: form.target_score === "" ? null : Number(form.target_score),
      },
    }),
    onSuccess: (u) => { setUser(u); toast.success("Profile saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const change = useMutation({
    mutationFn: () => api("/auth/change-password", { method: "POST", body: pw }),
    onSuccess: () => { setPw({ current_password: "", new_password: "" }); toast.success("Password changed. Other devices were signed out."); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const field = (k: keyof typeof form) => ({ value: String(form[k]), onChange: (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value }) });

  return (
    <div className="max-w-3xl">
      <PageHeader eyebrow="Profile" title="Your goal and account" />
      <div className="space-y-6">
        <Card>
          <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <div className="sm:col-span-2"><Input label="Full name" required maxLength={100} {...field("full_name")} /></div>
            <Input label="SAT date" type="date" {...field("sat_date")} />
            <Select label="Time zone" hint="Used for your streak and the activity calendar" {...field("timezone")}>
              {zones.map((z) => <option key={z} value={z}>{z}</option>)}
            </Select>
            <Input label="Current score" type="number" min={400} max={1600} step={10} hint="400–1600, multiple of 10" {...field("current_score")} />
            <Input label="Target score" type="number" min={400} max={1600} step={10} {...field("target_score")} />
            <div className="sm:col-span-2"><Textarea label="Goal" maxLength={200} {...field("goal_text")} /></div>
            <div className="sm:col-span-2 flex items-center justify-between gap-3">
              <p className="text-sm text-muted">{user.email} · {user.xp.toLocaleString()} XP</p>
              <Button type="submit" loading={save.isPending}>Save</Button>
            </div>
          </form>
        </Card>
        <Card>
          <h3 className="mb-4 text-lg">Change password</h3>
          <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
            <Input label="Current password" type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
            <Input label="New password" type="password" autoComplete="new-password" required minLength={8} hint="8+ characters, letters and digits" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
            <div className="sm:col-span-2 flex justify-end"><Button type="submit" variant="secondary" loading={change.isPending}>Change password</Button></div>
          </form>
        </Card>
      </div>
    </div>
  );
}
