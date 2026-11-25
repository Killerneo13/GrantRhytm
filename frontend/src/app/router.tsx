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
const QuestionBank = lazy(() => import("@/pages/QuestionBank"));
const QuestionPage = lazy(() => import("@/pages/QuestionPage"));
const PracticePlayer = lazy(() => import("@/pages/PracticePlayer"));
const PracticeResults = lazy(() => import("@/pages/PracticeResults"));
const Mistakes = lazy(() => import("@/pages/Mistakes"));
const Vocab = lazy(() => import("@/pages/Vocab"));
const VocabList = lazy(() => import("@/pages/VocabList"));
const VocabReview = lazy(() => import("@/pages/VocabReview"));
const Tests = lazy(() => import("@/pages/Tests"));
const TestPlayer = lazy(() => import("@/pages/TestPlayer"));
const TestReport = lazy(() => import("@/pages/TestReport"));
const Tools = lazy(() => import("@/pages/Tools"));
const ScoreCalculator = lazy(() => import("@/pages/ScoreCalculator"));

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
      // Плеер — во весь экран, без сайдбара (как на экзамене).
      { path: "/questions/:id", element: page(<QuestionPage />) },
      { path: "/practice/:id", element: page(<PracticePlayer />) },
      { path: "/tests/:attemptId", element: page(<TestPlayer />) },
      {
        element: <AppLayout />,
        children: [
          { path: "/dashboard", element: page(<Dashboard />) },
          { path: "/questions", element: page(<QuestionBank />) },
          { path: "/practice/:id/results", element: page(<PracticeResults />) },
          { path: "/mistakes", element: page(<Mistakes />) },
          { path: "/vocab", element: page(<Vocab />) },
          { path: "/vocab/review", element: page(<VocabReview />) },
          { path: "/vocab/:slug", element: page(<VocabList />) },
          { path: "/tests", element: page(<Tests />) },
          { path: "/tests/:attemptId/report", element: page(<TestReport />) },
          { path: "/tools", element: page(<Tools />) },
          { path: "/tools/score-calculator", element: page(<ScoreCalculator />) },
          { element: <RequireAdmin />, children: [] },
        ],
      },
    ],
  },
], {
  future: { v7_relativeSplatPath: true, v7_fetcherPersist: true, v7_normalizeFormMethod: true, v7_partialHydration: true, v7_skipActionErrorRevalidation: true },
});
