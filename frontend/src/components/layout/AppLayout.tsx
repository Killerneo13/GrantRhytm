import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Drawer } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";
import { cn } from "@/lib/cn";
import { Logo } from "./Logo";

export const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", glyph: "◧" },
  { to: "/questions", label: "Question Bank", glyph: "▤" },
  { to: "/tests", label: "Practice Tests", glyph: "◷" },
  { to: "/vocab", label: "Vocabulary", glyph: "Aa" },
  { to: "/lessons", label: "Lessons", glyph: "✦" },
  { to: "/mistakes", label: "Mistakes", glyph: "✗" },
  { to: "/leaderboard", label: "Leaderboard", glyph: "★" },
  { to: "/tools", label: "Tools", glyph: "∑" },
] as const;

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  const isAdmin = useAuth((s) => s.user?.role === "admin");
  const items = isAdmin ? [...NAV_ITEMS, { to: "/admin", label: "Admin", glyph: "⚙" }] : NAV_ITEMS;
  return (
    <ul className="flex flex-col gap-1">
      {items.map((item) => (
        <li key={item.to}>
          <NavLink
            to={item.to}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-pill px-3.5 py-2 text-[15px] font-semibold no-underline transition",
                isActive ? "bg-primary-soft text-primary" : "text-ink hover:bg-hero",
              )
            }
          >
            <span aria-hidden className={cn("w-6 text-center", item.glyph === "Aa" && "font-serif")}>{item.glyph}</span>
            {item.label}
          </NavLink>
        </li>
      ))}
    </ul>
  );
}

function UserBox({ onNavigate }: { onNavigate?: () => void }) {
  const user = useAuth((s) => s.user);
  const logout = useAuth((s) => s.logout);
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <div className="rounded-card border border-line bg-surface p-3">
      <NavLink to="/profile" onClick={onNavigate} className="block no-underline">
        <p className="truncate text-sm font-semibold text-ink">{user.full_name}</p>
        <p className="truncate text-xs text-muted">{user.xp.toLocaleString()} XP · Profile</p>
      </NavLink>
      <button
        type="button"
        onClick={async () => {
          await logout();
          navigate("/");
        }}
        className="mt-2 text-xs font-semibold text-muted hover:text-red"
      >
        Log out
      </button>
    </div>
  );
}

export function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[256px_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col justify-between border-r border-line bg-bg p-5 lg:flex">
        <div>
          <div className="mb-8 px-2"><Logo to="/dashboard" /></div>
          <nav aria-label="App"><NavItems /></nav>
        </div>
        <UserBox />
      </aside>

      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-[rgba(247,249,254,0.95)] px-4 backdrop-blur lg:hidden">
        <Logo to="/dashboard" />
        <button
          type="button"
          onClick={() => setMenuOpen(true)}
          aria-label="Open menu"
          className="rounded-pill border-[1.5px] border-ink px-3 py-1 text-sm font-semibold text-ink"
        >
          Menu
        </button>
      </header>
      <Drawer open={menuOpen} onClose={() => setMenuOpen(false)} title="Menu">
        <nav aria-label="App mobile" className="mb-6"><NavItems onNavigate={() => setMenuOpen(false)} /></nav>
        <UserBox onNavigate={() => setMenuOpen(false)} />
      </Drawer>

      <main className="min-w-0 px-4 py-6 sm:px-6 lg:px-10 lg:py-10">
        <div className="mx-auto max-w-6xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export function PageHeader({ eyebrow, title, children, action }: {
  eyebrow?: string; title: React.ReactNode; children?: React.ReactNode; action?: React.ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-3xl">
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1 className="text-[clamp(2rem,4vw,3rem)]">{title}</h1>
        {children && <div className="mt-3 text-[17px] text-text">{children}</div>}
      </div>
      {action}
    </div>
  );
}
