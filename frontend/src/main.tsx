import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router-dom";
import { queryClient } from "@/app/queryClient";
import { router } from "@/app/router";
import { ToastContainer } from "@/components/ui";
import { useAuth } from "@/features/auth/authStore";
import "@/styles/index.css";

// Пробуем восстановить сеанс по refresh-cookie ещё до первого рендера страниц.
void useAuth.getState().bootstrap();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} future={{ v7_startTransition: true }} />
      <ToastContainer />
    </QueryClientProvider>
  </StrictMode>,
);
