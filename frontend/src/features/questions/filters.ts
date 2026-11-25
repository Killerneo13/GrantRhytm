import type { Query } from "@/api/client";

/** Фильтры банка вопросов живут в URL: ссылкой можно поделиться, «назад» в браузере работает. */
export interface BankFilters {
  section: string;
  domain: string;
  skills: string[];
  difficulty: string[];
  status: string;
  source: string;
  q: string;
}

export function readFilters(params: URLSearchParams): BankFilters {
  return {
    section: params.get("section") ?? "",
    domain: params.get("domain") ?? "",
    skills: params.getAll("skills"),
    difficulty: params.getAll("difficulty"),
    status: params.get("status") ?? "all",
    source: params.get("source") ?? "",
    q: params.get("q") ?? "",
  };
}

export function filtersToQuery(f: BankFilters): Query {
  return {
    section: f.section || undefined,
    domain: f.domain || undefined,
    skills: f.skills,
    difficulty: f.difficulty,
    status: f.status !== "all" ? f.status : undefined,
    source: f.source || undefined,
    q: f.q || undefined,
  };
}

/** Тело для POST /practice-sessions (те же фильтры, что в URL). */
export function filtersToBody(f: BankFilters) {
  return {
    section: f.section || null,
    domain: f.domain || null,
    skills: f.skills,
    difficulty: f.difficulty,
    status: f.status || "all",
    source: f.source || null,
    q: f.q || null,
  };
}

export function selectionParams(params: URLSearchParams): string {
  const keep = new URLSearchParams();
  for (const key of ["section", "domain", "skills", "difficulty", "status", "source", "q", "sort"]) {
    params.getAll(key).forEach((v) => keep.append(key, v));
  }
  const text = keep.toString();
  return text ? `?${text}` : "";
}
