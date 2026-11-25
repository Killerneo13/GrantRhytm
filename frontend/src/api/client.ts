/**
 * Тонкая обёртка над fetch.
 *  - access-токен хранится ТОЛЬКО в памяти (переменная модуля), не в localStorage;
 *  - refresh-токен лежит в httpOnly-cookie, браузер отправляет её сам;
 *  - на 401 клиент один раз пробует POST /auth/refresh и повторяет запрос.
 */
import type { TokenResponse } from "@/api/types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: unknown = null,
  ) {
    super(message);
  }
}

type QueryValue = string | number | boolean | null | undefined | Array<string | number>;
export type Query = Record<string, QueryValue>;

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Query;
  auth?: boolean;
  form?: FormData;
}

const API_BASE = "/api/v1";
let accessToken: string | null = null;
let refreshInFlight: Promise<TokenResponse | null> | null = null;
let onAuthLost: () => void = () => {};

export function setAccessToken(token: string | null) {
  accessToken = token;
}
export function setOnAuthLost(handler: () => void) {
  onAuthLost = handler;
}

export function buildQuery(query?: Query): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)));
    else params.append(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json();
    const err = body?.error;
    if (err) return new ApiError(response.status, err.code, err.message, err.details);
  } catch {
    /* тело не JSON */
  }
  return new ApiError(response.status, "http_error", response.statusText || "Request failed");
}

/** POST /auth/refresh — один запрос на всех, даже если 401 пришло сразу нескольким запросам. */
export function refreshAccessToken(): Promise<TokenResponse | null> {
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${API_BASE}/auth/refresh`, { method: "POST", credentials: "include" })
      .then(async (response) => {
        if (!response.ok) return null;
        const body = (await response.json()) as TokenResponse;
        accessToken = body.access_token;
        return body;
      })
      .catch(() => null)
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

export async function api<T>(path: string, options: RequestOptions = {}, retried = false): Promise<T> {
  const { method = "GET", body, query, auth = true, form } = options;
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;

  const response = await fetch(`${API_BASE}${path}${buildQuery(query)}`, {
    method,
    headers,
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    credentials: "include",
  });

  if (response.status === 401 && auth && !retried && !path.startsWith("/auth/")) {
    const refreshed = await refreshAccessToken();
    if (refreshed) return api<T>(path, options, true);
    accessToken = null;
    onAuthLost();
  }
  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "validation_error" && Array.isArray(error.details)) {
      return (error.details as { field: string; message: string }[])
        .map((d) => (d.field ? `${d.field}: ${d.message}` : d.message))
        .join("; ");
    }
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong";
}
