-- =====================================================================
-- 03_indexes.sql — индексы, которые не создаются автоматически.
-- PRIMARY KEY и UNIQUE уже создают свои индексы. Если FK-колонка стоит
-- первой в таком составном ключе, отдельный индекс для неё не нужен
-- (например, answer_choices.question_id покрыт uq_answer_choices_label).
-- Зачем каждый индекс — см. docs/05-database-advanced.md.
-- =====================================================================
SET search_path TO sat, public;

-- ---- Пользователи ----------------------------------------------------
-- Email уникален без учёта регистра: 'Ann@x.kz' и 'ann@x.kz' — один адрес.
CREATE UNIQUE INDEX ux_users_email_lower ON users (lower(email));
CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);

-- ---- Справочник (FK) ---------------------------------------------------
CREATE INDEX ix_domains_section ON domains (section_id);
CREATE INDEX ix_skills_domain   ON skills (domain_id);

-- ---- Вопросы -----------------------------------------------------------
CREATE INDEX ix_questions_skill ON questions (skill_id);
-- Частичный индекс: банк вопросов почти всегда фильтрует активные вопросы по навыку и сложности.
CREATE INDEX ix_questions_active_skill_difficulty ON questions (skill_id, difficulty) WHERE is_active;
-- GIN по tsvector: полнотекстовый поиск (@@) без полного перебора таблицы.
CREATE INDEX ix_questions_search_tsv ON questions USING gin (search_tsv);
-- «Ровно один правильный вариант на вопрос»: уникальность только среди строк с is_correct = true.
CREATE UNIQUE INDEX ux_answer_choices_one_correct ON answer_choices (question_id) WHERE is_correct;

-- ---- Практика ----------------------------------------------------------
CREATE INDEX ix_practice_sessions_user_started ON practice_sessions (user_id, started_at DESC);
CREATE INDEX ix_practice_session_items_question ON practice_session_items (question_id);

-- ---- Попытки -----------------------------------------------------------
-- Лента активности и дашборд: «последние попытки пользователя».
CREATE INDEX ix_question_attempts_user_created ON question_attempts (user_id, created_at DESC);
-- Статус вопроса для пользователя (последняя попытка) и проверка «первый правильный ответ» в XP-триггере.
CREATE INDEX ix_question_attempts_user_question ON question_attempts (user_id, question_id, created_at DESC);
-- FK + статистика по вопросу (v_question_stats).
CREATE INDEX ix_question_attempts_question ON question_attempts (question_id);
-- session_id и test_module_attempt_id покрыты уникальными ключами (они стоят в них первыми).

CREATE INDEX ix_bookmarks_question      ON bookmarks (question_id);
CREATE INDEX ix_question_notes_question ON question_notes (question_id);

-- ---- Пробные тесты -----------------------------------------------------
CREATE INDEX ix_mock_test_modules_section            ON mock_test_modules (section_id);
CREATE INDEX ix_mock_test_module_questions_question  ON mock_test_module_questions (question_id);
CREATE INDEX ix_test_attempts_user_started           ON test_attempts (user_id, started_at DESC);
CREATE INDEX ix_test_attempts_mock_test              ON test_attempts (mock_test_id);
CREATE INDEX ix_test_module_attempts_module          ON test_module_attempts (module_id);
-- Бизнес-правило через частичный уникальный индекс: в попытке теста открыт максимум один модуль.
CREATE UNIQUE INDEX ux_test_module_attempts_one_open ON test_module_attempts (test_attempt_id) WHERE submitted_at IS NULL;

-- ---- Словарь -----------------------------------------------------------
CREATE UNIQUE INDEX ux_vocab_words_word_lower ON vocab_words (lower(word));
-- Триграммный GIN-индекс: нечёткий поиск 'abundnt' → 'abundant' (операторы %, similarity()).
CREATE INDEX ix_vocab_words_word_trgm ON vocab_words USING gin (word gin_trgm_ops);
CREATE INDEX ix_vocab_list_words_word ON vocab_list_words (word_id);
-- «Какие слова пора повторить» = WHERE user_id = ? AND due_at <= now().
CREATE INDEX ix_user_word_progress_user_due ON user_word_progress (user_id, due_at);
CREATE INDEX ix_user_word_progress_word     ON user_word_progress (word_id);
CREATE INDEX ix_vocab_reviews_user_reviewed ON vocab_reviews (user_id, reviewed_at DESC);
CREATE INDEX ix_vocab_reviews_word          ON vocab_reviews (word_id);

-- ---- Уроки -------------------------------------------------------------
CREATE INDEX ix_lessons_skill            ON lessons (skill_id);
CREATE INDEX ix_lesson_questions_question ON lesson_questions (question_id);

-- ---- XP, импорт, аудит -------------------------------------------------
CREATE INDEX ix_xp_events_user_created ON xp_events (user_id, created_at DESC);
-- Недельный рейтинг берёт события за последние дни у всех пользователей.
CREATE INDEX ix_xp_events_created      ON xp_events (created_at);
CREATE INDEX ix_import_jobs_created_by ON import_jobs (created_by);
CREATE INDEX ix_import_jobs_started    ON import_jobs (started_at DESC);
CREATE INDEX ix_question_audit_question ON question_audit (question_id, changed_at DESC);
CREATE INDEX ix_question_audit_changed_by ON question_audit (changed_by);
