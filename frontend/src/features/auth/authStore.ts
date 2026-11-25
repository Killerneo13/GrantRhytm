import { create } from "zustand";
import { api, refreshAccessToken, setAccessToken, setOnAuthLost } from "@/api/client";
import type { TokenResponse, User } from "@/api/types";

type Status = "loading" | "authenticated" | "anonymous";

// Несекретный флаг «в этом браузере был вход». Сам refresh-токен лежит в httpOnly-cookie
// и из JavaScript не виден, поэтому без флага мы бы дёргали /auth/refresh у каждого гостя.
const SESSION_HINT = "qadam.session";
const hint = {
  get: () => { try { return localStorage.getItem(SESSION_HINT) === "1"; } catch { return false; } },
  set: () => { try { localStorage.setItem(SESSION_HINT, "1"); } catch { /* приватный режим */ } },
  clear: () => { try { localStorage.removeItem(SESSION_HINT); } catch { /* приватный режим */ } },
};

interface AuthState {
  user: User | null;
  status: Status;
  bootstrap: () => Promise<void>;
  setSession: (response: TokenResponse) => void;
  setUser: (user: User) => void;
  logout: () => Promise<void>;
  clear: () => void;
}

export const useAuth = create<AuthState>((set, get) => ({
  user: null,
  status: "loading",

  /** При загрузке страницы access-токена в памяти нет — пробуем получить его по refresh-cookie. */
  bootstrap: async () => {
    if (!hint.get()) {
      set({ user: null, status: "anonymous" });
      return;
    }
    const response = await refreshAccessToken();
    if (response?.user) set({ user: response.user, status: "authenticated" });
    else {
      hint.clear();
      set({ user: null, status: "anonymous" });
    }
  },

  setSession: (response) => {
    setAccessToken(response.access_token);
    hint.set();
    set({ user: response.user, status: "authenticated" });
  },

  setUser: (user) => set({ user }),

  logout: async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      get().clear();
    }
  },

  clear: () => {
    setAccessToken(null);
    hint.clear();
    set({ user: null, status: "anonymous" });
  },
}));

setOnAuthLost(() => useAuth.getState().clear());
