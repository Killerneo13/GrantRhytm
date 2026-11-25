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

export interface Reveal {
  correct_label: string | null;
  accepted_answers: string[] | null;
  explanation_html: string | null;
  choices: { label: string; is_correct: boolean }[];
}

export interface SessionItem {
  position: number;
  question: QuestionDetail;
  answer: { selected_label: string | null; spr_response: string | null; is_correct: boolean | null; time_spent_ms: number } | null;
  reveal: Reveal | null;
}

export interface PracticeSession {
  id: number;
  mode: "practice" | "timed" | "mistakes_review";
  status: "active" | "finished" | "abandoned";
  question_count: number;
  answered_count: number;
  correct_count: number | null;
  time_limit_sec: number | null;
  remaining_sec: number | null;
  started_at: string;
  finished_at: string | null;
  filters: Record<string, unknown>;
  items: SessionItem[];
}

export interface AnswerResult {
  saved: boolean;
  is_correct: boolean | null;
  reveal: Reveal | null;
  xp_awarded: number;
  answered_count: number;
  question_count: number;
}

export interface ResultItem {
  position: number;
  question_id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  source: Source;
  stimulus_html: string | null;
  stem_html: string;
  choices: Choice[];
  selected_label: string | null;
  spr_response: string | null;
  is_correct: boolean;
  answered: boolean;
  time_spent_ms: number;
  reveal: Reveal;
}

export interface SessionResults {
  id: number;
  mode: PracticeSession["mode"];
  status: string;
  started_at: string;
  finished_at: string | null;
  question_count: number;
  answered: number;
  correct: number;
  percent: number;
  total_time_ms: number;
  avg_time_ms: number;
  xp_earned: number;
  by_skill: { code: string; name: string; total: number; correct: number }[];
  items: ResultItem[];
}

export interface MistakeItem {
  question_id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  preview: string;
  wrong_attempts: number;
  last_attempt_at: string;
  selected_label: string | null;
  spr_response: string | null;
}

export type WordStatus = "new" | "learning" | "review" | "mastered";

export interface VocabList {
  id: number;
  slug: string;
  title: string;
  description: string | null;
  level: number;
  word_count: number;
  due: number;
  progress: Record<WordStatus, number>;
}

export interface Word {
  id: number;
  word: string;
  part_of_speech: string;
  definition_en: string;
  translation_ru: string | null;
  translation_kk: string | null;
  example_sentence: string | null;
  synonyms: string[];
  level: number;
  status: WordStatus;
  due_at: string | null;
  interval_days: number | null;
  is_due: boolean;
  list_slug?: string | null;
  similarity?: number | null;
}

export interface ReviewResult {
  word_id: number;
  status: WordStatus;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  due_at: string;
  xp_awarded: number;
}

export interface QuizData {
  list_slug: string;
  questions: { word_id: number; word: string; part_of_speech: string; example_sentence: string | null; options: { word_id: number; definition: string }[] }[];
}

export interface MockTest {
  id: number;
  title: string;
  slug: string;
  description: string | null;
  break_sec: number;
  sections: { code: SectionCode; name: string; questions: number; minutes: number }[];
  total_questions: number;
  total_minutes: number;
  active_attempt_id: number | null;
  last_total: number | null;
  attempts_finished: number;
}

export interface SavedAnswer {
  question_id: number;
  selected_label: string | null;
  spr_response: string | null;
  is_flagged: boolean;
}

export interface TestCurrent {
  attempt_id: number;
  mock_test_id: number;
  title: string;
  status: "in_progress" | "on_break" | "finished" | "abandoned";
  stage: "module" | "break" | "finished";
  module: {
    module_attempt_id: number;
    section_code: SectionCode;
    section_name: string;
    module_no: number;
    variant: string;
    index: number;
    total_modules: number;
    time_limit_sec: number;
    remaining_sec: number;
    started_at: string;
    questions: { position: number; question: QuestionDetail }[];
    answers: SavedAnswer[];
  } | null;
  break_info: { remaining_sec: number; total_sec: number; next_section: string } | null;
}

export interface SubmitModuleResult {
  next: "module" | "break" | "finished";
  module2_variant: string | null;
  current: TestCurrent;
}

