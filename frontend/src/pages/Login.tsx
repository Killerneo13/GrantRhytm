import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, errorMessage } from "@/api/client";
import type { TokenResponse } from "@/api/types";
import { Button, Card, Input } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const setSession = useAuth((s) => s.setSession);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const login = useMutation({
    mutationFn: () => api<TokenResponse>("/auth/login", { method: "POST", body: { email, password }, auth: false }),
    onSuccess: (data) => {
      setSession(data);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from ?? (data.user.role === "admin" ? "/admin" : "/dashboard"), { replace: true });
    },
  });

  return (
    <div className="container-page flex justify-center py-16">
      <Card accent className="w-full max-w-md p-7">
        <p className="eyebrow mb-2">Welcome back</p>
        <h1 className="mb-6 text-4xl">Log in</h1>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            login.mutate();
          }}
        >
          <Input label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Input
            label="Password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {login.isError && (
            <p role="alert" className="rounded-input bg-red-soft px-3 py-2 text-sm text-red">{errorMessage(login.error)}</p>
          )}
          <Button type="submit" arrow className="w-full" loading={login.isPending}>Log in</Button>
        </form>
        <p className="mt-6 text-sm text-muted">
          New to Qadam? <Link to="/register">Create a free account</Link>
        </p>
        <div className="mt-6 rounded-input bg-hero px-4 py-3 text-xs text-text">
          <p className="mb-1 font-semibold text-ink">Demo accounts</p>
          <p>student@example.com / Student123!</p>
          <p>admin@example.com / Admin123!</p>
        </div>
      </Card>
    </div>
  );
}
