import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./authStore";

export function FullPageLoader() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center" aria-busy="true" aria-label="Loading">
      <span className="h-8 w-8 animate-spin rounded-full border-[3px] border-primary border-t-transparent" />
    </div>
  );
}

export function RequireAuth() {
  const status = useAuth((s) => s.status);
  const location = useLocation();
  if (status === "loading") return <FullPageLoader />;
  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <Outlet />;
}

export function RequireAdmin() {
  const user = useAuth((s) => s.user);
  if (user?.role !== "admin") return <Navigate to="/dashboard" replace />;
  return <Outlet />;
}

/**
 * Страницы входа/регистрации: вошедшего пользователя сразу отправляем в приложение —
 * туда, куда он шёл до входа (state.from), иначе админа в /admin, ученика на дашборд.
 */
export function GuestOnly() {
  const status = useAuth((s) => s.status);
  const role = useAuth((s) => s.user?.role);
  const location = useLocation();
  if (status === "loading") return <FullPageLoader />;
  if (status === "authenticated") {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from ?? (role === "admin" ? "/admin" : "/dashboard")} replace />;
  }
  return <Outlet />;
}
