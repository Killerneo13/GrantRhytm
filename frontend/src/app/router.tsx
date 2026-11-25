import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { PublicLayout } from "@/components/layout/PublicLayout";
import { FullPageLoader, GuestOnly, RequireAdmin, RequireAuth } from "@/features/auth/guards";
import Landing from "@/pages/Landing";
import NotFound from "@/pages/NotFound";

const Login = lazy(() => import("@/pages/Login"));
const Register = lazy(() => import("@/pages/Register"));
const Dashboard = lazy(() => import("@/pages/Dashboard"));

const page = (node: ReactNode) => <Suspense fallback={<FullPageLoader />}>{node}</Suspense>;

export const router = createBrowserRouter([
  {
    element: <PublicLayout />,
    children: [
      { path: "/", element: <Landing /> },
      {
        element: <GuestOnly />,
        children: [
          { path: "/login", element: page(<Login />) },
          { path: "/register", element: page(<Register />) },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: "/dashboard", element: page(<Dashboard />) },
          { element: <RequireAdmin />, children: [] },
        ],
      },
    ],
  },
], {
  future: { v7_relativeSplatPath: true, v7_fetcherPersist: true, v7_normalizeFormMethod: true, v7_partialHydration: true, v7_skipActionErrorRevalidation: true },
});
