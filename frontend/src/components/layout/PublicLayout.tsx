import { Link, NavLink, Outlet } from "react-router-dom";
import { BRAND } from "@/app/brand";
import { ButtonLink } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";
import { cn } from "@/lib/cn";
import { Logo } from "./Logo";

function NavPill({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn("rounded-pill px-3.5 py-1.5 text-sm font-semibold no-underline transition",
          isActive ? "bg-primary-soft text-primary" : "text-ink hover:bg-hero")}
    >
      {children}
    </NavLink>
  );
}

export function PublicHeader() {
  const status = useAuth((s) => s.status);
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-[rgba(247,249,254,0.92)] backdrop-blur">
      <div className="container-page flex h-16 items-center justify-between gap-4">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          <a href="/#topics" className="rounded-pill px-3.5 py-1.5 text-sm font-semibold text-ink no-underline hover:bg-hero">Topics</a>
          <a href="/#how" className="rounded-pill px-3.5 py-1.5 text-sm font-semibold text-ink no-underline hover:bg-hero">How it works</a>
          {status !== "authenticated" && <NavPill to="/login">Log in</NavPill>}
        </nav>
        {status === "authenticated" ? (
          <ButtonLink to="/dashboard" size="sm" arrow>Dashboard</ButtonLink>
        ) : (
          <div className="flex items-center gap-2">
            <Link to="/login" className="text-sm font-semibold text-ink no-underline md:hidden">Log in</Link>
            <ButtonLink to="/register" size="sm" arrow>Start free</ButtonLink>
          </div>
        )}
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="border-t border-line bg-surface">
      <div className="container-page grid gap-8 py-12 md:grid-cols-[2fr_1fr_1fr]">
        <div>
          <Logo />
          <p className="mt-3 max-w-sm text-sm text-muted">{BRAND.tagline} Free Digital SAT practice for students in Kazakhstan and beyond.</p>
        </div>
        <div>
          <p className="eyebrow mb-3">Practice</p>
          <ul className="space-y-2 text-sm">
            <li><Link to="/questions" className="text-ink no-underline hover:text-primary">Question Bank</Link></li>
            <li><Link to="/tests" className="text-ink no-underline hover:text-primary">Practice tests</Link></li>
            <li><Link to="/vocab" className="text-ink no-underline hover:text-primary">Vocabulary</Link></li>
          </ul>
        </div>
        <div>
          <p className="eyebrow mb-3">Account</p>
          <ul className="space-y-2 text-sm">
            <li><Link to="/register" className="text-ink no-underline hover:text-primary">Create account</Link></li>
            <li><Link to="/login" className="text-ink no-underline hover:text-primary">Log in</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-line">
        <p className="container-page py-5 text-xs text-muted">
          © {new Date().getFullYear()} {BRAND.name}. All practice questions are original. {BRAND.disclaimer}
        </p>
      </div>
    </footer>
  );
}

export function PublicLayout() {
  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}
