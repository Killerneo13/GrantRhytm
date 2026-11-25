import { NavLink } from "react-router-dom";
import { cn } from "@/lib/cn";

const TABS = [
  { to: "/admin", label: "Overview", end: true },
  { to: "/admin/questions", label: "Questions" },
  { to: "/admin/import", label: "Import CSV" },
  { to: "/admin/users", label: "Users" },
];

export function AdminTabs() {
  return (
    <nav aria-label="Admin" className="mb-8 inline-flex flex-wrap gap-1 rounded-pill bg-hero p-1">
      {TABS.map((t) => (
        <NavLink key={t.to} to={t.to} end={t.end}
          className={({ isActive }) => cn("rounded-pill px-4 py-1.5 text-sm font-semibold no-underline", isActive ? "bg-surface text-primary shadow-soft" : "text-text hover:text-ink")}>
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}
