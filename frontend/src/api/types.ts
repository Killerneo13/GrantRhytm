// Типы ответов API (повторяют Pydantic-схемы backend/app/schemas).
export type Difficulty = "easy" | "medium" | "hard";
export type QType = "mcq" | "spr";
export type Source = "collegeboard" | "original" | "admin";
export type SectionCode = "RW" | "MATH";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "student" | "admin";
  current_score: number | null;
  target_score: number | null;
  sat_date: string | null;
  goal_text: string | null;
  timezone: string;
  xp: number;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
}

export interface SkillRef {
  code: string;
  name: string;
  domain_code: string;
  domain_name: string;
  section_code: SectionCode;
}

export interface TaxonomySkill {
  id: number;
  code: string;
  name: string;
  description: string | null;
  question_count: number;
}
export interface TaxonomyDomain {
  id: number;
  code: string;
  name: string;
  exam_weight: number;
  question_count: number;
  skills: TaxonomySkill[];
}
export interface TaxonomySection {
  id: number;
  code: SectionCode;
  name: string;
  question_count: number;
  domains: TaxonomyDomain[];
}

export interface QuestionListItem {
  id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  source: Source;
  preview: string;
  status: "unattempted" | "correct" | "incorrect";
  bookmarked: boolean;
  attempts: number;
  accuracy_pct: number | null;
}

export interface Choice {
  label: string;
  content_html: string;
}

export interface QuestionDetail {
  id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  source: Source;
  stimulus_html: string | null;
  stem_html: string;
  choices: Choice[];
  bookmarked: boolean;
  note: string | null;
  last_attempt: { is_correct: boolean; selected_label: string | null; spr_response: string | null; attempted_at: string } | null;
}

export interface CheckResult {
  is_correct: boolean;
  correct_label: string | null;
  accepted_answers: string[] | null;
  explanation_html: string | null;
  choices: { label: string; is_correct: boolean }[];
  xp_awarded: number;
  xp_total: number;
  attempts: number;
  accuracy_pct: number | null;
}

export interface AccuracyRow {
  code: string;
  name: string;
  section_code: SectionCode;
  domain_code: string | null;
  domain_name: string | null;
  attempts: number;
  correct: number;
  accuracy_pct: number | null;
}

export interface ActivityDay {
  date: string;
  questions: number;
  correct: number;
  words: number;
  xp: number;
}

export interface WeakSkill {
  code: string;
  name: string;
  domain_name: string;
  section_code: SectionCode;
  attempts: number;
  accuracy_pct: number | null;
}

export interface Prediction {
  source: "test" | "accuracy" | "none";
  rw: number | null;
  math: number | null;
  total: number | null;
  low: number | null;
  high: number | null;
  test_attempt_id: number | null;
  note: string;
}

export interface RecentItem {
  kind: "practice" | "test";
  id: number;
  title: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  correct: number | null;
  total: number | null;
  score: number | null;
}

export interface Dashboard {
  full_name: string;
  sat_date: string | null;
  days_to_sat: number | null;
  target_score: number | null;
  prediction: Prediction;
  streak: number;
  daily_goal: { questions_goal: number; questions_done: number; words_goal: number; words_done: number };
  sections: AccuracyRow[];
  domains: AccuracyRow[];
  skills: AccuracyRow[];
  activity: ActivityDay[];
  weak_skills: WeakSkill[];
  untried_skills: WeakSkill[];
  recent: RecentItem[];
  words_due: number;
  leaderboard: { rank: number | null; weekly_xp: number; players: number };
  totals: {
    questions_answered: number;
    accuracy_pct: number | null;
    words_learning: number;
    words_mastered: number;
    tests_finished: number;
    xp: number;
  };
}

export interface TopicCard {
  slug: string;
  title: string;
  glyph: string;
  summary: string;
  section_code: SectionCode | null;
  skill_code: string | null;
  question_count: number;
  accuracy_pct: number | null;
  learners: number;
}

export interface PublicOverview {
  app_name: string;
  tagline: string;
  questions: number;
  words: number;
  students: number;
  answers: number;
  topics: TopicCard[];
}

export interface SatDates {
  dates: { date: string; label: string }[];
  note: string;
}
