import { MutationCache, QueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/api/client";
import type { User } from "@/api/types";
import { useAuth } from "@/features/auth/authStore";

/** После любого изменения (ответ, слово, тест) XP мог вырасти — обновляем профиль в сайдбаре. */
const mutationCache = new MutationCache({
  onSuccess: () => {
    if (useAuth.getState().status !== "authenticated") return;
    api<User>("/auth/me").then((user) => useAuth.getState().setUser(user)).catch(() => {});
  },
});

export const queryClient = new QueryClient({
  mutationCache,
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: (failureCount, error) =>
        !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failureCount < 2,
    },
  },
});