export interface TestReport {
  attempt_id: number;
  title: string;
  started_at: string;
  finished_at: string;
  rw_scaled: number;
  math_scaled: number;
  total_scaled: number;
  note: string;
  sections: {
    code: SectionCode;
    name: string;
    scaled: number;
    correct: number;
    total: number;
    modules: { module_no: number; variant: string; correct: number; total: number; time_used_sec: number; time_limit_sec: number }[];
    domains: { code: string; name: string; correct: number; total: number }[];
  }[];
  questions: (Omit<ResultItem, "position"> & { section_code: SectionCode; module_no: number; variant: string; position: number; is_flagged: boolean })[];
}

export interface AttemptHistoryItem {
  id: number;
  mock_test_id: number;
  title: string;
  status: TestCurrent["status"];
  started_at: string;
  finished_at: string | null;
  rw_scaled: number | null;
  math_scaled: number | null;
  total_scaled: number | null;
}

export interface ScoreEstimate {
  rw: { section: string; module1_correct: number; module2_correct: number; module_size: number; variant: string; percent: number; scaled: number };
  math: ScoreEstimate["rw"];
  total: number;
  low: number;
  high: number;
  threshold: number;
  note: string;
}

export interface LessonCard {
  slug: string;
  title: string;
  glyph: string;
  summary: string;
  section_code: SectionCode | null;
  skill_code: string | null;
  skill_name: string | null;
  question_count: number;
  solved: number;
  skill_accuracy_pct: number | null;
}

export interface Lesson extends LessonCard {
  content_md: string;
  why_md: string | null;
  questions: QuestionDetail[];
  prev_slug: string | null;
  next_slug: string | null;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: number;
  full_name: string;
  weekly_xp: number;
  total_xp: number;
  is_me: boolean;
}

export interface Leaderboard {
  week_starts_at: string | null;
  refreshed_at: string | null;
  entries: LeaderboardEntry[];
  me: LeaderboardEntry | null;
}

export interface StudyPlan {
  sat_date: string | null;
  days_left: number | null;
  horizon_days: number;
  baseline_score: number;
  target_score: number;
  gap: number;
  daily_questions: number;
  daily_words: number;
  words_left: number;
  focus_skills: (WeakSkill & { exam_weight: number; priority: number })[];
  weeks: { week: number; starts_on: string; ends_on: string; focus: string[]; questions_goal: number; words_goal: number; mock_test: boolean; note: string }[];
  assumptions: string[];
}

export interface ImportReport {
  job_id: number | null;
  kind: "questions" | "vocab";
  filename: string;
  dry_run: boolean;
  status: string;
  rows_total: number;
  rows_valid: number;
  rows_failed: number;
  inserted: number;
  updated: number;
  columns_found: string[];
  columns_mapped: Record<string, string | null>;
  missing_required: string[];
  errors: { row: number; field: string | null; message: string }[];
  preview: Record<string, unknown>[];
}

export interface ImportJob {
  id: number;
  kind: string;
  filename: string;
  is_dry_run: boolean;
  status: string;
  rows_total: number;
  rows_inserted: number;
  rows_updated: number;
  rows_failed: number;
  errors: { row: number; field: string | null; message: string }[];
  created_by_name: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface AdminChoice { label: string; content_html: string; is_correct: boolean }

export interface AdminQuestion {
  id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  stimulus_html: string | null;
  stem_html: string;
  explanation_html: string | null;
  spr_answers: string[] | null;
  source: Source;
  is_active: boolean;
  choices: AdminChoice[];
  attempts: number;
  accuracy_pct: number | null;
  created_at: string;
  updated_at: string;
  audit: { id: number; action: string; changed_by_name: string | null; changed_at: string; changes: Record<string, { old: unknown; new: unknown }> }[];
}

export interface AdminQuestionRow {
  id: number;
  external_id: string | null;
  skill: SkillRef;
  difficulty: Difficulty;
  qtype: QType;
  source: Source;
  is_active: boolean;
  preview: string;
  attempts: number;
  updated_at: string;
}

export interface AdminUser {
  id: number;
  email: string;
  full_name: string;
  role: "student" | "admin";
  is_active: boolean;
  xp: number;
  target_score: number | null;
  sat_date: string | null;
  created_at: string;
  last_login_at: string | null;
  answers: number;
}

export interface AdminOverview {
  users: number;
  students: number;
  admins: number;
  active_users_7d: number;
  questions_active: number;
  questions_inactive: number;
  words: number;
  attempts_7d: number;
  sessions_7d: number;
  tests_finished_7d: number;
  by_day: { date: string; answers: number; active_users: number }[];
  hardest: { id: number; external_id: string | null; skill: string; attempts: number; accuracy_pct: number }[];
  recent_imports: ImportJob[];
  leaderboard_refreshed_at: string | null;
}
