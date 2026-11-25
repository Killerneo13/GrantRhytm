-- =====================================================================
-- _all_in_one.sql — СГЕНЕРИРОВАН скриптом backend/scripts/build_all_sql.py.
-- Не редактируйте вручную: правьте файлы 00…08 и пересоберите.
-- Запуск: pgAdmin → база qadam → Query Tool → открыть файл → F5.
-- =====================================================================


-- >>>>>>>>>>>>>>>>>>>> 00_reset.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 00_reset.sql — полностью пересоздаёт схему sat.
-- ВНИМАНИЕ: удаляет ВСЕ таблицы и данные проекта Qadam в этой базе.
-- Роли (sat_app, sat_readonly) и расширения в public НЕ удаляются:
-- роли принадлежат всему кластеру, расширения — схеме public.
-- =====================================================================
SET search_path TO sat, public;

DROP SCHEMA IF EXISTS sat CASCADE;
CREATE SCHEMA sat;
COMMENT ON SCHEMA sat IS 'Qadam — SAT preparation platform (all project objects live here)';


-- >>>>>>>>>>>>>>>>>>>> 01_extensions_types.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 01_extensions_types.sql — расширения и ENUM-типы.
-- ENUM фиксирует допустимые значения прямо в типе колонки:
-- опечатка вида 'medum' будет отклонена самой базой.
-- =====================================================================
SET search_path TO sat, public;

-- pg_trgm: триграммы для нечёткого поиска слов (similarity, %, gin_trgm_ops)
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
-- pgcrypto: crypt() + gen_salt('bf') для bcrypt-хешей демо-паролей в сидах
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;

CREATE TYPE user_role        AS ENUM ('student', 'admin');
CREATE TYPE difficulty_level AS ENUM ('easy', 'medium', 'hard');
CREATE TYPE question_type    AS ENUM ('mcq', 'spr');            -- spr = student-produced response
CREATE TYPE question_source  AS ENUM ('collegeboard', 'original', 'admin');
CREATE TYPE session_mode     AS ENUM ('practice', 'timed', 'mistakes_review');
CREATE TYPE session_status   AS ENUM ('active', 'finished', 'abandoned');
CREATE TYPE module_variant   AS ENUM ('standard', 'easier', 'harder');
CREATE TYPE test_status      AS ENUM ('in_progress', 'on_break', 'finished', 'abandoned');
CREATE TYPE word_status      AS ENUM ('new', 'learning', 'review', 'mastered');
CREATE TYPE xp_reason        AS ENUM ('correct_answer', 'session_completed', 'test_completed',
                                      'word_reviewed', 'admin_adjustment');
CREATE TYPE import_kind      AS ENUM ('questions', 'vocab');
CREATE TYPE import_status    AS ENUM ('running', 'completed', 'failed');

COMMENT ON TYPE difficulty_level IS 'Question difficulty as labelled in the SAT Question Bank';
COMMENT ON TYPE module_variant   IS 'Module 1 is always standard; module 2 is easier or harder (adaptive routing)';


-- >>>>>>>>>>>>>>>>>>>> 02_tables.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 02_tables.sql — все таблицы схемы sat.
-- Порядок создания важен: таблица со внешним ключом создаётся
-- после таблицы, на которую она ссылается.
-- Правило ON DELETE для каждого FK объяснено в docs/04-database-model.md.
-- =====================================================================
SET search_path TO sat, public;

-- ---------------------------------------------------------------------
-- 1. Справочник навыков: section → domain → skill
-- ---------------------------------------------------------------------
CREATE TABLE sections (
    id          smallint    GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        varchar(8)  NOT NULL UNIQUE CHECK (code ~ '^[A-Z]+$'),
    name        varchar(64) NOT NULL,
    sort_order  smallint    NOT NULL DEFAULT 0
);
COMMENT ON TABLE sections IS 'SAT sections: Reading and Writing, Math';

CREATE TABLE domains (
    id          smallint     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    section_id  smallint     NOT NULL REFERENCES sections (id) ON DELETE RESTRICT,
    code        varchar(8)   NOT NULL UNIQUE CHECK (code ~ '^[A-Z]+$'),
    name        varchar(80)  NOT NULL,
    exam_weight numeric(4,3) NOT NULL CHECK (exam_weight > 0 AND exam_weight <= 1),
    sort_order  smallint     NOT NULL DEFAULT 0,
    CONSTRAINT uq_domains_section_name UNIQUE (section_id, name)
);
COMMENT ON TABLE  domains IS 'Content domains of a section (4 in R&W, 4 in Math)';
COMMENT ON COLUMN domains.exam_weight IS 'Approximate share of the section''s questions on the real exam (0..1)';

CREATE TABLE skills (
    id          smallint     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    domain_id   smallint     NOT NULL REFERENCES domains (id) ON DELETE RESTRICT,
    code        varchar(12)  NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9]+$'),
    name        varchar(120) NOT NULL,
    description text,
    sort_order  smallint     NOT NULL DEFAULT 0,
    CONSTRAINT uq_skills_domain_name UNIQUE (domain_id, name)
);
COMMENT ON TABLE skills IS 'The 29 official Digital SAT skills';

-- ---------------------------------------------------------------------
-- 2. Пользователи и refresh-токены
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id             bigint       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email          varchar(254) NOT NULL CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    password_hash  text         NOT NULL,
    full_name      varchar(100) NOT NULL CHECK (length(btrim(full_name)) > 0),
    role           user_role    NOT NULL DEFAULT 'student',
    current_score  smallint     CHECK (current_score BETWEEN 400 AND 1600 AND current_score % 10 = 0),
    target_score   smallint     CHECK (target_score  BETWEEN 400 AND 1600 AND target_score  % 10 = 0),
    sat_date       date,
    goal_text      varchar(200),
    timezone       varchar(64)  NOT NULL DEFAULT 'Asia/Almaty',
    xp             integer      NOT NULL DEFAULT 0 CHECK (xp >= 0),
    is_active      boolean      NOT NULL DEFAULT true,
    created_at     timestamptz  NOT NULL DEFAULT now(),
    updated_at     timestamptz  NOT NULL DEFAULT now(),
    last_login_at  timestamptz
);
COMMENT ON TABLE  users    IS 'Students and admins. Email uniqueness is case-insensitive (see ux_users_email_lower)';
COMMENT ON COLUMN users.xp IS 'Denormalised total of xp_events.points, maintained by fn_award_xp()';

CREATE TABLE refresh_tokens (
    id          bigint       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint       NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_hash  char(64)     NOT NULL UNIQUE,
    expires_at  timestamptz  NOT NULL,
    revoked_at  timestamptz,
    user_agent  varchar(300),
    created_at  timestamptz  NOT NULL DEFAULT now(),
    CONSTRAINT ck_refresh_tokens_expiry CHECK (expires_at > created_at)
);
COMMENT ON COLUMN refresh_tokens.token_hash IS 'SHA-256 (hex) of the token; the raw token lives only in the httpOnly cookie';

-- ---------------------------------------------------------------------
-- 3. Банк вопросов
-- ---------------------------------------------------------------------
CREATE TABLE questions (
    id                bigint           GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_id       varchar(40)      UNIQUE,
    skill_id          smallint         NOT NULL REFERENCES skills (id) ON DELETE RESTRICT,
    difficulty        difficulty_level NOT NULL,
    qtype             question_type    NOT NULL DEFAULT 'mcq',
    stimulus_html     text,
    stem_html         text             NOT NULL CHECK (length(btrim(stem_html)) > 0),
    explanation_html  text,
    spr_answers       text[],
    source            question_source  NOT NULL DEFAULT 'original',
    is_active         boolean          NOT NULL DEFAULT true,
    created_at        timestamptz      NOT NULL DEFAULT now(),
    updated_at        timestamptz      NOT NULL DEFAULT now(),
    -- Поисковый вектор: HTML-теги вырезаются, вопрос (stem) весит больше пассажа.
    search_tsv tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english'::regconfig,
                  regexp_replace(stem_html, '<[^>]*>', ' ', 'g')), 'A')
        ||
        setweight(to_tsvector('english'::regconfig,
                  regexp_replace(coalesce(stimulus_html, ''), '<[^>]*>', ' ', 'g')), 'B')
    ) STORED,
    -- У SPR-вопроса должен быть список допустимых ответов, у MCQ — нет.
    CONSTRAINT ck_questions_spr_answers CHECK (
        (qtype = 'spr' AND spr_answers IS NOT NULL AND cardinality(spr_answers) > 0)
        OR (qtype = 'mcq' AND spr_answers IS NULL)
    )
);
COMMENT ON TABLE  questions             IS 'Question bank: MCQ and student-produced response (SPR) questions';
COMMENT ON COLUMN questions.external_id IS 'ID from an external question bank (upsert key for CSV import); NULL for questions created in the admin UI';
COMMENT ON COLUMN questions.search_tsv  IS 'Generated full-text vector: stem (weight A) + stimulus (weight B), HTML stripped';

CREATE TABLE answer_choices (
    id            bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id   bigint   NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    label         char(1)  NOT NULL CHECK (label IN ('A', 'B', 'C', 'D')),
    content_html  text     NOT NULL,
    is_correct    boolean  NOT NULL DEFAULT false,
    CONSTRAINT uq_answer_choices_label UNIQUE (question_id, label)
);
COMMENT ON TABLE answer_choices IS 'A–D options of MCQ questions; exactly one is correct (partial unique index)';

-- ---------------------------------------------------------------------
-- 4. Практика
-- ---------------------------------------------------------------------
CREATE TABLE practice_sessions (
    id              bigint         GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id         bigint         NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    mode            session_mode   NOT NULL DEFAULT 'practice',
    filters         jsonb          NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(filters) = 'object'),
    question_count  smallint       NOT NULL CHECK (question_count BETWEEN 1 AND 100),
    time_limit_sec  integer        CHECK (time_limit_sec IS NULL OR time_limit_sec > 0),
    status          session_status NOT NULL DEFAULT 'active',
    correct_count   smallint       NOT NULL DEFAULT 0 CHECK (correct_count >= 0),
    started_at      timestamptz    NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    CONSTRAINT ck_practice_sessions_correct CHECK (correct_count <= question_count),
    CONSTRAINT ck_practice_sessions_finished CHECK (
        (status = 'active' AND finished_at IS NULL)
        OR (status <> 'active' AND finished_at IS NOT NULL AND finished_at >= started_at)
    )
);
COMMENT ON COLUMN practice_sessions.filters IS 'Snapshot of the Question Bank filters used to build the session (jsonb, deliberately denormalised)';

CREATE TABLE practice_session_items (
    session_id   bigint   NOT NULL REFERENCES practice_sessions (id) ON DELETE CASCADE,
    position     smallint NOT NULL CHECK (position >= 1),
    question_id  bigint   NOT NULL REFERENCES questions (id) ON DELETE RESTRICT,
    PRIMARY KEY (session_id, position),
    CONSTRAINT uq_practice_session_items_question UNIQUE (session_id, question_id)
);

-- ---------------------------------------------------------------------
-- 5. Пробные тесты (адаптивные)
-- ---------------------------------------------------------------------
CREATE TABLE mock_tests (
    id            integer      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title         varchar(120) NOT NULL,
    slug          varchar(80)  NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    description   text,
    break_sec     integer      NOT NULL DEFAULT 600 CHECK (break_sec >= 0),
    is_published  boolean      NOT NULL DEFAULT false,
    created_at    timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE mock_test_modules (
    id              integer        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mock_test_id    integer        NOT NULL REFERENCES mock_tests (id) ON DELETE CASCADE,
    section_id      smallint       NOT NULL REFERENCES sections (id) ON DELETE RESTRICT,
    module_no       smallint       NOT NULL CHECK (module_no BETWEEN 1 AND 2),
    variant         module_variant NOT NULL,
    time_limit_sec  integer        NOT NULL CHECK (time_limit_sec > 0),
    -- Модуль 1 всегда standard, у модуля 2 — easier или harder.
    CONSTRAINT ck_mock_test_modules_variant CHECK (
        (module_no = 1 AND variant = 'standard')
        OR (module_no = 2 AND variant IN ('easier', 'harder'))
    ),
    CONSTRAINT uq_mock_test_modules UNIQUE (mock_test_id, section_id, module_no, variant)
);

CREATE TABLE mock_test_module_questions (
    module_id    integer  NOT NULL REFERENCES mock_test_modules (id) ON DELETE CASCADE,
    position     smallint NOT NULL CHECK (position >= 1),
    question_id  bigint   NOT NULL REFERENCES questions (id) ON DELETE RESTRICT,
    PRIMARY KEY (module_id, position),
    CONSTRAINT uq_mock_test_module_questions UNIQUE (module_id, question_id)
);

CREATE TABLE test_attempts (
    id                bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    mock_test_id      integer     NOT NULL REFERENCES mock_tests (id) ON DELETE RESTRICT,
    status            test_status NOT NULL DEFAULT 'in_progress',
    break_started_at  timestamptz,
    rw_scaled         smallint    CHECK (rw_scaled   BETWEEN 200 AND 800 AND rw_scaled   % 10 = 0),
    math_scaled       smallint    CHECK (math_scaled BETWEEN 200 AND 800 AND math_scaled % 10 = 0),
    total_scaled      smallint    GENERATED ALWAYS AS (rw_scaled + math_scaled) STORED,
    started_at        timestamptz NOT NULL DEFAULT now(),
    finished_at       timestamptz,
    CONSTRAINT ck_test_attempts_break CHECK (status <> 'on_break' OR break_started_at IS NOT NULL),
    CONSTRAINT ck_test_attempts_finished CHECK (
        status <> 'finished'
        OR (finished_at IS NOT NULL AND rw_scaled IS NOT NULL AND math_scaled IS NOT NULL)
    )
);
COMMENT ON COLUMN test_attempts.total_scaled IS 'Generated: rw_scaled + math_scaled (400..1600). Approximate, not an official College Board score';

CREATE TABLE test_module_attempts (
    id               bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    test_attempt_id  bigint      NOT NULL REFERENCES test_attempts (id) ON DELETE CASCADE,
    module_id        integer     NOT NULL REFERENCES mock_test_modules (id) ON DELETE RESTRICT,
    started_at       timestamptz NOT NULL DEFAULT now(),
    submitted_at     timestamptz,
    correct_count    smallint    CHECK (correct_count >= 0),
    CONSTRAINT uq_test_module_attempts UNIQUE (test_attempt_id, module_id),
    CONSTRAINT ck_test_module_attempts_time CHECK (submitted_at IS NULL OR submitted_at >= started_at)
);

CREATE TABLE score_conversion (
    section_id       smallint       NOT NULL REFERENCES sections (id) ON DELETE CASCADE,
    module2_variant  module_variant NOT NULL CHECK (module2_variant IN ('easier', 'harder')),
    percent_correct  smallint       NOT NULL CHECK (percent_correct BETWEEN 0 AND 100),
    scaled_score     smallint       NOT NULL CHECK (scaled_score BETWEEN 200 AND 800 AND scaled_score % 10 = 0),
    PRIMARY KEY (section_id, module2_variant, percent_correct)
);
COMMENT ON TABLE score_conversion IS 'Approximate percent → scaled score table. NOT the official College Board scale';

-- ---------------------------------------------------------------------
-- 6. Попытки ответа (практика, банк вопросов и тесты)
-- ---------------------------------------------------------------------
CREATE TABLE question_attempts (
    id                      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id                 bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    question_id             bigint      NOT NULL REFERENCES questions (id) ON DELETE RESTRICT,
    session_id              bigint      REFERENCES practice_sessions (id) ON DELETE SET NULL,
    test_module_attempt_id  bigint      REFERENCES test_module_attempts (id) ON DELETE CASCADE,
    selected_label          char(1)     CHECK (selected_label IN ('A', 'B', 'C', 'D')),
    spr_response            varchar(20),
    is_correct              boolean     NOT NULL DEFAULT false,
    is_flagged              boolean     NOT NULL DEFAULT false,
    time_spent_ms           integer     NOT NULL DEFAULT 0 CHECK (time_spent_ms >= 0),
    created_at              timestamptz NOT NULL DEFAULT now(),
    -- Попытка принадлежит максимум одному «родителю»: сессии практики ИЛИ модулю теста.
    CONSTRAINT ck_question_attempts_one_parent CHECK (num_nonnulls(session_id, test_module_attempt_id) <= 1),
    -- Ответ — либо буква (MCQ), либо текст (SPR), но не оба сразу.
    CONSTRAINT ck_question_attempts_one_answer CHECK (num_nonnulls(selected_label, spr_response) <= 1),
    -- В тесте один ответ на вопрос в модуле: автосохранение = upsert.
    CONSTRAINT uq_question_attempts_test UNIQUE (test_module_attempt_id, question_id),
    -- В сессии практики на вопрос отвечают один раз.
    CONSTRAINT uq_question_attempts_session UNIQUE (session_id, question_id)
);
COMMENT ON TABLE question_attempts IS 'Every answer a user gives. session_id/test_module_attempt_id are both NULL for single questions answered in the Question Bank';

CREATE TABLE bookmarks (
    user_id      bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    question_id  bigint      NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, question_id)
);

CREATE TABLE question_notes (
    user_id      bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    question_id  bigint      NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    body         text        NOT NULL CHECK (length(body) <= 5000),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, question_id)
);

-- ---------------------------------------------------------------------
-- 7. Словарь и интервальное повторение (SM-2)
-- ---------------------------------------------------------------------
CREATE TABLE vocab_words (
    id                integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    word              varchar(60) NOT NULL CHECK (length(word) > 0 AND word = btrim(word)),
    part_of_speech    varchar(20) NOT NULL
                      CHECK (part_of_speech IN ('noun', 'verb', 'adjective', 'adverb', 'phrase', 'conjunction', 'preposition')),
    definition_en     text        NOT NULL,
    translation_ru    text,
    translation_kk    text,
    example_sentence  text,
    synonyms          text[]      NOT NULL DEFAULT '{}',
    level             smallint    NOT NULL DEFAULT 3 CHECK (level BETWEEN 1 AND 5),
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);
COMMENT ON COLUMN vocab_words.translation_kk IS 'Kazakh translation — drafted, needs review by a native speaker';

CREATE TABLE vocab_lists (
    id           integer      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title        varchar(100) NOT NULL,
    slug         varchar(80)  NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    description  text,
    level        smallint     NOT NULL DEFAULT 3 CHECK (level BETWEEN 1 AND 5),
    sort_order   smallint     NOT NULL DEFAULT 0,
    created_at   timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE vocab_list_words (
    list_id   integer  NOT NULL REFERENCES vocab_lists (id) ON DELETE CASCADE,
    word_id   integer  NOT NULL REFERENCES vocab_words (id) ON DELETE CASCADE,
    position  smallint NOT NULL CHECK (position >= 1),
    PRIMARY KEY (list_id, word_id),
    CONSTRAINT uq_vocab_list_words_position UNIQUE (list_id, position)
);

CREATE TABLE user_word_progress (
    user_id           bigint       NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    word_id           integer      NOT NULL REFERENCES vocab_words (id) ON DELETE CASCADE,
    status            word_status  NOT NULL DEFAULT 'new',
    ease_factor       numeric(4,2) NOT NULL DEFAULT 2.50 CHECK (ease_factor >= 1.30),
    interval_days     integer      NOT NULL DEFAULT 0 CHECK (interval_days >= 0),
    repetitions       integer      NOT NULL DEFAULT 0 CHECK (repetitions >= 0),
    due_at            timestamptz  NOT NULL DEFAULT now(),
    last_grade        smallint     CHECK (last_grade BETWEEN 0 AND 5),
    last_reviewed_at  timestamptz,
    review_count      integer      NOT NULL DEFAULT 0 CHECK (review_count >= 0),
    PRIMARY KEY (user_id, word_id)
);
COMMENT ON TABLE user_word_progress IS 'Current SM-2 state of a word for a user (one row per user+word)';

CREATE TABLE vocab_reviews (
    id           bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    word_id      integer     NOT NULL REFERENCES vocab_words (id) ON DELETE CASCADE,
    grade        smallint    NOT NULL CHECK (grade BETWEEN 0 AND 5),
    reviewed_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE vocab_reviews IS 'Append-only log of every flashcard/quiz review (history for activity calendar and streak)';

-- ---------------------------------------------------------------------
-- 8. Уроки
-- ---------------------------------------------------------------------
CREATE TABLE lessons (
    id            integer      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    skill_id      smallint     REFERENCES skills (id) ON DELETE RESTRICT,
    slug          varchar(80)  NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title         varchar(120) NOT NULL,
    glyph         varchar(8)   NOT NULL,
    summary       varchar(300) NOT NULL,
    content_md    text         NOT NULL,
    why_md        text,
    sort_order    smallint     NOT NULL DEFAULT 0,
    is_published  boolean      NOT NULL DEFAULT true,
    created_at    timestamptz  NOT NULL DEFAULT now(),
    updated_at    timestamptz  NOT NULL DEFAULT now()
);
COMMENT ON COLUMN lessons.skill_id IS 'NULL for cross-skill lessons (e.g. Desmos practice)';
COMMENT ON COLUMN lessons.why_md   IS 'Step 03 "Understand why": common traps and the reasoning behind the rule';

CREATE TABLE lesson_questions (
    lesson_id    integer  NOT NULL REFERENCES lessons (id) ON DELETE CASCADE,
    question_id  bigint   NOT NULL REFERENCES questions (id) ON DELETE CASCADE,
    position     smallint NOT NULL CHECK (position >= 1),
    PRIMARY KEY (lesson_id, question_id),
    CONSTRAINT uq_lesson_questions_position UNIQUE (lesson_id, position)
);

-- ---------------------------------------------------------------------
-- 9. Геймификация, импорт, аудит
-- ---------------------------------------------------------------------
CREATE TABLE xp_events (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    reason      xp_reason   NOT NULL,
    points      integer     NOT NULL CHECK (points <> 0),
    created_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE xp_events IS 'Every XP award (source of truth for the weekly leaderboard)';

CREATE TABLE import_jobs (
    id             bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind           import_kind   NOT NULL,
    filename       varchar(255)  NOT NULL,
    is_dry_run     boolean       NOT NULL DEFAULT false,
    status         import_status NOT NULL DEFAULT 'running',
    rows_total     integer       NOT NULL DEFAULT 0 CHECK (rows_total    >= 0),
    rows_inserted  integer       NOT NULL DEFAULT 0 CHECK (rows_inserted >= 0),
    rows_updated   integer       NOT NULL DEFAULT 0 CHECK (rows_updated  >= 0),
    rows_failed    integer       NOT NULL DEFAULT 0 CHECK (rows_failed   >= 0),
    errors         jsonb         NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(errors) = 'array'),
    created_by     bigint        REFERENCES users (id) ON DELETE SET NULL,
    started_at     timestamptz   NOT NULL DEFAULT now(),
    finished_at    timestamptz
);

CREATE TABLE question_audit (
    id           bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id  bigint      NOT NULL,   -- без FK намеренно: журнал переживает удаление вопроса
    action       char(1)     NOT NULL CHECK (action IN ('I', 'U', 'D')),
    changed_by   bigint      REFERENCES users (id) ON DELETE SET NULL,
    old_data     jsonb,
    new_data     jsonb,
    changed_at   timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE question_audit IS 'Written only by trigger trg_questions_audit; sat_app may INSERT/SELECT but not UPDATE/DELETE';


-- >>>>>>>>>>>>>>>>>>>> 03_indexes.sql >>>>>>>>>>>>>>>>>>>>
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


-- >>>>>>>>>>>>>>>>>>>> 04_functions_triggers.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 04_functions_triggers.sql — функции, процедура и триггеры.
-- Построчный разбор каждого объекта: docs/05-database-advanced.md.
-- У каждой функции, которая обращается к таблицам, задан
-- SET search_path = sat, public: функция находит свои таблицы
-- независимо от search_path того, кто её вызвал (например, sat_app).
-- =====================================================================
SET search_path TO sat, public;

-- ---------------------------------------------------------------------
-- fn_set_updated_at: BEFORE UPDATE-триггер ставит updated_at = now().
-- Одна функция обслуживает все таблицы с колонкой updated_at.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_set_updated_at()
RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_users_updated_at          BEFORE UPDATE ON users          FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
CREATE TRIGGER trg_questions_updated_at      BEFORE UPDATE ON questions      FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
CREATE TRIGGER trg_vocab_words_updated_at    BEFORE UPDATE ON vocab_words    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
CREATE TRIGGER trg_lessons_updated_at        BEFORE UPDATE ON lessons        FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
CREATE TRIGGER trg_question_notes_updated_at BEFORE UPDATE ON question_notes FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

-- ---------------------------------------------------------------------
-- fn_award_xp: единственное место, где начисляется XP.
-- Пишет событие в xp_events и обновляет денормализованный users.xp.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_award_xp(
    p_user_id bigint,
    p_reason  xp_reason,
    p_points  integer,
    p_at      timestamptz DEFAULT now()
)
RETURNS integer
LANGUAGE plpgsql
SET search_path = sat, public
AS $$
BEGIN
    IF p_points IS NULL OR p_points = 0 THEN
        RETURN 0;
    END IF;
    INSERT INTO xp_events (user_id, reason, points, created_at)
    VALUES (p_user_id, p_reason, p_points, p_at);
    UPDATE users SET xp = greatest(0, xp + p_points) WHERE id = p_user_id;
    RETURN p_points;
END;
$$;

-- ---------------------------------------------------------------------
-- Триггер XP: после INSERT правильной попытки в практике/банке вопросов
-- начисляет easy 10 / medium 15 / hard 20. Попытки в тестах XP не дают
-- (за тест целиком +100 даёт процедура finish_test_attempt).
-- XP даётся только за ПЕРВЫЙ правильный ответ на вопрос — иначе
-- можно было бы бесконечно «фармить» один и тот же вопрос.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_award_xp_for_attempt()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = sat, public
AS $$
DECLARE
    v_points integer;
BEGIN
    IF EXISTS (
        SELECT 1
        FROM question_attempts a
        WHERE a.user_id = NEW.user_id
          AND a.question_id = NEW.question_id
          AND a.is_correct
          AND a.test_module_attempt_id IS NULL
          AND a.id < NEW.id
    ) THEN
        RETURN NULL;
    END IF;

    SELECT CASE q.difficulty
               WHEN 'easy'   THEN 10
               WHEN 'medium' THEN 15
               WHEN 'hard'   THEN 20
           END
      INTO v_points
      FROM questions q
     WHERE q.id = NEW.question_id;

    PERFORM fn_award_xp(NEW.user_id, 'correct_answer', v_points, NEW.created_at);
    RETURN NULL;  -- у AFTER-триггера результат игнорируется
END;
$$;

CREATE TRIGGER trg_question_attempts_xp
AFTER INSERT ON question_attempts
FOR EACH ROW
WHEN (NEW.is_correct AND NEW.test_module_attempt_id IS NULL)
EXECUTE FUNCTION fn_award_xp_for_attempt();

-- ---------------------------------------------------------------------
-- Аудит вопросов: каждая вставка/изменение/удаление строки questions
-- попадает в question_audit. Автора изменения бэкенд передаёт через
-- SET LOCAL app.user_id = '<id>' (действует до конца транзакции).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_question_audit()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = sat, public
AS $$
DECLARE
    -- второй аргумент true: если параметр не задан, вернуть NULL, а не ошибку
    v_user_id bigint := nullif(current_setting('app.user_id', true), '')::bigint;
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO question_audit (question_id, action, changed_by, new_data)
        VALUES (NEW.id, 'I', v_user_id, to_jsonb(NEW) - 'search_tsv');
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO question_audit (question_id, action, changed_by, old_data, new_data)
        VALUES (NEW.id, 'U', v_user_id, to_jsonb(OLD) - 'search_tsv', to_jsonb(NEW) - 'search_tsv');
        RETURN NEW;
    ELSE  -- DELETE
        INSERT INTO question_audit (question_id, action, changed_by, old_data)
        VALUES (OLD.id, 'D', v_user_id, to_jsonb(OLD) - 'search_tsv');
        RETURN OLD;
    END IF;
END;
$$;

CREATE TRIGGER trg_questions_audit
AFTER INSERT OR UPDATE OR DELETE ON questions
FOR EACH ROW
EXECUTE FUNCTION fn_question_audit();

-- ---------------------------------------------------------------------
-- fn_scaled_score: доля правильных (0..100) → балл раздела (200..800)
-- по таблице score_conversion. Шкала приблизительная, НЕ официальная.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_scaled_score(
    p_section_id integer,
    p_variant    module_variant,
    p_percent    numeric
)
RETURNS smallint
LANGUAGE plpgsql STABLE
SET search_path = sat, public
AS $$
DECLARE
    v_percent smallint := greatest(0, least(100, round(coalesce(p_percent, 0))))::smallint;
    v_score   smallint;
BEGIN
    IF p_variant NOT IN ('easier', 'harder') THEN
        RAISE EXCEPTION 'fn_scaled_score: module 2 variant must be easier or harder, got %', p_variant
            USING ERRCODE = 'invalid_parameter_value';
    END IF;

    SELECT sc.scaled_score
      INTO v_score
      FROM score_conversion sc
     WHERE sc.section_id = p_section_id
       AND sc.module2_variant = p_variant
       AND sc.percent_correct = v_percent;

    IF v_score IS NULL THEN
        RAISE EXCEPTION 'fn_scaled_score: no score_conversion row for section %, variant %', p_section_id, p_variant
            USING ERRCODE = 'no_data_found';
    END IF;
    RETURN v_score;
END;
$$;

-- ---------------------------------------------------------------------
-- fn_user_streak: сколько дней подряд пользователь занимается.
-- Метод «gaps and islands»: у дней, идущих подряд, разность
-- (день − номер_строки) одинакова → это один «остров».
-- Серия жива, если последний активный день — сегодня или вчера
-- (по часовому поясу пользователя).
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_user_streak(p_user_id bigint)
RETURNS integer
LANGUAGE sql STABLE
SET search_path = sat, public
AS $$
    WITH user_tz AS (
        SELECT u.timezone FROM users u WHERE u.id = p_user_id
    ),
    active_days AS (
        SELECT (a.created_at AT TIME ZONE t.timezone)::date AS day
          FROM question_attempts a CROSS JOIN user_tz t
         WHERE a.user_id = p_user_id
           AND num_nonnulls(a.selected_label, a.spr_response) = 1
        UNION                                   -- UNION убирает дубликаты дней
        SELECT (r.reviewed_at AT TIME ZONE t.timezone)::date
          FROM vocab_reviews r CROSS JOIN user_tz t
         WHERE r.user_id = p_user_id
    ),
    islands AS (
        SELECT day,
               day - (row_number() OVER (ORDER BY day))::integer AS island
          FROM active_days
    ),
    streaks AS (
        SELECT max(day) AS last_day, count(*)::integer AS length
          FROM islands
         GROUP BY island
    )
    SELECT coalesce((
        SELECT s.length
          FROM streaks s CROSS JOIN user_tz t
         WHERE s.last_day >= (now() AT TIME ZONE t.timezone)::date - 1
         ORDER BY s.last_day DESC
         LIMIT 1
    ), 0);
$$;

-- ---------------------------------------------------------------------
-- finish_test_attempt: завершает пробный тест.
-- Всё внутри одной транзакции вызывающего CALL: если любой шаг упадёт,
-- откатятся и баллы, и статус, и XP.
--   1) блокирует строку попытки (FOR UPDATE);
--   2) закрывает модули и пересчитывает correct_count;
--   3) по каждому разделу: % правильных → fn_scaled_score;
--   4) ставит status = finished и баллы; total_scaled посчитает generated column;
--   5) начисляет +100 XP.
-- p_finished_at нужен сидам, чтобы «завершить» тест задним числом.
-- ---------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE finish_test_attempt(
    p_attempt_id  bigint,
    p_finished_at timestamptz DEFAULT now()
)
LANGUAGE plpgsql
SET search_path = sat, public
AS $$
DECLARE
    v_attempt test_attempts%ROWTYPE;
    v_section record;
    v_variant module_variant;
    v_total   integer;
    v_correct integer;
    v_scaled  smallint;
    v_rw      smallint := 200;
    v_math    smallint := 200;
BEGIN
    SELECT * INTO v_attempt FROM test_attempts WHERE id = p_attempt_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'test attempt % not found', p_attempt_id USING ERRCODE = 'no_data_found';
    END IF;
    IF v_attempt.status = 'finished' THEN
        RAISE EXCEPTION 'test attempt % is already finished', p_attempt_id;
    END IF;

    UPDATE test_module_attempts tma
       SET submitted_at  = coalesce(tma.submitted_at, greatest(p_finished_at, tma.started_at)),
           correct_count = (SELECT count(*)
                              FROM question_attempts qa
                             WHERE qa.test_module_attempt_id = tma.id
                               AND qa.is_correct)
     WHERE tma.test_attempt_id = p_attempt_id;

    FOR v_section IN
        SELECT DISTINCT m.section_id, s.code
          FROM mock_test_modules m
          JOIN sections s ON s.id = m.section_id
         WHERE m.mock_test_id = v_attempt.mock_test_id
    LOOP
        v_variant := NULL;
        SELECT m.variant
          INTO v_variant
          FROM test_module_attempts tma
          JOIN mock_test_modules m ON m.id = tma.module_id
         WHERE tma.test_attempt_id = p_attempt_id
           AND m.section_id = v_section.section_id
           AND m.module_no = 2;
        -- Ученик не дошёл до модуля 2 → считаем по нижней ветке.
        v_variant := coalesce(v_variant, 'easier');

        SELECT count(*)
          INTO v_total
          FROM mock_test_module_questions mq
          JOIN mock_test_modules m ON m.id = mq.module_id
         WHERE m.mock_test_id = v_attempt.mock_test_id
           AND m.section_id = v_section.section_id
           AND (m.module_no = 1 OR m.variant = v_variant);

        SELECT coalesce(sum(tma.correct_count), 0)
          INTO v_correct
          FROM test_module_attempts tma
          JOIN mock_test_modules m ON m.id = tma.module_id
         WHERE tma.test_attempt_id = p_attempt_id
           AND m.section_id = v_section.section_id;

        v_scaled := fn_scaled_score(
            v_section.section_id,
            v_variant,
            CASE WHEN v_total > 0 THEN 100.0 * v_correct / v_total ELSE 0 END
        );

        IF v_section.code = 'RW' THEN
            v_rw := v_scaled;
        ELSIF v_section.code = 'MATH' THEN
            v_math := v_scaled;
        END IF;
    END LOOP;

    UPDATE test_attempts
       SET status      = 'finished',
           finished_at = greatest(p_finished_at, started_at),
           rw_scaled   = v_rw,
           math_scaled = v_math
     WHERE id = p_attempt_id;

    PERFORM fn_award_xp(v_attempt.user_id, 'test_completed', 100, p_finished_at);
END;
$$;


-- >>>>>>>>>>>>>>>>>>>> 05_views.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 05_views.sql — представления (VIEW) и материализованное представление.
-- VIEW — это сохранённый SELECT: данных не хранит, считается при каждом
-- обращении. MATERIALIZED VIEW хранит результат и обновляется по команде.
-- «Отвеченная» попытка = выбрана буква ИЛИ введён SPR-ответ
-- (в тесте можно поставить флажок, не ответив).
-- =====================================================================
SET search_path TO sat, public;

-- ---------------------------------------------------------------------
-- v_question_stats: попытки, доля правильных, среднее время по вопросу.
-- ---------------------------------------------------------------------
CREATE VIEW v_question_stats AS
SELECT q.id                                                        AS question_id,
       count(a.id)::integer                                        AS attempts,
       (count(a.id) FILTER (WHERE a.is_correct))::integer          AS correct,
       round(100.0 * count(a.id) FILTER (WHERE a.is_correct)
                   / nullif(count(a.id), 0), 1)                    AS accuracy_pct,
       round(avg(a.time_spent_ms) / 1000.0, 1)                     AS avg_time_sec
  FROM questions q
  LEFT JOIN question_attempts a
         ON a.question_id = q.id
        AND num_nonnulls(a.selected_label, a.spr_response) = 1
 GROUP BY q.id;

COMMENT ON VIEW v_question_stats IS 'Per-question attempts, accuracy and average time (all users)';

-- ---------------------------------------------------------------------
-- v_user_skill_accuracy: точность пользователя сразу на трёх уровнях.
-- GROUPING SETS = три GROUP BY в одном запросе: по разделу, по домену,
-- по навыку. Колонка level говорит, к какому уровню относится строка.
-- weighted_accuracy_pct: веса сложности easy 1 / medium 1.5 / hard 2
-- (нужна для прогноза балла).
-- ---------------------------------------------------------------------
CREATE VIEW v_user_skill_accuracy AS
SELECT a.user_id,
       CASE
           WHEN GROUPING(sk.id) = 0 THEN 'skill'
           WHEN GROUPING(d.id)  = 0 THEN 'domain'
           ELSE 'section'
       END                                                         AS level,
       sec.id   AS section_id,
       sec.code AS section_code,
       d.id     AS domain_id,
       d.code   AS domain_code,
       d.name   AS domain_name,
       sk.id    AS skill_id,
       sk.code  AS skill_code,
       sk.name  AS skill_name,
       count(*)::integer                                           AS attempts,
       (count(*) FILTER (WHERE a.is_correct))::integer             AS correct,
       round(100.0 * count(*) FILTER (WHERE a.is_correct) / count(*), 1) AS accuracy_pct,
       round(100.0 * coalesce(sum(w.weight) FILTER (WHERE a.is_correct), 0)
                   / sum(w.weight), 1)                             AS weighted_accuracy_pct,
       max(a.created_at)                                           AS last_attempt_at
  FROM question_attempts a
  JOIN questions q  ON q.id  = a.question_id
  JOIN skills sk    ON sk.id = q.skill_id
  JOIN domains d    ON d.id  = sk.domain_id
  JOIN sections sec ON sec.id = d.section_id
 CROSS JOIN LATERAL (
       SELECT CASE q.difficulty WHEN 'easy' THEN 1.0 WHEN 'medium' THEN 1.5 ELSE 2.0 END AS weight
 ) w
 WHERE num_nonnulls(a.selected_label, a.spr_response) = 1
 GROUP BY GROUPING SETS (
       (a.user_id, sec.id, sec.code),
       (a.user_id, sec.id, sec.code, d.id, d.code, d.name),
       (a.user_id, sec.id, sec.code, d.id, d.code, d.name, sk.id, sk.code, sk.name)
 );

COMMENT ON VIEW v_user_skill_accuracy IS 'User accuracy per section / domain / skill (column level), incl. difficulty-weighted accuracy';

-- ---------------------------------------------------------------------
-- v_user_daily_activity: что пользователь делал в каждый день
-- его локального календаря (AT TIME ZONE users.timezone).
-- ---------------------------------------------------------------------
CREATE VIEW v_user_daily_activity AS
WITH events AS (
    SELECT a.user_id, a.created_at AS happened_at,
           1 AS questions, a.is_correct::integer AS correct, 0 AS words, 0 AS xp, a.time_spent_ms
      FROM question_attempts a
     WHERE num_nonnulls(a.selected_label, a.spr_response) = 1
    UNION ALL
    SELECT r.user_id, r.reviewed_at, 0, 0, 1, 0, 0
      FROM vocab_reviews r
    UNION ALL
    SELECT e.user_id, e.created_at, 0, 0, 0, e.points, 0
      FROM xp_events e
)
SELECT ev.user_id,
       (ev.happened_at AT TIME ZONE u.timezone)::date  AS activity_date,
       sum(ev.questions)::integer                       AS questions_answered,
       sum(ev.correct)::integer                         AS questions_correct,
       sum(ev.words)::integer                           AS words_reviewed,
       sum(ev.xp)::integer                              AS xp_earned,
       round(sum(ev.time_spent_ms) / 60000.0, 1)        AS minutes_on_questions
  FROM events ev
  JOIN users u ON u.id = ev.user_id
 GROUP BY ev.user_id, (ev.happened_at AT TIME ZONE u.timezone)::date;

COMMENT ON VIEW v_user_daily_activity IS 'Questions, words and XP per user per local day (user timezone)';

-- ---------------------------------------------------------------------
-- v_user_question_last_attempt: последняя отвеченная попытка
-- пользователя по каждому вопросу. DISTINCT ON оставляет первую строку
-- каждой группы (user_id, question_id) в порядке ORDER BY → самую свежую.
-- ---------------------------------------------------------------------
CREATE VIEW v_user_question_last_attempt AS
SELECT DISTINCT ON (a.user_id, a.question_id)
       a.user_id,
       a.question_id,
       a.id            AS attempt_id,
       a.is_correct,
       a.selected_label,
       a.spr_response,
       a.created_at    AS attempted_at
  FROM question_attempts a
 WHERE num_nonnulls(a.selected_label, a.spr_response) = 1
 ORDER BY a.user_id, a.question_id, a.created_at DESC, a.id DESC;

-- ---------------------------------------------------------------------
-- v_user_mistakes: журнал ошибок — вопросы, где ПОСЛЕДНЯЯ попытка неверна.
-- Если ученик потом ответил правильно, вопрос из журнала уходит сам.
-- ---------------------------------------------------------------------
CREATE VIEW v_user_mistakes AS
SELECT la.user_id,
       la.question_id,
       la.attempt_id,
       la.selected_label,
       la.spr_response,
       la.attempted_at AS last_attempt_at,
       q.difficulty,
       q.qtype,
       sk.id   AS skill_id,
       sk.code AS skill_code,
       sk.name AS skill_name,
       d.section_id,
       (SELECT count(*)
          FROM question_attempts x
         WHERE x.user_id = la.user_id
           AND x.question_id = la.question_id
           AND NOT x.is_correct
           AND num_nonnulls(x.selected_label, x.spr_response) = 1)::integer AS wrong_attempts
  FROM v_user_question_last_attempt la
  JOIN questions q ON q.id  = la.question_id
  JOIN skills sk   ON sk.id = q.skill_id
  JOIN domains d   ON d.id  = sk.domain_id
 WHERE NOT la.is_correct
   AND q.is_active;

COMMENT ON VIEW v_user_mistakes IS 'Questions whose most recent answered attempt was wrong';

-- ---------------------------------------------------------------------
-- mv_leaderboard_weekly: рейтинг по XP за текущую неделю
-- (понедельник 00:00 по Asia/Almaty). Хранит готовый результат —
-- страница рейтинга не пересчитывает суммы при каждом открытии.
-- ---------------------------------------------------------------------
CREATE MATERIALIZED VIEW mv_leaderboard_weekly AS
WITH week AS (
    SELECT date_trunc('week', now() AT TIME ZONE 'Asia/Almaty') AT TIME ZONE 'Asia/Almaty' AS starts_at
)
SELECT u.id                                                    AS user_id,
       u.full_name,
       u.xp                                                    AS total_xp,
       coalesce(sum(e.points), 0)::integer                     AS weekly_xp,
       rank() OVER (ORDER BY coalesce(sum(e.points), 0) DESC)  AS rank,
       (SELECT starts_at FROM week)                            AS week_starts_at,
       now()                                                   AS refreshed_at
  FROM users u
  LEFT JOIN xp_events e
         ON e.user_id = u.id
        AND e.created_at >= (SELECT starts_at FROM week)
 WHERE u.role = 'student'
   AND u.is_active
 GROUP BY u.id, u.full_name, u.xp
WITH DATA;

-- Уникальный индекс обязателен для REFRESH MATERIALIZED VIEW CONCURRENTLY.
CREATE UNIQUE INDEX ux_mv_leaderboard_weekly_user ON mv_leaderboard_weekly (user_id);
CREATE INDEX ix_mv_leaderboard_weekly_rank ON mv_leaderboard_weekly (rank);

-- ---------------------------------------------------------------------
-- refresh_leaderboard: обновить рейтинг может только владелец MV.
-- SECURITY DEFINER = функция выполняется с правами своего владельца
-- (postgres), поэтому её может вызвать sat_app. Фиксированный
-- search_path защищает от подмены объектов через чужую схему.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION refresh_leaderboard()
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = sat, public, pg_temp
AS $$
BEGIN
    -- CONCURRENTLY: читатели рейтинга не блокируются на время обновления.
    REFRESH MATERIALIZED VIEW CONCURRENTLY sat.mv_leaderboard_weekly;
END;
$$;

REVOKE ALL ON FUNCTION refresh_leaderboard() FROM PUBLIC;


-- >>>>>>>>>>>>>>>>>>>> 06_roles.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 06_roles.sql — роли и права (принцип минимальных привилегий).
--   sat_app      — под ней работает backend: только DML, без DDL.
--   sat_readonly — аналитика: только SELECT, без паролей и токенов.
-- Роли общие для всего кластера PostgreSQL, поэтому создаём их
-- только если их ещё нет (скрипт можно запускать повторно).
-- Пароли ниже — для разработки; в продакшене смените их:
--   ALTER ROLE sat_app PASSWORD '...';
-- =====================================================================
SET search_path TO sat, public;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sat_app') THEN
        CREATE ROLE sat_app LOGIN PASSWORD 'sat_app_dev_password';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sat_readonly') THEN
        CREATE ROLE sat_readonly LOGIN PASSWORD 'sat_readonly_dev_password';
    END IF;
END;
$$;

-- Схема по умолчанию для ролей: можно писать users вместо sat.users.
ALTER ROLE sat_app      SET search_path = sat, public;
ALTER ROLE sat_readonly SET search_path = sat, public;

-- Имя базы берём из current_database(): скрипт работает и в qadam, и в qadam_test.
DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO sat_app, sat_readonly', current_database());
END;
$$;

-- Схема: USAGE (видеть объекты) есть, CREATE (создавать) нет → DDL невозможен.
REVOKE ALL ON SCHEMA sat FROM PUBLIC;
GRANT USAGE ON SCHEMA sat TO sat_app, sat_readonly;

-- ---------------- sat_app ----------------
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA sat TO sat_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA sat TO sat_app;
-- Справочники меняются только миграциями (SQL-файлами), не приложением.
REVOKE INSERT, UPDATE, DELETE ON sections, domains, skills, score_conversion FROM sat_app;
-- Журнал аудита нельзя переписать задним числом: только добавлять и читать.
REVOKE UPDATE, DELETE ON question_audit FROM sat_app;
-- Функции и процедуры (ALL ROUTINES = функции + процедуры).
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA sat TO sat_app;
GRANT EXECUTE ON FUNCTION refresh_leaderboard() TO sat_app;

-- ---------------- sat_readonly ----------------
GRANT SELECT ON ALL TABLES IN SCHEMA sat TO sat_readonly;
-- Секреты аналитику не нужны: забираем таблицу целиком и отдаём только безопасные колонки.
REVOKE SELECT ON users, refresh_tokens FROM sat_readonly;
GRANT SELECT (id, full_name, role, current_score, target_score, sat_date, timezone,
              xp, is_active, created_at, last_login_at)
   ON users TO sat_readonly;

-- ---------------- будущие объекты ----------------
-- Таблицы, которые postgres создаст в схеме sat позже, сразу получат те же права.
ALTER DEFAULT PRIVILEGES IN SCHEMA sat GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sat_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA sat GRANT USAGE, SELECT ON SEQUENCES TO sat_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA sat GRANT SELECT ON TABLES TO sat_readonly;


-- >>>>>>>>>>>>>>>>>>>> 07_seed_reference.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 07_seed_reference.sql — справочные данные:
-- разделы, домены, 29 навыков Digital SAT и таблица перевода баллов.
-- =====================================================================
SET search_path TO sat, public;

INSERT INTO sections (code, name, sort_order) VALUES
    ('RW',   'Reading and Writing', 1),
    ('MATH', 'Math',                2);

-- exam_weight — примерная доля раздела, которую занимает домен на экзамене.
INSERT INTO domains (section_id, code, name, exam_weight, sort_order)
SELECT s.id, v.code, v.name, v.weight, v.sort_order
  FROM (VALUES
        ('RW',   'INI',  'Information and Ideas',              0.26, 1),
        ('RW',   'CAS',  'Craft and Structure',                0.28, 2),
        ('RW',   'EOI',  'Expression of Ideas',                0.20, 3),
        ('RW',   'SEC',  'Standard English Conventions',       0.26, 4),
        ('MATH', 'ALG',  'Algebra',                            0.35, 5),
        ('MATH', 'ADV',  'Advanced Math',                      0.35, 6),
        ('MATH', 'PSDA', 'Problem-Solving and Data Analysis',  0.15, 7),
        ('MATH', 'GEO',  'Geometry and Trigonometry',          0.15, 8)
       ) AS v(section_code, code, name, weight, sort_order)
  JOIN sections s ON s.code = v.section_code
 ORDER BY v.sort_order;

INSERT INTO skills (domain_id, code, name, description, sort_order)
SELECT d.id, v.code, v.name, v.description, v.sort_order
  FROM (VALUES
        -- Reading and Writing (10)
        ('INI', 'CID',   'Central Ideas and Details',
                'Identify the main idea of a text and the details that support it.', 1),
        ('INI', 'INF',   'Inferences',
                'Draw the most logical conclusion that a text supports.', 2),
        ('INI', 'COE',   'Command of Evidence',
                'Choose the quotation or data point that best supports a claim.', 3),
        ('CAS', 'WIC',   'Words in Context',
                'Pick the word or phrase that fits the meaning and tone of the context.', 4),
        ('CAS', 'TSP',   'Text Structure and Purpose',
                'Explain how a text is organised and why the author wrote a part of it.', 5),
        ('CAS', 'CTC',   'Cross-Text Connections',
                'Compare how two texts on the same topic relate to each other.', 6),
        ('EOI', 'SYN',   'Rhetorical Synthesis',
                'Use notes to write a sentence that achieves a specific goal.', 7),
        ('EOI', 'TRA',   'Transitions',
                'Choose the transition that shows the logical relationship between ideas.', 8),
        ('SEC', 'BOU',   'Boundaries',
                'Punctuate sentence boundaries correctly: periods, semicolons, colons, dashes, commas.', 9),
        ('SEC', 'FSS',   'Form, Structure, and Sense',
                'Apply agreement, verb tense, pronoun and modifier rules.', 10),
        -- Math: Algebra (5)
        ('ALG', 'LIN1',  'Linear equations in one variable',
                'Create and solve linear equations with one unknown.', 11),
        ('ALG', 'LINF',  'Linear functions',
                'Interpret slope, intercepts and values of linear functions.', 12),
        ('ALG', 'LIN2',  'Linear equations in two variables',
                'Work with equations such as ax + by = c and their graphs.', 13),
        ('ALG', 'SYS',   'Systems of two linear equations in two variables',
                'Solve systems and interpret their solutions.', 14),
        ('ALG', 'INEQ',  'Linear inequalities in one or two variables',
                'Create, solve and interpret linear inequalities.', 15),
        -- Math: Advanced Math (3)
        ('ADV', 'NLF',   'Nonlinear functions',
                'Quadratic, exponential and other nonlinear functions and their graphs.', 16),
        ('ADV', 'NLEQ',  'Nonlinear equations in one variable and systems of equations in two variables',
                'Solve quadratic, radical and rational equations and nonlinear systems.', 17),
        ('ADV', 'EQEX',  'Equivalent expressions',
                'Rewrite expressions by factoring, expanding and using exponent rules.', 18),
        -- Math: Problem-Solving and Data Analysis (7)
        ('PSDA', 'RATIO', 'Ratios, rates, proportional relationships, and units',
                'Solve problems with ratios, rates, proportions and unit conversion.', 19),
        ('PSDA', 'PCT',   'Percentages',
                'Percent of a quantity, percent change and repeated percent change.', 20),
        ('PSDA', 'DATA1', 'One-variable data: distributions and measures of center and spread',
                'Mean, median, range and standard deviation of a data set.', 21),
        ('PSDA', 'DATA2', 'Two-variable data: models and scatterplots',
                'Lines of best fit, linear and exponential models from data.', 22),
        ('PSDA', 'PROB',  'Probability and conditional probability',
                'Compute probabilities, including from two-way tables.', 23),
        ('PSDA', 'INFER', 'Inference from sample statistics and margin of error',
                'Generalise from a random sample and interpret margin of error.', 24),
        ('PSDA', 'CLAIM', 'Evaluating statistical claims: observational studies and experiments',
                'Decide what conclusions a study design supports.', 25),
        -- Math: Geometry and Trigonometry (4)
        ('GEO', 'AREA',  'Area and volume',
                'Area, surface area and volume of figures and solids.', 26),
        ('GEO', 'LAT',   'Lines, angles, and triangles',
                'Angle relationships, similar triangles and the triangle sum.', 27),
        ('GEO', 'TRIG',  'Right triangles and trigonometry',
                'Pythagorean theorem, special right triangles, sine, cosine, tangent.', 28),
        ('GEO', 'CIRC',  'Circles',
                'Arc length, sectors, radians and equations of circles.', 29)
       ) AS v(domain_code, code, name, description, sort_order)
  JOIN domains d ON d.code = v.domain_code
 ORDER BY v.sort_order;

-- ---------------------------------------------------------------------
-- Таблица перевода «% правильных → балл раздела».
-- ПРИБЛИЗИТЕЛЬНАЯ ОЦЕНКА, НЕ ОФИЦИАЛЬНАЯ ШКАЛА COLLEGE BOARD.
--   harder: score = 200 + 600 · p^0.85   (p = доля от 0 до 1, потолок 800)
--   easier: score = 200 + 440 · p        (потолок 640: нижняя ветка
--                                         не даёт высоких баллов)
-- Результат округляется до 10. Обе функции монотонно растут,
-- а harder ≥ easier при любом p.
-- generate_series(0, 100) даёт 101 строку на каждую пару (раздел, вариант).
-- ---------------------------------------------------------------------
INSERT INTO score_conversion (section_id, module2_variant, percent_correct, scaled_score)
SELECT s.id,
       v.variant,
       p.pct,
       (round((200 + v.span * power(p.pct / 100.0, v.exponent)) / 10.0) * 10)::smallint
  FROM sections s
 CROSS JOIN (VALUES ('easier'::module_variant, 440, 1.00),
                    ('harder'::module_variant, 600, 0.85)) AS v(variant, span, exponent)
 CROSS JOIN generate_series(0, 100) AS p(pct)
 ORDER BY s.id, v.variant, p.pct;


-- >>>>>>>>>>>>>>>>>>>> 08_seed_demo.sql >>>>>>>>>>>>>>>>>>>>
-- =====================================================================
-- 08_seed_demo.sql — демо-данные, чтобы сайт был «живым» сразу.
--   * пользователи (admin, демо-студент и 6 учеников для рейтинга);
--   * 74 ОРИГИНАЛЬНЫХ вопроса (не копии College Board), минимум 2 на навык;
--   * мини-тест «Qadam Diagnostic» (6 модулей по 6 вопросов);
--   * 6 списков по 25 слов (150 слов) с переводами RU/KK;
--   * 8 уроков с привязанными вопросами;
--   * история демо-студента за 3 недели и активность других учеников.
-- Пароли хешируются через pgcrypto: crypt(пароль, gen_salt('bf', 12)) —
-- это тот же bcrypt, который проверяет backend.
-- Апострофы в текстах набраны как ’ (U+2019), чтобы не экранировать ''.
-- =====================================================================
SET search_path TO sat, public;

-- ---------------------------------------------------------------------
-- 1. Пользователи
-- ---------------------------------------------------------------------
INSERT INTO users (email, password_hash, full_name, role, current_score, target_score,
                   sat_date, goal_text, created_at, last_login_at)
VALUES
    ('admin@example.com',     crypt('Admin123!',   gen_salt('bf', 12)), 'Qadam Admin',        'admin',
        NULL, NULL, NULL, NULL, now() - interval '60 days', now() - interval '1 day'),
    ('student@example.com',   crypt('Student123!', gen_salt('bf', 12)), 'Aliya Serikova',     'student',
        1180, 1400, current_date + 56, 'Score 1400+ to apply for scholarships at universities abroad',
        now() - interval '24 days', now() - interval '1 hour'),
    ('aruzhan@example.com',   crypt('Student123!', gen_salt('bf', 12)), 'Aruzhan Bekova',     'student',
        1250, 1450, current_date + 35, 'Get into an engineering program', now() - interval '22 days', now() - interval '2 hours'),
    ('dias@example.com',      crypt('Student123!', gen_salt('bf', 12)), 'Dias Nurlanov',      'student',
        1050, 1300, current_date + 77, 'Improve my reading score', now() - interval '20 days', now() - interval '1 day'),
    ('madina@example.com',    crypt('Student123!', gen_salt('bf', 12)), 'Madina Seitkali',    'student',
        1320, 1500, current_date + 35, 'Top 50 university in the US', now() - interval '19 days', now() - interval '3 hours'),
    ('timur@example.com',     crypt('Student123!', gen_salt('bf', 12)), 'Timur Akhmetov',     'student',
        990,  1250, current_date + 98, 'Pass the Math section with confidence', now() - interval '16 days', now() - interval '2 days'),
    ('aigerim@example.com',   crypt('Student123!', gen_salt('bf', 12)), 'Aigerim Zhakupova',  'student',
        1150, 1350, current_date + 56, 'Study economics in Europe', now() - interval '14 days', now() - interval '5 hours'),
    ('nursultan@example.com', crypt('Student123!', gen_salt('bf', 12)), 'Nursultan Omarov',   'student',
        1210, 1400, current_date + 77, 'Win a full scholarship', now() - interval '12 days', now() - interval '6 hours');

-- ---------------------------------------------------------------------
-- 2. Вопросы Reading and Writing (30) + варианты ответов
-- Один оператор: data-modifying CTE вставляет вопросы (RETURNING id),
-- а внешний INSERT раскладывает массив choices в 4 строки answer_choices
-- через unnest(...) WITH ORDINALITY (1 → A, 2 → B, ...).
-- ---------------------------------------------------------------------
WITH data (external_id, skill_code, difficulty, qtype, stimulus, stem, choices, correct, explanation, spr) AS (
VALUES
-- ===== Boundaries =====
('QD-BOU-01', 'BOU', 'easy', 'mcq',
 '<p>The snow leopard is extremely difficult to observe in the wild ______ researchers often rely on camera traps placed along mountain ridges to study its behavior.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['wild, researchers', 'wild; researchers', 'wild researchers', 'wild and, researchers'], 'B',
 '<p>Both parts of the sentence are independent clauses (each could stand alone as a sentence). A semicolon can join two independent clauses, so <b>B</b> is correct. Choice A is a comma splice, C is a run-on (fused) sentence, and D places the comma after the conjunction instead of before it.</p>',
 NULL),
('QD-BOU-02', 'BOU', 'medium', 'mcq',
 '<p>The museum’s new exhibit has one clear purpose ______ it shows visitors how nomadic families adapted their homes to the harsh climate of the steppe.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['purpose: it', 'purpose, it', 'purpose it', 'purpose, which it'], 'A',
 '<p>The second clause explains what the “one clear purpose” is. A colon is used after an independent clause to introduce an explanation, so <b>A</b> is correct. B is a comma splice, C is a run-on sentence, and D creates an ungrammatical clause (“which it shows visitors how…”).</p>',
 NULL),
('QD-BOU-03', 'BOU', 'medium', 'mcq',
 '<p>The marine biologist Sylvia Earle, who has led many ocean expeditions and spent thousands of hours underwater ______ is a well-known advocate for protecting the high seas.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['underwater; is', 'underwater, is', 'underwater is', 'underwater—is'], 'B',
 '<p>The clause “who has led … underwater” is nonessential information about Sylvia Earle. It opens with a comma, so it must close with a comma: <b>B</b>. A semicolon (A) cannot separate a subject from its verb, C leaves the clause open, and D mixes a comma with a dash.</p>',
 NULL),
('QD-BOU-04', 'BOU', 'hard', 'mcq',
 '<p>Kazakh dombra players have traditionally learned new pieces by ear rather than from written scores ______ two performers of the same küy may play it in noticeably different ways.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['scores, as a result,', 'scores; as a result,', 'scores; as a result', 'scores as a result,'], 'B',
 '<p>Two independent clauses must be separated by a semicolon (or a period), and the introductory phrase “as a result” at the start of the second clause is followed by a comma. Only <b>B</b> does both. A is a comma splice, C omits the comma after the transition, and D is a run-on.</p>',
 NULL),
-- ===== Words in Context =====
('QD-WIC-01', 'WIC', 'easy', 'mcq',
 '<p>Although the first results of the experiment seemed promising, the team remained ______: they insisted on repeating the trial three more times before announcing anything.</p>',
 '<p>Which choice completes the text with the most logical and precise word or phrase?</p>',
 ARRAY['cautious', 'careless', 'boastful', 'indifferent'], 'A',
 '<p>The colon introduces evidence for the blank: the team repeated the trial before announcing results. That behavior is <b>cautious</b>. “Careless” and “boastful” describe the opposite behavior, and “indifferent” would mean the team did not care about the results.</p>',
 NULL),
('QD-WIC-02', 'WIC', 'medium', 'mcq',
 '<p>The architect’s design for the new library is notably ______: instead of decorative columns and ornate carvings, it features plain concrete walls, large windows, and a single open reading room.</p>',
 '<p>Which choice completes the text with the most logical and precise word or phrase?</p>',
 ARRAY['lavish', 'fragile', 'austere', 'ambiguous'], 'C',
 '<p>The text contrasts ornate decoration with “plain concrete walls” and “a single open reading room.” A design that is simple and without decoration is <b>austere</b>. “Lavish” means the opposite, and nothing in the text suggests the building is fragile or unclear.</p>',
 NULL),
('QD-WIC-03', 'WIC', 'hard', 'mcq',
 '<p>In her review, the critic argued that the novel’s ending feels unearned. The sudden reconciliation between the two brothers, she wrote, does not ______ with everything the reader has learned about their long and bitter rivalry.</p>',
 '<p>Which choice completes the text with the most logical and precise word or phrase?</p>',
 ARRAY['compete', 'square', 'argue', 'settle'], 'B',
 '<p>The critic says the ending is not consistent with the rest of the story. The idiom “to <b>square</b> with” means “to agree with” or “to be consistent with.” “Compete with” and “argue with” do not describe consistency, and “settle with” means to resolve a dispute with someone.</p>',
 NULL),
('QD-WIC-04', 'WIC', 'hard', 'mcq',
 '<p>Historians have long treated a nineteenth-century merchant’s letters as a minor source, but the historian Dana Abenova contends that this neglect is ______: read closely, the letters reveal detailed information about prices, routes, and credit in Central Asian trade that appears in no official record.</p>',
 '<p>Which choice completes the text with the most logical and precise word or phrase?</p>',
 ARRAY['customary', 'inevitable', 'deliberate', 'unwarranted'], 'D',
 '<p>“Contends” and “but” show that Abenova disagrees with how historians treat the letters, and the colon gives her reason: the letters are valuable. So the neglect is not justified — it is <b>unwarranted</b>. “Customary” is tempting because the neglect has lasted a long time, but it does not express her criticism.</p>',
 NULL),
-- ===== Transitions =====
('QD-TRA-01', 'TRA', 'easy', 'mcq',
 '<p>Honeybees share the location of food through a movement called the waggle dance. The angle of the dance indicates the direction of the food relative to the sun. ______ the duration of the dance’s waggle portion signals how far away the food is.</p>',
 '<p>Which choice completes the text with the most logical transition?</p>',
 ARRAY['Nevertheless,', 'For instance,', 'Additionally,', 'In contrast,'], 'C',
 '<p>The third sentence adds a second piece of information that the dance communicates (distance, after direction). <b>Additionally</b> signals an addition. The sentence is not a contrast (A, D) and not an example of the previous sentence (B).</p>',
 NULL),
('QD-TRA-02', 'TRA', 'medium', 'mcq',
 '<p>Around 1900, electric cars were quiet, clean, and easy to start, and for a time they were among the most popular vehicles in several American cities. ______ inexpensive mass-produced gasoline cars and the spread of long paved roads soon pushed electric models off the market.</p>',
 '<p>Which choice completes the text with the most logical transition?</p>',
 ARRAY['However,', 'Therefore,', 'Similarly,', 'In other words,'], 'A',
 '<p>The first sentence describes the success of electric cars; the second describes their decline. A contrast is needed, so <b>However</b> is correct. “Therefore” would mean their popularity caused their decline, and “Similarly” and “In other words” signal agreement or restatement.</p>',
 NULL),
('QD-TRA-03', 'TRA', 'medium', 'mcq',
 '<p>Lake Balkhash in Kazakhstan has an unusual feature: its western part is nearly fresh, while its eastern part is noticeably salty. The two parts are connected only by a narrow strait. ______ water from the Ili River, which flows into the western part, mixes only slowly with the water in the east.</p>',
 '<p>Which choice completes the text with the most logical transition?</p>',
 ARRAY['For example,', 'Even so,', 'Likewise,', 'As a result,'], 'D',
 '<p>The narrow strait is the cause; the slow mixing of the river water is the effect. <b>As a result</b> signals a consequence. The sentence is not an example (A), does not contradict the previous one (B), and is not a similar, separate point (C).</p>',
 NULL),
('QD-TRA-04', 'TRA', 'hard', 'mcq',
 '<p>An economist predicted that a new tax on sugary drinks would reduce purchases of those drinks without lowering families’ overall food spending. Her prediction was largely confirmed: purchases of sugary drinks fell by nearly a fifth in the first year. ______ total household spending on groceries stayed almost unchanged, as families shifted their money to other products.</p>',
 '<p>Which choice completes the text with the most logical transition?</p>',
 ARRAY['In contrast,', 'Moreover,', 'Instead,', 'Nonetheless,'], 'B',
 '<p>The economist predicted two things. The text first confirms one (purchases fell), then adds evidence confirming the second (spending did not drop). <b>Moreover</b> adds a further supporting point. “In contrast” is tempting because one number fell and another did not, but both facts support the same prediction, so there is no contrast in the argument.</p>',
 NULL),
-- ===== Form, Structure, and Sense =====
('QD-FSS-01', 'FSS', 'easy', 'mcq',
 '<p>The collection of handwritten letters, which researchers discovered in an old family trunk, ______ new details about everyday life in nineteenth-century Semey.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['provide', 'provides', 'are providing', 'have provided'], 'B',
 '<p>The subject of the sentence is “collection,” which is singular; “letters” is part of the phrase “of handwritten letters.” A singular subject needs a singular verb: <b>provides</b>. The other choices are plural verb forms.</p>',
 NULL),
('QD-FSS-02', 'FSS', 'easy', 'mcq',
 '<p>Many of the island’s bird species build ______ nests directly on the ground, since no native predators ever lived there.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['its', 'they’re', 'their', 'there'], 'C',
 '<p>The pronoun refers to “many of the island’s bird species,” a plural noun phrase, and it must show possession (whose nests?). The plural possessive pronoun is <b>their</b>. “Its” is singular, “they’re” means “they are,” and “there” refers to a place.</p>',
 NULL),
('QD-FSS-03', 'FSS', 'medium', 'mcq',
 '<p>By the time the climbers finally reached the summit, they ______ nearly two months acclimatizing to the thin air at lower camps.</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['spend', 'will have spent', 'have spent', 'had spent'], 'D',
 '<p>The acclimatizing happened before another past event (reaching the summit). An action completed before another past action takes the past perfect: <b>had spent</b>. “Spend” is present, “will have spent” is future perfect, and “have spent” connects the action to the present.</p>',
 NULL),
('QD-FSS-04', 'FSS', 'hard', 'mcq',
 '<p>Having analyzed thousands of satellite images of the Aral Sea region taken over five decades, ______</p>',
 '<p>Which choice completes the text so that it conforms to the conventions of Standard English?</p>',
 ARRAY['the shoreline was found by researchers to have retreated more than 100 kilometers in some places.',
       'it was concluded that the shoreline had retreated more than 100 kilometers in some places.',
       'the researchers concluded that the shoreline had retreated more than 100 kilometers in some places.',
       'more than 100 kilometers of shoreline retreat was found by the researchers in some places.'], 'C',
 '<p>The opening phrase “Having analyzed thousands of satellite images…” is a modifier; the noun that comes right after the comma must be the one who did the analyzing. Only <b>the researchers</b> can analyze images, so C is correct. The other choices create dangling modifiers: the shoreline, “it,” and “kilometers” did not analyze anything.</p>',
 NULL),
-- ===== Rhetorical Synthesis =====
('QD-SYN-01', 'SYN', 'medium', 'mcq',
 '<p>While researching a topic, a student has taken the following notes:</p><ul><li>The Baikonur Cosmodrome is located in Kazakhstan.</li><li>Sputnik 1, the first artificial satellite, was launched from Baikonur in 1957.</li><li>Yuri Gagarin’s 1961 flight, the first human spaceflight, also began at Baikonur.</li><li>Today the site is still used for crewed launches to the International Space Station.</li></ul>',
 '<p>The student wants to emphasize the historical significance of the Baikonur Cosmodrome. Which choice most effectively uses relevant information from the notes to accomplish this goal?</p>',
 ARRAY['The Baikonur Cosmodrome, which is located in Kazakhstan, is still in use today.',
       'Both Sputnik 1, the first artificial satellite, and Yuri Gagarin, the first human in space, were launched from Kazakhstan’s Baikonur Cosmodrome.',
       'Crewed launches to the International Space Station take place at the Baikonur Cosmodrome.',
       'In 1961, Yuri Gagarin made a flight that began at a site in Kazakhstan.'], 'B',
 '<p>The goal is <i>historical significance</i>. Choice <b>B</b> names two historic “firsts” that began at Baikonur. A and C focus on the present, and D mentions one flight without explaining why it mattered or naming the site.</p>',
 NULL),
('QD-SYN-02', 'SYN', 'easy', 'mcq',
 '<p>While researching a topic, a student has taken the following notes:</p><ul><li>Abai Kunanbayuly (1845–1904) was a Kazakh poet and philosopher.</li><li>He translated works by Russian writers such as Alexander Pushkin and Ivan Krylov into Kazakh.</li><li>His <i>Book of Words</i> is a collection of short philosophical prose pieces.</li><li>He is often called a founder of modern Kazakh written literature.</li></ul>',
 '<p>The student wants to introduce Abai Kunanbayuly to an audience unfamiliar with him. Which choice most effectively uses relevant information from the notes to accomplish this goal?</p>',
 ARRAY['Abai Kunanbayuly (1845–1904), a Kazakh poet and philosopher, is often called a founder of modern Kazakh written literature.',
       'The <i>Book of Words</i> is a collection of short philosophical prose pieces.',
       'Alexander Pushkin and Ivan Krylov were Russian writers whose works were translated into Kazakh.',
       'Abai translated Pushkin into Kazakh, and he also wrote prose.'], 'A',
 '<p>An introduction should tell the audience who the person was and why he matters. Choice <b>A</b> gives his dates, his roles, and his importance. B and C do not even identify Abai, and D assumes the reader already knows who he is.</p>',
 NULL),
('QD-SYN-03', 'SYN', 'hard', 'mcq',
 '<p>While researching a topic, a student has taken the following notes:</p><ul><li>A teacher compared two ways of memorizing vocabulary.</li><li>Group A reread word lists for 30 minutes.</li><li>Group B spent 30 minutes testing themselves with flashcards.</li><li>One week later, Group B remembered about 40% more words than Group A.</li></ul>',
 '<p>The student wants to present the result of the comparison while acknowledging that both groups studied for the same length of time. Which choice most effectively uses relevant information from the notes to accomplish this goal?</p>',
 ARRAY['One week later, students who tested themselves with flashcards remembered about 40% more words than students who reread lists.',
       'Both groups in the teacher’s comparison studied vocabulary for 30 minutes.',
       'Although both groups studied for 30 minutes, the students who tested themselves with flashcards remembered about 40% more words a week later than those who reread lists.',
       'Self-testing with flashcards is one method that students use to memorize vocabulary.'], 'C',
 '<p>The goal has two parts: the result <i>and</i> the equal study time. Only <b>C</b> includes both. A gives the result without the equal time, B gives the equal time without the result, and D gives neither.</p>',
 NULL),
-- ===== Command of Evidence =====
('QD-COE-01', 'COE', 'medium', 'mcq',
 '<p>Biologist Zhanar Omarova studies saiga antelopes on the Kazakh steppe. She hypothesizes that saiga herds choose their calving grounds mainly based on distance from roads and settlements rather than on the quality of the vegetation.</p>',
 '<p>Which finding, if true, would most directly support Omarova’s hypothesis?</p>',
 ARRAY['Saiga herds returned every year to calving grounds with rich vegetation, regardless of how close those grounds were to roads.',
       'After a new road was built near a traditional calving ground with excellent vegetation, the herds moved to a more remote area with poorer vegetation.',
       'Saiga calves grow faster when their mothers have access to high-quality vegetation.',
       'The total number of saigas on the steppe has increased in recent years.'], 'B',
 '<p>To support the hypothesis, a finding should show herds preferring distance from roads <i>over</i> good vegetation. In <b>B</b>, the herds give up excellent vegetation to get away from a road. A shows the opposite preference, C is about calf growth, and D is about population size.</p>',
 NULL),
('QD-COE-02', 'COE', 'hard', 'mcq',
 '<table class="data-table"><caption>Evening screen use and sleep among surveyed students</caption><thead><tr><th>Screen time after 9 p.m.</th><th>Average hours of sleep</th></tr></thead><tbody><tr><td>Less than 30 minutes</td><td>8.1</td></tr><tr><td>30–60 minutes</td><td>7.6</td></tr><tr><td>1–2 hours</td><td>7.0</td></tr><tr><td>More than 2 hours</td><td>6.4</td></tr></tbody></table><p>A school nurse surveyed 400 students about their evening habits. She concluded that students who use screens for longer periods after 9 p.m. tend to sleep less. ______</p>',
 '<p>Which choice most effectively uses data from the table to complete the statement?</p>',
 ARRAY['Students who used screens for 30–60 minutes after 9 p.m. slept an average of 7.6 hours.',
       'Most of the surveyed students used screens for 1–2 hours after 9 p.m.',
       'Students who slept an average of 7.0 hours used screens for less time than students who slept 8.1 hours.',
       'Students who used screens for more than 2 hours after 9 p.m. slept an average of 6.4 hours, compared with 8.1 hours for those who used screens for less than 30 minutes.'], 'D',
 '<p>The conclusion is about a <i>trend</i>: more screen time, less sleep. Choice <b>D</b> compares the two extremes and shows the trend. A gives a single value with no comparison, B is not shown in the table (the table gives no group sizes), and C reverses the data.</p>',
 NULL),
('QD-COE-03', 'COE', 'easy', 'mcq',
 '<p>A student claims that the city’s new public library has quickly become popular with teenagers.</p>',
 '<p>Which finding, if true, would most directly support the student’s claim?</p>',
 ARRAY['The library’s collection includes more than 200,000 books.',
       'Since the library opened, its teen study room has been fully booked every weekday afternoon.',
       'The library building was designed by a well-known architect.',
       'The library is open seven days a week.'], 'B',
 '<p>The claim is about popularity <i>with teenagers</i>. Only <b>B</b> gives evidence about teenagers actually using the library. The other choices describe the library itself, not who uses it.</p>',
 NULL),
-- ===== Central Ideas and Details =====
('QD-CID-01', 'CID', 'easy', 'mcq',
 '<p>For centuries, Kazakh nomads relied on the yurt, a portable round dwelling made of a wooden frame covered with felt. A family could take a yurt apart in an hour or two and carry it on a few camels or horses. The felt kept the interior warm in winter, and in summer the lower edges could be rolled up to let air flow through. Today, yurts are still used on summer pastures and during celebrations.</p>',
 '<p>Which choice best states the main idea of the text?</p>',
 ARRAY['The yurt was a practical dwelling well suited to a nomadic way of life, and it remains in use today.',
       'Yurts are made only of felt and are difficult to transport.',
       'Most Kazakh families today prefer yurts to permanent houses.',
       'Camels were more important than horses for nomadic families.'], 'A',
 '<p>Every detail in the text — portability, warmth in winter, ventilation in summer — shows why the yurt suited nomadic life, and the last sentence says it is still used. <b>A</b> captures this. B contradicts the text, and C and D are not supported.</p>',
 NULL),
('QD-CID-02', 'CID', 'medium', 'mcq',
 '<p>Urban planners once assumed that adding lanes to a busy highway would permanently reduce traffic jams. Studies of many cities, however, have found that new lanes tend to fill up within a few years, as drivers who had avoided the highway begin to use it and new homes and businesses appear along the route. This effect, known as induced demand, has led some planners to focus instead on public transportation and on managing when people travel.</p>',
 '<p>According to the text, why have some planners shifted their focus away from adding highway lanes?</p>',
 ARRAY['New lanes are too expensive to build and maintain.',
       'Additional lanes tend to attract more traffic, so congestion returns.',
       'Drivers generally prefer public transportation to highways.',
       'Building homes and businesses near highways is not allowed.'], 'B',
 '<p>The text explains induced demand: new lanes attract new drivers and development, so the lanes fill up again. That is why planners changed focus — <b>B</b>. The text never mentions cost (A), driver preferences (C), or bans on development (D).</p>',
 NULL),
-- ===== Inferences =====
('QD-INF-01', 'INF', 'medium', 'mcq',
 '<p>Archaeologists excavating a site in the mountains of eastern Kazakhstan found grains of wheat and barley in layers dated to roughly 4,500 years ago. Wheat and barley were first domesticated in Southwest Asia, thousands of kilometers away, and the wild ancestors of these crops do not grow in the region of the site. These findings suggest that ______</p>',
 '<p>Which choice most logically completes the text?</p>',
 ARRAY['the people living at the site had domesticated wheat and barley on their own.',
       'the crops, or knowledge of how to grow them, had reached the region from elsewhere by about 4,500 years ago.',
       'wheat and barley were domesticated earlier in Kazakhstan than in Southwest Asia.',
       'the site was abandoned before wheat and barley could be grown there.'], 'B',
 '<p>The crops were domesticated far away, and their wild ancestors do not grow near the site, so local domestication (A, C) is unlikely. The grains were found at the site, which contradicts D. The logical conclusion is that the crops spread to the region: <b>B</b>.</p>',
 NULL),
('QD-INF-02', 'INF', 'hard', 'mcq',
 '<p>In a study of urban birds, researchers recorded the songs of great tits living near busy roads and in quiet parks. Birds near roads sang with a higher minimum pitch than birds in parks. Traffic noise is concentrated at low frequencies. The researchers also found that females in noisy areas responded more strongly to high-pitched songs than to low-pitched ones. Taken together, these findings suggest that ______</p>',
 '<p>Which choice most logically completes the text?</p>',
 ARRAY['great tits living in parks are physically unable to sing at high pitches.',
       'traffic noise causes female great tits to prefer males from quiet parks.',
       'birds near roads may sing at higher pitches so that their songs are not drowned out by low-frequency traffic noise.',
       'the pitch of a bird’s song has no effect on how females respond to it.'], 'C',
 '<p>Traffic noise is low-pitched; road birds sing higher; and in noisy places, high songs get a stronger response. Together these suggest that singing higher helps songs be heard over the noise — <b>C</b>. Nothing shows park birds cannot sing high (A) or that females prefer park males (B), and D contradicts the findings.</p>',
 NULL),
-- ===== Text Structure and Purpose =====
('QD-TSP-01', 'TSP', 'medium', 'mcq',
 '<p>Many visitors to Charyn Canyon in southeastern Kazakhstan expect to see only bare red rock. <u>Yet along the river at the canyon floor grows a rare grove of Sogdian ash, a tree species whose ancestors covered the region long before the last ice age.</u> The grove gives scientists a glimpse of what the region’s vegetation may have looked like millions of years ago.</p>',
 '<p>Which choice best describes the function of the underlined sentence in the text as a whole?</p>',
 ARRAY['It introduces a feature that contradicts the expectation described in the previous sentence.',
       'It explains why visitors are often disappointed by the canyon.',
       'It provides evidence that the canyon is younger than scientists once believed.',
       'It summarizes the main argument of a scientific study.'], 'A',
 '<p>The first sentence describes an expectation (only bare rock). The underlined sentence begins with “Yet” and describes a rare forest — something that goes against that expectation. So <b>A</b> is correct. Nothing suggests disappointment (B), the canyon’s age (C), or a specific study (D).</p>',
 NULL),
('QD-TSP-02', 'TSP', 'hard', 'mcq',
 '<p>Critics sometimes describe public libraries as outdated, arguing that the internet has made printed books unnecessary. But a library has never been only a warehouse for books. It offers a quiet place to study, free access to computers for people who cannot afford them, and programs that bring together neighbors who might otherwise never meet. In this sense, the library’s value lies less in what it stores than in what it makes possible.</p>',
 '<p>Which choice best describes the overall structure of the text?</p>',
 ARRAY['It describes the history of libraries and then predicts their decline.',
       'It presents a criticism of libraries and then responds by redefining what makes libraries valuable.',
       'It compares printed and digital books and concludes that printed books are superior.',
       'It lists several problems that libraries face and proposes a solution to each.'], 'B',
 '<p>The text opens with critics’ view (libraries are outdated), turns with “But,” and argues that a library’s value is in the services it provides, not in the books it stores. That is a criticism followed by a response that redefines value: <b>B</b>.</p>',
 NULL),
-- ===== Cross-Text Connections =====
('QD-CTC-01', 'CTC', 'medium', 'mcq',
 '<p><b>Text 1</b></p><p>Some nutrition researchers argue that eating breakfast is essential for students’ concentration. In their studies, students who skipped breakfast scored lower on morning attention tests than students who ate breakfast.</p><p><b>Text 2</b></p><p>Other researchers point out that most breakfast studies compare students from very different households. When a recent study compared the same students on days with and without breakfast, the differences in attention were small. These researchers suggest that factors such as sleep and overall diet may matter more.</p>',
 '<p>Based on the texts, how would the researchers in Text 2 most likely respond to the findings described in Text 1?</p>',
 ARRAY['By arguing that the differences found in Text 1 may be partly explained by other differences between the groups of students.',
       'By agreeing that skipping breakfast is the main cause of poor concentration.',
       'By claiming that eating breakfast actually harms students’ attention.',
       'By noting that the studies in Text 1 included too many students.'], 'A',
 '<p>Text 2 criticizes studies that compare students from different households — exactly the kind of comparison in Text 1 — and suggests other factors (sleep, diet) matter more. So they would say the Text 1 differences may come from other differences between the groups: <b>A</b>.</p>',
 NULL),
('QD-CTC-02', 'CTC', 'hard', 'mcq',
 '<p><b>Text 1</b></p><p>Historians traditionally described the Silk Road as a single great highway linking China and the Mediterranean, along which merchants carried silk over enormous distances.</p><p><b>Text 2</b></p><p>More recent scholarship portrays the Silk Road as a shifting network of many shorter routes. Most traders, these scholars note, traveled only part of the way, passing goods to other merchants at regional markets; few, if any, individuals carried goods from one end to the other.</p>',
 '<p>Based on the texts, the scholars in Text 2 would most likely say that the description in Text 1 is</p>',
 ARRAY['correct, because merchants regularly traveled the entire route.',
       'mistaken about whether any trade took place between China and the Mediterranean.',
       'unsupported, because silk was rarely traded at all.',
       'misleading about how the trade was organized and how far individual merchants traveled.'], 'D',
 '<p>Text 2 does not deny that goods moved between China and the Mediterranean; it disagrees with the picture of one highway traveled end to end by the same merchants. So Text 1 is misleading about the <i>organization</i> of trade: <b>D</b>. A contradicts Text 2, and B and C go beyond what Text 2 says.</p>',
 NULL)
),
inserted AS (
    INSERT INTO questions (external_id, skill_id, difficulty, qtype, stimulus_html, stem_html,
                           explanation_html, spr_answers, source)
    SELECT d.external_id, s.id, d.difficulty::difficulty_level, d.qtype::question_type,
           d.stimulus, d.stem, d.explanation, d.spr::text[], 'original'
      FROM data d
      JOIN skills s ON s.code = d.skill_code
     ORDER BY s.sort_order, d.external_id
    RETURNING id, external_id
)
INSERT INTO answer_choices (question_id, label, content_html, is_correct)
SELECT i.id, chr(64 + c.n::integer), c.content, chr(64 + c.n::integer) = d.correct
  FROM inserted i
  JOIN data d ON d.external_id = i.external_id
 CROSS JOIN LATERAL unnest(d.choices) WITH ORDINALITY AS c(content, n);

-- ---------------------------------------------------------------------
-- 3. Вопросы Math (44): MCQ и SPR. Формулы — LaTeX в \( ... \),
-- на сайте их рисует KaTeX. Для SPR choices = NULL, а spr — список
-- допустимых ответов (бэкенд сравнивает после нормализации).
-- ---------------------------------------------------------------------
WITH data (external_id, skill_code, difficulty, qtype, stimulus, stem, choices, correct, explanation, spr) AS (
VALUES
-- ===== Linear equations in one variable =====
('QD-LIN1-01', 'LIN1', 'easy', 'mcq', NULL,
 '<p>If \(3x + 7 = 22\), what is the value of \(x\)?</p>',
 ARRAY['3', '5', '7', '15'], 'B',
 '<p>Subtract 7 from both sides: \(3x = 15\). Divide by 3: \(x = 5\).</p>', NULL),
('QD-LIN1-02', 'LIN1', 'easy', 'spr', NULL,
 '<p>If \(\dfrac{x}{4} - 2 = 3\), what is the value of \(x\)?</p>',
 NULL, NULL,
 '<p>Add 2 to both sides: \(\dfrac{x}{4} = 5\). Multiply by 4: \(x = 20\).</p>', ARRAY['20']),
('QD-LIN1-03', 'LIN1', 'medium', 'mcq', NULL,
 '<p>A taxi in Almaty charges a fixed fee of 500 tenge plus 120 tenge per kilometer. A ride cost 2,780 tenge in total. How many kilometers long was the ride?</p>',
 ARRAY['15', '19', '23', '28'], 'B',
 '<p>Let \(k\) be the number of kilometers: \(500 + 120k = 2780\). Then \(120k = 2280\), so \(k = 19\).</p>', NULL),
('QD-LIN1-04', 'LIN1', 'hard', 'spr', NULL,
 '<p>In the equation \(4(x - k) = 2x + 2(x + 3)\), \(k\) is a constant. If the equation has infinitely many solutions, what is the value of \(k\)?</p>',
 NULL, NULL,
 '<p>Expand both sides: \(4x - 4k = 4x + 6\). The \(x\)-terms are equal, so the equation is true for every \(x\) only when the constants are equal too: \(-4k = 6\), so \(k = -\tfrac{3}{2} = -1.5\).</p>',
 ARRAY['-3/2', '-1.5']),
-- ===== Linear functions =====
('QD-LINF-01', 'LINF', 'easy', 'mcq', NULL,
 '<p>The function \(f\) is defined by \(f(x) = 4x - 9\). What is the value of \(f(5)\)?</p>',
 ARRAY['11', '20', '-1', '29'], 'A',
 '<p>Substitute 5 for \(x\): \(f(5) = 4(5) - 9 = 20 - 9 = 11\).</p>', NULL),
('QD-LINF-02', 'LINF', 'medium', 'mcq', NULL,
 '<p>A plant was 12 centimeters tall when a student began measuring it, and it grew 1.5 centimeters per week. Which function \(h\) gives the plant’s height, in centimeters, \(w\) weeks after the student began measuring?</p>',
 ARRAY['\(h(w) = 12w + 1.5\)', '\(h(w) = 1.5w + 12\)', '\(h(w) = 13.5w\)', '\(h(w) = 12 - 1.5w\)'], 'B',
 '<p>The starting height (12) is the constant term, and the weekly growth (1.5) is the rate multiplied by \(w\): \(h(w) = 1.5w + 12\).</p>', NULL),
('QD-LINF-03', 'LINF', 'hard', 'spr', NULL,
 '<p>The graph of the linear function \(g\) passes through the points \((2, 7)\) and \((6, 19)\). If \(g(k) = 40\), what is the value of \(k\)?</p>',
 NULL, NULL,
 '<p>Slope: \(\dfrac{19 - 7}{6 - 2} = 3\). Using \((2, 7)\): \(7 = 3(2) + b\), so \(b = 1\) and \(g(x) = 3x + 1\). Solve \(3k + 1 = 40\): \(k = 13\).</p>', ARRAY['13']),
-- ===== Linear equations in two variables =====
('QD-LIN2-01', 'LIN2', 'easy', 'mcq', NULL,
 '<p>A courier loads \(x\) large boxes and \(y\) small boxes so that \(5x + 2y = 40\). If the courier loads 6 large boxes, how many small boxes does the courier load?</p>',
 ARRAY['2', '5', '10', '17'], 'B',
 '<p>Substitute \(x = 6\): \(30 + 2y = 40\), so \(2y = 10\) and \(y = 5\).</p>', NULL),
('QD-LIN2-02', 'LIN2', 'hard', 'spr', NULL,
 '<p>Line \(\ell\) is perpendicular to the line \(3x - 4y = 12\) and passes through the point \((3, 1)\). What is the \(y\)-coordinate of the \(y\)-intercept of line \(\ell\)?</p>',
 NULL, NULL,
 '<p>Rewrite \(3x - 4y = 12\) as \(y = \tfrac{3}{4}x - 3\); its slope is \(\tfrac{3}{4}\). A perpendicular line has slope \(-\tfrac{4}{3}\). Through \((3, 1)\): \(y - 1 = -\tfrac{4}{3}(x - 3)\), so \(y = -\tfrac{4}{3}x + 5\). The \(y\)-intercept is 5.</p>', ARRAY['5']),
-- ===== Systems of two linear equations =====
('QD-SYS-01', 'SYS', 'easy', 'mcq', NULL,
 '<p>\(x + y = 10\)<br>\(x - y = 4\)</p><p>What is the value of \(x\) in the solution to the system of equations above?</p>',
 ARRAY['3', '6', '7', '14'], 'C',
 '<p>Add the equations: \(2x = 14\), so \(x = 7\) (and \(y = 3\)).</p>', NULL),
('QD-SYS-02', 'SYS', 'medium', 'mcq', NULL,
 '<p>\(2x + 3y = 13\)<br>\(4x - y = 5\)</p><p>Which ordered pair \((x, y)\) is the solution to the system of equations above?</p>',
 ARRAY['\((1, -1)\)', '\((2, 3)\)', '\((3, 7)\)', '\((5, 1)\)'], 'B',
 '<p>From the second equation, \(y = 4x - 5\). Substitute: \(2x + 3(4x - 5) = 13\), so \(14x = 28\), \(x = 2\), and \(y = 3\). In Desmos, graph both lines and click the intersection point \((2, 3)\). Choice D satisfies only the first equation.</p>', NULL),
('QD-SYS-03', 'SYS', 'hard', 'spr', NULL,
 '<p>\(ax + 3y = 9\)<br>\(2x + y = 5\)</p><p>In the system of equations above, \(a\) is a constant. For what value of \(a\) does the system have no solution?</p>',
 NULL, NULL,
 '<p>A system of two linear equations has no solution when the lines are parallel but not identical. The second line has slope \(-2\); the first has slope \(-\tfrac{a}{3}\). Setting \(-\tfrac{a}{3} = -2\) gives \(a = 6\). Check: \(6x + 3y = 9\) is \(2x + y = 3\), which is parallel to \(2x + y = 5\) — no solution.</p>', ARRAY['6']),
-- ===== Linear inequalities =====
('QD-INEQ-01', 'INEQ', 'easy', 'mcq', NULL,
 '<p>Which of the following values of \(x\) satisfies the inequality \(2x - 5 > 7\)?</p>',
 ARRAY['4', '5', '6', '7'], 'D',
 '<p>Add 5: \(2x > 12\). Divide by 2: \(x > 6\). Of the choices, only 7 is greater than 6. (6 itself does not work because the inequality is strict.)</p>', NULL),
('QD-INEQ-02', 'INEQ', 'medium', 'spr', NULL,
 '<p>A student has 8,000 tenge to spend on notebooks that cost 450 tenge each and pens that cost 200 tenge each. She buys 10 pens. What is the greatest number of notebooks she can buy?</p>',
 NULL, NULL,
 '<p>The pens cost \(10 \times 200 = 2000\) tenge, leaving 6,000 tenge. The inequality \(450n \le 6000\) gives \(n \le 13.\overline{3}\). The greatest whole number is 13.</p>', ARRAY['13']),
-- ===== Nonlinear functions =====
('QD-NLF-01', 'NLF', 'easy', 'mcq', NULL,
 '<p>The function \(f\) is defined by \(f(x) = x^2 - 6x + 5\). What is the value of \(f(2)\)?</p>',
 ARRAY['-3', '3', '-11', '21'], 'A',
 '<p>\(f(2) = 2^2 - 6(2) + 5 = 4 - 12 + 5 = -3\).</p>', NULL),
('QD-NLF-02', 'NLF', 'medium', 'spr', NULL,
 '<p>The function \(h(t) = -5t^2 + 20t + 1\) models the height, in meters, of a ball \(t\) seconds after it is thrown. What is the maximum height of the ball, in meters?</p>',
 NULL, NULL,
 '<p>The vertex of a parabola \(at^2 + bt + c\) is at \(t = -\tfrac{b}{2a} = -\tfrac{20}{2(-5)} = 2\). Then \(h(2) = -20 + 40 + 1 = 21\). In Desmos, graph \(y = -5x^2 + 20x + 1\) and click the highest point.</p>', ARRAY['21']),
('QD-NLF-03', 'NLF', 'hard', 'mcq', NULL,
 '<p>A population of bacteria doubles every 3 hours. At noon there are 500 bacteria. Which function \(P\) gives the number of bacteria \(t\) hours after noon?</p>',
 ARRAY['\(P(t) = 500 \cdot 2^{3t}\)', '\(P(t) = 500 \cdot 2^{t/3}\)', '\(P(t) = 500 \cdot 3^{t/2}\)', '\(P(t) = 500 + 2^{t/3}\)'], 'B',
 '<p>The population is multiplied by 2 once every 3 hours, so after \(t\) hours it has doubled \(\tfrac{t}{3}\) times: \(P(t) = 500 \cdot 2^{t/3}\). Check: \(P(3) = 1000\). Choice A doubles three times every hour.</p>', NULL),
-- ===== Nonlinear equations and systems =====
('QD-NLEQ-01', 'NLEQ', 'easy', 'mcq', NULL,
 '<p>What are all the solutions to the equation \(x^2 - 9 = 0\)?</p>',
 ARRAY['3 only', '\(-3\) and 3', '9 only', '\(-9\) and 9'], 'B',
 '<p>\(x^2 = 9\), so \(x = 3\) or \(x = -3\). Both values make the equation true.</p>', NULL),
('QD-NLEQ-02', 'NLEQ', 'medium', 'spr', NULL,
 '<p>\(y = x^2 - 4x + 3\)<br>\(y = x - 1\)</p><p>The system of equations above has two solutions. If \((x, y)\) is the solution with \(x > 1\), what is the value of \(y\)?</p>',
 NULL, NULL,
 '<p>Set the right sides equal: \(x^2 - 4x + 3 = x - 1\), so \(x^2 - 5x + 4 = 0\) and \((x - 1)(x - 4) = 0\). With \(x > 1\), \(x = 4\) and \(y = 4 - 1 = 3\). In Desmos the parabola and the line intersect at \((1, 0)\) and \((4, 3)\).</p>', ARRAY['3']),
('QD-NLEQ-03', 'NLEQ', 'hard', 'mcq', NULL,
 '<p>What is the solution set of the equation \(\sqrt{x + 7} = x - 5\)?</p>',
 ARRAY['\(\{2\}\)', '\(\{9\}\)', '\(\{2, 9\}\)', 'There is no solution.'], 'B',
 '<p>Square both sides: \(x + 7 = x^2 - 10x + 25\), so \(x^2 - 11x + 18 = 0\) and \((x - 2)(x - 9) = 0\). Squaring can create extra solutions, so check: \(x = 9\) gives \(\sqrt{16} = 4\) ✓; \(x = 2\) gives \(\sqrt{9} = 3\), but \(2 - 5 = -3\) ✗. Only 9 works.</p>', NULL),
-- ===== Equivalent expressions =====
('QD-EQEX-01', 'EQEX', 'easy', 'mcq', NULL,
 '<p>Which expression is equivalent to \((x + 3)(x - 5)\)?</p>',
 ARRAY['\(x^2 - 15\)', '\(x^2 - 2x - 15\)', '\(x^2 + 2x - 15\)', '\(x^2 - 8x - 15\)'], 'B',
 '<p>Multiply each term: \(x^2 - 5x + 3x - 15 = x^2 - 2x - 15\).</p>', NULL),
('QD-EQEX-02', 'EQEX', 'hard', 'mcq', NULL,
 '<p>Which expression is equivalent to \(\dfrac{x^2 - 16}{x^2 + 2x - 8}\) for \(x \ne 2\) and \(x \ne -4\)?</p>',
 ARRAY['\(\dfrac{x - 4}{x - 2}\)', '\(\dfrac{x + 4}{x - 2}\)', '\(\dfrac{x - 4}{x + 2}\)', '\(\dfrac{-16}{2x - 8}\)'], 'A',
 '<p>Factor: \(x^2 - 16 = (x - 4)(x + 4)\) and \(x^2 + 2x - 8 = (x + 4)(x - 2)\). Cancel the common factor \((x + 4)\): \(\dfrac{x - 4}{x - 2}\).</p>', NULL),
-- ===== Ratios, rates, proportions, units =====
('QD-RATIO-01', 'RATIO', 'easy', 'mcq', NULL,
 '<p>A recipe uses 3 cups of flour for every 2 cups of milk. How many cups of flour are needed if 8 cups of milk are used?</p>',
 ARRAY['9', '10', '12', '16'], 'C',
 '<p>8 cups of milk is \(8 \div 2 = 4\) times the recipe, so the flour is \(3 \times 4 = 12\) cups.</p>', NULL),
('QD-RATIO-02', 'RATIO', 'medium', 'spr', NULL,
 '<p>A car travels at a constant speed of 90 kilometers per hour. How many meters does the car travel in 1 minute?</p>',
 NULL, NULL,
 '<p>\(90 \text{ km/h} = \dfrac{90}{60} = 1.5\) km per minute, and \(1.5 \text{ km} = 1500\) meters.</p>', ARRAY['1500']),
-- ===== Percentages =====
('QD-PCT-01', 'PCT', 'easy', 'mcq', NULL,
 '<p>A jacket that normally costs 20,000 tenge is on sale for 15% off. What is the sale price, in tenge?</p>',
 ARRAY['3,000', '15,000', '17,000', '18,500'], 'C',
 '<p>15% of 20,000 is 3,000. The sale price is \(20{,}000 - 3{,}000 = 17{,}000\). (Or: \(0.85 \times 20{,}000\).) Choice A is the discount, not the price.</p>', NULL),
('QD-PCT-02', 'PCT', 'hard', 'spr', NULL,
 '<p>The price of a phone increased by 20%, and then the new price decreased by 20%. The final price is what percent of the original price?</p>',
 NULL, NULL,
 '<p>Multiply the changes: \(1.20 \times 0.80 = 0.96\). The final price is 96% of the original — not 100%, because the 20% decrease is taken from a larger number.</p>', ARRAY['96']),
-- ===== One-variable data =====
('QD-DATA1-01', 'DATA1', 'easy', 'mcq', NULL,
 '<p>What is the mean of the data set 4, 7, 7, 9, 13?</p>',
 ARRAY['7', '8', '9', '9.5'], 'B',
 '<p>Sum: \(4 + 7 + 7 + 9 + 13 = 40\). There are 5 values, so the mean is \(40 \div 5 = 8\). (7 is the median and the mode.)</p>', NULL),
('QD-DATA1-02', 'DATA1', 'medium', 'spr', NULL,
 '<p>A data set of 6 numbers has a mean of 15. When a seventh number is added, the mean of the 7 numbers is 16. What is the seventh number?</p>',
 NULL, NULL,
 '<p>The sum of the 6 numbers is \(6 \times 15 = 90\). The sum of the 7 numbers is \(7 \times 16 = 112\). The new number is \(112 - 90 = 22\).</p>', ARRAY['22']),
-- ===== Two-variable data =====
('QD-DATA2-01', 'DATA2', 'medium', 'mcq', NULL,
 '<p>For a group of students, the line of best fit for a scatterplot of hours studied, \(x\), and test score, \(y\), has the equation \(y = 4.5x + 52\). Based on the line of best fit, what is the predicted test score for a student who studied for 8 hours?</p>',
 ARRAY['60.5', '84', '88', '92'], 'C',
 '<p>Substitute \(x = 8\): \(y = 4.5(8) + 52 = 36 + 52 = 88\).</p>', NULL),
('QD-DATA2-02', 'DATA2', 'hard', 'mcq', NULL,
 '<p>The number of users of a new app is modeled by \(N(t) = 1200(1.15)^t\), where \(t\) is the number of months since the app launched. Which statement is the best interpretation of 1.15 in this context?</p>',
 ARRAY['The number of users increases by 15% each month.',
       'The number of users increases by 1.15 users each month.',
       'The number of users increases by 115% each month.',
       'The app had 1.15 thousand users when it launched.'], 'A',
 '<p>In an exponential model \(a \cdot b^t\), the base \(b\) is the growth factor. A factor of \(1.15 = 1 + 0.15\) means the quantity grows by 15% per time unit. The initial value is 1,200, not 1.15.</p>', NULL),
-- ===== Probability =====
('QD-PROB-01', 'PROB', 'medium', 'mcq',
 '<table class="data-table"><caption>Students who play a school sport</caption><thead><tr><th></th><th>Plays a sport</th><th>Does not play</th><th>Total</th></tr></thead><tbody><tr><th>Grade 10</th><td>45</td><td>55</td><td>100</td></tr><tr><th>Grade 11</th><td>60</td><td>40</td><td>100</td></tr><tr><th>Total</th><td>105</td><td>95</td><td>200</td></tr></tbody></table>',
 '<p>A student is chosen at random from those who play a sport. What is the probability that the student is in grade 11?</p>',
 ARRAY['\(\dfrac{3}{5}\)', '\(\dfrac{4}{7}\)', '\(\dfrac{3}{10}\)', '\(\dfrac{12}{19}\)'], 'B',
 '<p>The condition “plays a sport” limits us to 105 students. Of those, 60 are in grade 11: \(\dfrac{60}{105} = \dfrac{4}{7}\). Choice A uses the grade 11 total (60 of 100) instead of the sport total.</p>', NULL),
('QD-PROB-02', 'PROB', 'easy', 'spr', NULL,
 '<p>A bag contains 5 red marbles, 3 blue marbles, and 2 green marbles. One marble is chosen at random. What is the probability that it is blue?</p>',
 NULL, NULL,
 '<p>There are \(5 + 3 + 2 = 10\) marbles, and 3 are blue: \(\dfrac{3}{10} = 0.3\).</p>', ARRAY['3/10', '0.3']),
-- ===== Inference from sample statistics =====
('QD-INFER-01', 'INFER', 'medium', 'mcq', NULL,
 '<p>A random sample of 400 students at a university found that 120 of them use the library every day. The university has 10,000 students. Based on the sample, which is the best estimate of the number of students at the university who use the library every day?</p>',
 ARRAY['120', '1,200', '3,000', '4,000'], 'C',
 '<p>In the sample, \(\dfrac{120}{400} = 30\%\) use the library daily. Because the sample is random, we apply the same proportion to the population: \(0.30 \times 10{,}000 = 3{,}000\).</p>', NULL),
('QD-INFER-02', 'INFER', 'hard', 'mcq', NULL,
 '<p>A poll of a random sample of a city’s voters estimated that 54% of the city’s voters support a new park proposal, with a margin of error of 3 percentage points. Which conclusion is most appropriate?</p>',
 ARRAY['Exactly 54% of the city’s voters support the proposal.',
       'It is plausible that between 51% and 57% of the city’s voters support the proposal.',
       'The proposal will receive exactly 57% of the votes.',
       'Between 3% and 54% of the city’s voters support the proposal.'], 'B',
 '<p>A margin of error describes a range of plausible values for the population: \(54\% \pm 3\%\), that is, 51% to 57%. A sample estimate is never “exact” for the whole population (A), and a poll cannot guarantee a vote result (C).</p>', NULL),
-- ===== Evaluating statistical claims =====
('QD-CLAIM-01', 'CLAIM', 'medium', 'mcq', NULL,
 '<p>Researchers randomly assigned 200 adult volunteers to drink either green tea or water every day for 3 months. At the end, the green tea group had a lower average blood pressure. Which conclusion is best supported by the study?</p>',
 ARRAY['Green tea lowers blood pressure for every person in the world.',
       'Drinking green tea likely caused lower blood pressure among adults similar to the volunteers.',
       'There is no relationship between green tea and blood pressure.',
       'Drinking water raises blood pressure.'], 'B',
 '<p>Random <i>assignment</i> to groups allows a cause-and-effect conclusion. But the participants were volunteers, not a random sample of all people, so the result applies to people similar to the volunteers — <b>B</b>, not “every person” (A).</p>', NULL),
('QD-CLAIM-02', 'CLAIM', 'hard', 'mcq', NULL,
 '<p>A researcher surveyed a random sample of 1,000 adults in one city. Adults who reported owning a dog also reported exercising more often, on average, than adults who did not own a dog. Which conclusion is most appropriate?</p>',
 ARRAY['Among adults in that city, owning a dog is associated with exercising more often.',
       'Owning a dog causes adults in that city to exercise more often.',
       'Owning a dog causes all adults everywhere to exercise more often.',
       'No conclusion can be drawn about adults in that city.'], 'A',
 '<p>The random sample lets us generalize to adults in that city, but this is an observational study — nobody was assigned to own a dog — so it shows an association, not causation. That rules out B and C. D is too strong: a random sample does support conclusions about the city’s adults.</p>', NULL),
-- ===== Area and volume =====
('QD-AREA-01', 'AREA', 'easy', 'mcq', NULL,
 '<p>A rectangle has a length of 12 centimeters and a width of 5 centimeters. What is the area of the rectangle, in square centimeters?</p>',
 ARRAY['17', '34', '60', '120'], 'C',
 '<p>Area = length × width = \(12 \times 5 = 60\). Choice B is the perimeter.</p>', NULL),
('QD-AREA-02', 'AREA', 'medium', 'spr', NULL,
 '<p>A right circular cylinder has a radius of 3 and a volume of \(72\pi\). What is the height of the cylinder?</p>',
 NULL, NULL,
 '<p>\(V = \pi r^2 h\), so \(72\pi = \pi (3)^2 h = 9\pi h\). Divide by \(9\pi\): \(h = 8\).</p>', ARRAY['8']),
-- ===== Lines, angles, and triangles =====
('QD-LAT-01', 'LAT', 'easy', 'mcq', NULL,
 '<p>Two angles are supplementary. One of the angles measures \(115^\circ\). What is the measure of the other angle?</p>',
 ARRAY['\(25^\circ\)', '\(65^\circ\)', '\(75^\circ\)', '\(245^\circ\)'], 'B',
 '<p>Supplementary angles add up to \(180^\circ\): \(180 - 115 = 65\). Choice A would be correct for complementary angles (sum \(90^\circ\)), but 115 is already larger than 90.</p>', NULL),
('QD-LAT-02', 'LAT', 'hard', 'spr',
 '<svg viewBox="0 0 220 160" width="220" height="160" role="img" aria-label="Triangle ABC with segment DE parallel to BC"><polygon points="110,15 20,145 200,145" fill="none" stroke="currentColor" stroke-width="2"></polygon><line x1="74" y1="67" x2="146" y2="67" stroke="currentColor" stroke-width="2"></line><text x="105" y="11" font-size="12">A</text><text x="8" y="154" font-size="12">B</text><text x="203" y="154" font-size="12">C</text><text x="58" y="69" font-size="12">D</text><text x="151" y="69" font-size="12">E</text></svg>',
 '<p>In the figure, \(\overline{DE}\) is parallel to \(\overline{BC}\). If \(AD = 4\), \(DB = 6\), and \(DE = 6\), what is the length of \(\overline{BC}\)?</p>',
 NULL, NULL,
 '<p>Because \(DE \parallel BC\), triangles \(ADE\) and \(ABC\) are similar. \(AB = 4 + 6 = 10\), so \(\dfrac{AD}{AB} = \dfrac{DE}{BC}\) gives \(\dfrac{4}{10} = \dfrac{6}{BC}\), and \(BC = 15\).</p>', ARRAY['15']),
-- ===== Right triangles and trigonometry =====
('QD-TRIG-01', 'TRIG', 'medium', 'mcq', NULL,
 '<p>In right triangle \(ABC\), angle \(C\) is a right angle, \(AC = 5\), and \(BC = 12\). What is the value of \(\sin A\)?</p>',
 ARRAY['\(\dfrac{5}{13}\)', '\(\dfrac{12}{13}\)', '\(\dfrac{5}{12}\)', '\(\dfrac{12}{5}\)'], 'B',
 '<p>The hypotenuse is \(AB = \sqrt{5^2 + 12^2} = 13\). The side opposite angle \(A\) is \(BC = 12\), so \(\sin A = \dfrac{12}{13}\).</p>', NULL),
('QD-TRIG-02', 'TRIG', 'hard', 'spr', NULL,
 '<p>In a right triangle, the two acute angles measure \(x^\circ\) and \((2x - 30)^\circ\). What is the value of \(x\)?</p>',
 NULL, NULL,
 '<p>The acute angles of a right triangle add up to \(90^\circ\): \(x + 2x - 30 = 90\), so \(3x = 120\) and \(x = 40\). (Equivalently, \(\sin x^\circ = \cos(2x - 30)^\circ\) because the angles are complementary.)</p>', ARRAY['40']),
-- ===== Circles =====
('QD-CIRC-01', 'CIRC', 'medium', 'mcq', NULL,
 '<p>A circle in the \(xy\)-plane has the equation \((x - 2)^2 + (y + 3)^2 = 49\). What is the radius of the circle?</p>',
 ARRAY['7', '49', '3', '2'], 'A',
 '<p>The standard form is \((x - h)^2 + (y - k)^2 = r^2\). Here \(r^2 = 49\), so \(r = 7\). The center is \((2, -3)\).</p>', NULL),
('QD-CIRC-02', 'CIRC', 'hard', 'spr', NULL,
 '<p>A circle in the \(xy\)-plane has the equation \(x^2 + y^2 - 6x + 8y = 11\). What is the radius of the circle?</p>',
 NULL, NULL,
 '<p>Complete the square: \((x^2 - 6x + 9) + (y^2 + 8y + 16) = 11 + 9 + 16\), so \((x - 3)^2 + (y + 4)^2 = 36\). The radius is \(\sqrt{36} = 6\).</p>', ARRAY['6'])
),
inserted AS (
    INSERT INTO questions (external_id, skill_id, difficulty, qtype, stimulus_html, stem_html,
                           explanation_html, spr_answers, source)
    SELECT d.external_id, s.id, d.difficulty::difficulty_level, d.qtype::question_type,
           d.stimulus, d.stem, d.explanation, d.spr::text[], 'original'
      FROM data d
      JOIN skills s ON s.code = d.skill_code
     ORDER BY s.sort_order, d.external_id
    RETURNING id, external_id
)
INSERT INTO answer_choices (question_id, label, content_html, is_correct)
SELECT i.id, chr(64 + c.n::integer), c.content, chr(64 + c.n::integer) = d.correct
  FROM inserted i
  JOIN data d ON d.external_id = i.external_id
 CROSS JOIN LATERAL unnest(d.choices) WITH ORDINALITY AS c(content, n);

-- ---------------------------------------------------------------------
-- 4. Мини-тест «Qadam Diagnostic»: 2 раздела × (модуль 1 + два
-- варианта модуля 2) по 6 вопросов. Весь адаптивный сценарий
-- проходится примерно за 15 минут; перерыв можно пропустить.
-- ---------------------------------------------------------------------
INSERT INTO mock_tests (title, slug, description, break_sec, is_published)
VALUES ('Qadam Diagnostic', 'qadam-diagnostic',
        'A short adaptive diagnostic: 6 questions per module, the same structure as the Digital SAT (R&W module 1 → adaptive module 2 → break → Math module 1 → adaptive module 2). Scores are approximate.',
        600, true);

INSERT INTO mock_test_modules (mock_test_id, section_id, module_no, variant, time_limit_sec)
SELECT t.id, s.id, v.module_no, v.variant::module_variant, v.time_limit_sec
  FROM mock_tests t
 CROSS JOIN (VALUES ('RW',   1, 'standard', 420), ('RW',   2, 'easier', 420), ('RW',   2, 'harder', 420),
                    ('MATH', 1, 'standard', 540), ('MATH', 2, 'easier', 540), ('MATH', 2, 'harder', 540)
            ) AS v(section_code, module_no, variant, time_limit_sec)
  JOIN sections s ON s.code = v.section_code
 WHERE t.slug = 'qadam-diagnostic'
 ORDER BY s.sort_order, v.module_no, v.variant;

INSERT INTO mock_test_module_questions (module_id, position, question_id)
SELECT m.id, v.position, q.id
  FROM (VALUES
        -- R&W модуль 1 (standard): 2 easy, 2 medium, 2 hard
        ('RW', 1, 'standard', 1, 'QD-CID-01'), ('RW', 1, 'standard', 2, 'QD-WIC-02'),
        ('RW', 1, 'standard', 3, 'QD-INF-02'), ('RW', 1, 'standard', 4, 'QD-TRA-02'),
        ('RW', 1, 'standard', 5, 'QD-BOU-01'), ('RW', 1, 'standard', 6, 'QD-FSS-04'),
        -- R&W модуль 2 (easier): в основном лёгкие
        ('RW', 2, 'easier', 1, 'QD-WIC-01'), ('RW', 2, 'easier', 2, 'QD-TSP-01'),
        ('RW', 2, 'easier', 3, 'QD-COE-01'), ('RW', 2, 'easier', 4, 'QD-SYN-02'),
        ('RW', 2, 'easier', 5, 'QD-TRA-01'), ('RW', 2, 'easier', 6, 'QD-FSS-01'),
        -- R&W модуль 2 (harder): в основном сложные
        ('RW', 2, 'harder', 1, 'QD-WIC-04'), ('RW', 2, 'harder', 2, 'QD-TSP-02'),
        ('RW', 2, 'harder', 3, 'QD-CTC-02'), ('RW', 2, 'harder', 4, 'QD-COE-02'),
        ('RW', 2, 'harder', 5, 'QD-SYN-01'), ('RW', 2, 'harder', 6, 'QD-BOU-04'),
        -- Math модуль 1 (standard)
        ('MATH', 1, 'standard', 1, 'QD-LIN1-01'), ('MATH', 1, 'standard', 2, 'QD-PCT-01'),
        ('MATH', 1, 'standard', 3, 'QD-LINF-02'), ('MATH', 1, 'standard', 4, 'QD-NLF-02'),
        ('MATH', 1, 'standard', 5, 'QD-SYS-03'),  ('MATH', 1, 'standard', 6, 'QD-CIRC-02'),
        -- Math модуль 2 (easier)
        ('MATH', 2, 'easier', 1, 'QD-RATIO-01'), ('MATH', 2, 'easier', 2, 'QD-LIN1-02'),
        ('MATH', 2, 'easier', 3, 'QD-DATA1-01'), ('MATH', 2, 'easier', 4, 'QD-AREA-01'),
        ('MATH', 2, 'easier', 5, 'QD-PROB-01'),  ('MATH', 2, 'easier', 6, 'QD-CIRC-01'),
        -- Math модуль 2 (harder)
        ('MATH', 2, 'harder', 1, 'QD-EQEX-02'), ('MATH', 2, 'harder', 2, 'QD-PCT-02'),
        ('MATH', 2, 'harder', 3, 'QD-NLEQ-03'), ('MATH', 2, 'harder', 4, 'QD-LAT-02'),
        ('MATH', 2, 'harder', 5, 'QD-INFER-02'), ('MATH', 2, 'harder', 6, 'QD-TRIG-01')
       ) AS v(section_code, module_no, variant, position, external_id)
  JOIN sections s           ON s.code = v.section_code
  JOIN mock_tests t         ON t.slug = 'qadam-diagnostic'
  JOIN mock_test_modules m  ON m.mock_test_id = t.id AND m.section_id = s.id
                           AND m.module_no = v.module_no AND m.variant = v.variant::module_variant
  JOIN questions q          ON q.external_id = v.external_id;

-- ---------------------------------------------------------------------
-- 5. Словарь: 6 списков × 25 слов. Казахские переводы — черновые,
-- требуют проверки носителем языка (см. docs/decisions.md).
-- ---------------------------------------------------------------------
INSERT INTO vocab_lists (title, slug, description, level, sort_order) VALUES
    ('Essential Academic Verbs', 'academic-verbs',      'Verbs that authors use to make, support and attack claims — they appear in almost every R&W passage and answer choice.', 2, 1),
    ('Tone and Attitude',        'tone-and-attitude',   'Adjectives that describe how an author or character feels. Essential for purpose and tone questions.', 3, 2),
    ('Science and Research',     'science-and-research','The language of studies, experiments and evidence used in science passages.', 3, 3),
    ('Society and History',      'society-and-history', 'Words for history and social-science passages: power, change, economy and community.', 3, 4),
    ('Ideas and Arguments',      'ideas-and-arguments', 'Words that describe the quality of an argument or a text: clear, vague, strong, weak.', 4, 5),
    ('Advanced SAT Words',       'advanced-words',      'Less common, high-level words that separate a 700+ reader from the rest.', 5, 6);

WITH data (list_slug, word, pos, definition_en, ru, kk, example, synonyms) AS (
VALUES
-- ===== Essential Academic Verbs =====
('academic-verbs', 'advocate', 'verb', 'to publicly support or recommend a cause or policy', 'выступать за, отстаивать', 'жақтау, қолдау көрсету', 'The report advocates stricter limits on water use in agriculture.', ARRAY['support', 'champion', 'promote']),
('academic-verbs', 'assert', 'verb', 'to state something confidently as true', 'утверждать', 'батыл мәлімдеу', 'The author asserts that the policy failed because it ignored local conditions.', ARRAY['claim', 'declare', 'maintain']),
('academic-verbs', 'assess', 'verb', 'to evaluate or judge the quality, value or importance of something', 'оценивать', 'бағалау', 'Engineers assessed the damage to the bridge after the flood.', ARRAY['evaluate', 'gauge', 'appraise']),
('academic-verbs', 'attribute', 'verb', 'to say that something is caused by or belongs to someone or something', 'приписывать, объяснять (чем-то)', '(бір нәрсеге) жатқызу, себебін көрсету', 'Scientists attribute part of the decline in bees to pesticide use.', ARRAY['ascribe', 'credit', 'assign']),
('academic-verbs', 'bolster', 'verb', 'to support or strengthen an idea, argument or feeling', 'укреплять, подкреплять', 'нығайту, күшейту', 'New data from the second survey bolstered the team’s argument.', ARRAY['reinforce', 'strengthen', 'support']),
('academic-verbs', 'challenge', 'verb', 'to question whether something is true, correct or fair', 'оспаривать, ставить под сомнение', 'күмән келтіру, дау айту', 'The second study challenges the idea that birds learn songs only from their parents.', ARRAY['dispute', 'question', 'contest']),
('academic-verbs', 'clarify', 'verb', 'to make something clearer or easier to understand', 'прояснять, уточнять', 'түсіндіру, нақтылау', 'The final paragraph clarifies what the author means by “progress.”', ARRAY['explain', 'illuminate', 'elucidate']),
('academic-verbs', 'concede', 'verb', 'to admit, often unwillingly, that something is true', 'признавать, уступать', '(амалсыз) мойындау', 'The critic concedes that the film is beautifully shot but argues that its story is weak.', ARRAY['admit', 'acknowledge', 'grant']),
('academic-verbs', 'contend', 'verb', 'to argue or claim that something is true', 'утверждать, настаивать', 'тұжырымдау, дәлелдеуге тырысу', 'Some historians contend that the treaty was signed too quickly.', ARRAY['argue', 'maintain', 'hold']),
('academic-verbs', 'convey', 'verb', 'to communicate an idea, feeling or impression', 'передавать, выражать', 'жеткізу, білдіру', 'The poet uses short lines to convey a sense of urgency.', ARRAY['communicate', 'express', 'transmit']),
('academic-verbs', 'corroborate', 'verb', 'to confirm or support a statement or finding with new evidence', 'подтверждать', 'растау', 'Satellite images corroborated the villagers’ reports of a shrinking lake.', ARRAY['confirm', 'verify', 'substantiate']),
('academic-verbs', 'deduce', 'verb', 'to reach a conclusion by reasoning from evidence', 'делать вывод, выводить', 'қорытынды шығару', 'From the shape of its teeth, researchers deduced that the animal ate plants.', ARRAY['infer', 'conclude', 'reason']),
('academic-verbs', 'depict', 'verb', 'to represent or show something in words or pictures', 'изображать, описывать', 'бейнелеу, суреттеу', 'The novel depicts life in a small mining town in the 1930s.', ARRAY['portray', 'represent', 'illustrate']),
('academic-verbs', 'discern', 'verb', 'to notice or recognize something that is not obvious', 'различать, распознавать', 'аңғару, айыра білу', 'It was hard to discern any pattern in the early results.', ARRAY['perceive', 'detect', 'distinguish']),
('academic-verbs', 'dismiss', 'verb', 'to decide that an idea is not worth considering', 'отвергать, отмахиваться', 'елемеу, жоққа шығару', 'At first, many scientists dismissed the theory as unrealistic.', ARRAY['reject', 'disregard', 'discount']),
('academic-verbs', 'emphasize', 'verb', 'to give special importance or attention to something', 'подчёркивать', 'ерекше мән беру, атап көрсету', 'The speaker emphasized the need for clean drinking water.', ARRAY['stress', 'highlight', 'underscore']),
('academic-verbs', 'endorse', 'verb', 'to publicly approve of or support someone or something', 'одобрять, поддерживать', 'мақұлдау, қолдау', 'Several medical associations endorsed the new guidelines.', ARRAY['approve', 'back', 'sanction']),
('academic-verbs', 'evoke', 'verb', 'to bring a feeling, memory or image to mind', 'вызывать (чувство, образ)', '(сезім, бейне) тудыру, еске түсіру', 'The smell of fresh bread evoked memories of her grandmother’s kitchen.', ARRAY['summon', 'elicit', 'call up']),
('academic-verbs', 'exemplify', 'verb', 'to be a typical example of something', 'служить примером', 'үлгі болу, мысал бола алу', 'The bridge exemplifies the engineer’s simple, practical style.', ARRAY['typify', 'represent', 'embody']),
('academic-verbs', 'illustrate', 'verb', 'to explain or make something clear by using examples', 'иллюстрировать, пояснять примером', 'мысалмен түсіндіру', 'The author illustrates her point with a story about her first job.', ARRAY['demonstrate', 'show', 'exemplify']),
('academic-verbs', 'imply', 'verb', 'to suggest something without saying it directly', 'подразумевать, намекать', 'меңзеу, астарлап айту', 'The narrator’s silence implies that she disagrees.', ARRAY['suggest', 'hint', 'insinuate']),
('academic-verbs', 'infer', 'verb', 'to form a conclusion from evidence rather than from direct statements', 'делать вывод', 'ой түю, тұжырым жасау', 'From the empty shelves, we can infer that the store had been closed for months.', ARRAY['deduce', 'conclude', 'gather']),
('academic-verbs', 'refute', 'verb', 'to prove that a statement or theory is wrong', 'опровергать', 'теріске шығару', 'The new fossil refuted the claim that the species never lived in Asia.', ARRAY['disprove', 'rebut', 'debunk']),
('academic-verbs', 'speculate', 'verb', 'to form ideas or theories without firm evidence', 'строить предположения', 'болжам жасау, жорамалдау', 'Researchers can only speculate about why the city was abandoned.', ARRAY['conjecture', 'hypothesize', 'guess']),
('academic-verbs', 'undermine', 'verb', 'to weaken something gradually or indirectly', 'подрывать', 'әлсірету, іргесін шайқалту', 'Errors in the data undermine the study’s main conclusion.', ARRAY['weaken', 'erode', 'sabotage']),
-- ===== Tone and Attitude =====
('tone-and-attitude', 'ambivalent', 'adjective', 'having mixed or contradictory feelings about something', 'двойственный, испытывающий противоречивые чувства', 'екіұшты, қарама-қайшы сезімдегі', 'She felt ambivalent about leaving her hometown for university.', ARRAY['conflicted', 'uncertain', 'torn']),
('tone-and-attitude', 'apathetic', 'adjective', 'showing little interest, enthusiasm or concern', 'апатичный, безразличный', 'енжар, немқұрайлы', 'Voters seemed apathetic, and only a third of them went to the polls.', ARRAY['indifferent', 'unconcerned', 'passive']),
('tone-and-attitude', 'candid', 'adjective', 'truthful and straightforward; frank', 'откровенный, прямой', 'ашық, шыншыл', 'In a candid interview, the coach admitted the team had made mistakes.', ARRAY['frank', 'honest', 'direct']),
('tone-and-attitude', 'contemptuous', 'adjective', 'showing that you think someone or something is worthless', 'презрительный', 'менсінбейтін, жек көрушілік білдіретін', 'He gave a contemptuous laugh when his rival’s plan was mentioned.', ARRAY['scornful', 'disdainful', 'derisive']),
('tone-and-attitude', 'cynical', 'adjective', 'believing that people act only out of self-interest; distrustful', 'циничный', 'ешкімге сенбейтін, кекесінді', 'Years of broken promises had made the villagers cynical about politicians.', ARRAY['distrustful', 'skeptical', 'jaded']),
('tone-and-attitude', 'earnest', 'adjective', 'serious and sincere', 'серьёзный, искренний', 'шынайы, байыпты', 'The student made an earnest effort to understand both sides of the debate.', ARRAY['sincere', 'serious', 'heartfelt']),
('tone-and-attitude', 'flippant', 'adjective', 'not showing a serious or respectful attitude', 'легкомысленный, несерьёзный', 'жеңілтек, салғырт', 'His flippant reply annoyed the teacher, who had asked a serious question.', ARRAY['glib', 'frivolous', 'offhand']),
('tone-and-attitude', 'indignant', 'adjective', 'angry because of something that seems unfair', 'возмущённый, негодующий', '(әділетсіздікке) ашынған, наразы', 'The residents were indignant when the park was sold to developers.', ARRAY['outraged', 'resentful', 'aggrieved']),
('tone-and-attitude', 'ironic', 'adjective', 'meaning the opposite of what is said, or happening in the opposite way to what is expected', 'иронический', 'кекесінді, ирониялық', 'It is ironic that the fire station burned down.', ARRAY['sarcastic', 'wry', 'paradoxical']),
('tone-and-attitude', 'jubilant', 'adjective', 'feeling or expressing great joy and triumph', 'ликующий', 'шаттанған, қуанышқа бөленген', 'Jubilant fans filled the streets after the final match.', ARRAY['joyful', 'elated', 'triumphant']),
('tone-and-attitude', 'melancholy', 'adjective', 'sad and thoughtful, often for no clear reason', 'меланхоличный, грустный', 'мұңды, қамыққан', 'The song has a melancholy melody that suits the autumn evening.', ARRAY['sorrowful', 'gloomy', 'mournful']),
('tone-and-attitude', 'nostalgic', 'adjective', 'longing for a happy time in the past', 'ностальгический, тоскующий по прошлому', 'өткенді аңсаған, сағынышты', 'Old photographs made him nostalgic for his childhood summers in the aul.', ARRAY['wistful', 'sentimental', 'longing']),
('tone-and-attitude', 'objective', 'adjective', 'based on facts rather than personal feelings', 'объективный, беспристрастный', 'объективті, бейтарап', 'A good news report gives an objective account of events.', ARRAY['impartial', 'neutral', 'unbiased']),
('tone-and-attitude', 'optimistic', 'adjective', 'hopeful and confident about the future', 'оптимистичный', 'үмітті, оптимистік', 'The scientists are optimistic that the vaccine will be ready next year.', ARRAY['hopeful', 'positive', 'upbeat']),
('tone-and-attitude', 'pensive', 'adjective', 'engaged in deep or serious thought', 'задумчивый', 'ойлы, ойға шомған', 'She stood at the window in a pensive mood, watching the rain.', ARRAY['thoughtful', 'reflective', 'contemplative']),
('tone-and-attitude', 'reverent', 'adjective', 'feeling or showing deep respect', 'благоговейный, почтительный', 'ізетті, құрметпен қарайтын', 'Visitors spoke in reverent whispers inside the ancient mausoleum.', ARRAY['respectful', 'admiring', 'devout']),
('tone-and-attitude', 'sardonic', 'adjective', 'mocking in a grim or bitter way', 'сардонический, язвительный', 'мысқылды, ащы кекесінді', 'He answered every question with a sardonic smile.', ARRAY['mocking', 'sarcastic', 'sneering']),
('tone-and-attitude', 'scathing', 'adjective', 'severely critical', 'резкий, уничтожающий (о критике)', 'аяусыз сынайтын', 'The magazine published a scathing review of the new restaurant.', ARRAY['harsh', 'withering', 'caustic']),
('tone-and-attitude', 'skeptical', 'adjective', 'doubting that something is true or useful', 'скептический', 'күмәнмен қарайтын', 'Many doctors remained skeptical of the new treatment.', ARRAY['doubtful', 'questioning', 'dubious']),
('tone-and-attitude', 'solemn', 'adjective', 'formal, serious and dignified', 'торжественный, серьёзный', 'салтанатты, байсалды', 'The ceremony began with a solemn moment of silence.', ARRAY['serious', 'grave', 'dignified']),
('tone-and-attitude', 'sympathetic', 'adjective', 'feeling or showing concern for someone else’s problems', 'сочувствующий', 'жанашыр, түсіністікпен қарайтын', 'The author is sympathetic toward the farmers who lost their land.', ARRAY['compassionate', 'understanding', 'caring']),
('tone-and-attitude', 'whimsical', 'adjective', 'playfully unusual or fanciful', 'причудливый, затейливый', 'қиялға бай, ерекше қызық', 'The children’s book has whimsical drawings of flying teapots.', ARRAY['fanciful', 'playful', 'quirky']),
('tone-and-attitude', 'wistful', 'adjective', 'having a gentle, sad feeling of longing', 'тоскливый, задумчиво-грустный', 'мұңлы сағынышты', 'He gave a wistful look at the train that had just left.', ARRAY['yearning', 'longing', 'melancholy']),
('tone-and-attitude', 'wry', 'adjective', 'using dry, slightly mocking humor', 'ироничный, с усмешкой', 'жымиыспен әзілдейтін', 'With a wry smile, she said the broken car was “very reliable.”', ARRAY['dry', 'ironic', 'droll']),
('tone-and-attitude', 'zealous', 'adjective', 'showing great energy and enthusiasm for a cause', 'ревностный, рьяный', 'жалынды, аса ынталы', 'The zealous volunteers planted two thousand trees in one weekend.', ARRAY['passionate', 'fervent', 'devoted']),
-- ===== Science and Research =====
('science-and-research', 'anomaly', 'noun', 'something that differs from what is normal or expected', 'аномалия, отклонение', 'ауытқу, аномалия', 'The unusually warm January was an anomaly in the long-term record.', ARRAY['irregularity', 'deviation', 'oddity']),
('science-and-research', 'catalyst', 'noun', 'something that causes or speeds up an important change', 'катализатор', 'катализатор, түрткі', 'The invention of the printing press was a catalyst for the spread of literacy.', ARRAY['stimulus', 'trigger', 'spark']),
('science-and-research', 'coherent', 'adjective', 'logical, clear and consistent', 'связный, последовательный', 'жүйелі, қисынды', 'The essay presents a coherent argument from start to finish.', ARRAY['logical', 'consistent', 'clear']),
('science-and-research', 'compelling', 'adjective', 'strongly convincing; demanding attention', 'убедительный', 'нанымды, сендіретін', 'The fossil record provides compelling evidence for the theory.', ARRAY['convincing', 'persuasive', 'forceful']),
('science-and-research', 'comprehensive', 'adjective', 'including all or nearly all parts or aspects', 'всесторонний, исчерпывающий', 'жан-жақты, толық', 'The agency published a comprehensive study of air quality in the region.', ARRAY['thorough', 'complete', 'exhaustive']),
('science-and-research', 'conventional', 'adjective', 'based on what is generally done or believed', 'традиционный, общепринятый', 'дәстүрлі, жалпыға қабылданған', 'Conventional wisdom held that the disease could not be cured.', ARRAY['traditional', 'standard', 'customary']),
('science-and-research', 'empirical', 'adjective', 'based on observation or experiment rather than theory', 'эмпирический, опытный', 'тәжірибеге негізделген, эмпирикалық', 'The researchers collected empirical data from two hundred farms.', ARRAY['observed', 'experimental', 'factual']),
('science-and-research', 'feasible', 'adjective', 'possible to do or achieve', 'осуществимый', 'жүзеге асыруға болатын', 'Engineers concluded that a tunnel under the river was not feasible.', ARRAY['practicable', 'achievable', 'viable']),
('science-and-research', 'hypothesis', 'noun', 'a proposed explanation that can be tested by further investigation', 'гипотеза', 'болжам, гипотеза', 'The experiment was designed to test the hypothesis that light affects plant growth.', ARRAY['theory', 'proposition', 'premise']),
('science-and-research', 'inconclusive', 'adjective', 'not leading to a firm conclusion', 'неубедительный, не дающий окончательного ответа', 'түпкілікті қорытынды бермейтін', 'The results of the first trial were inconclusive, so a larger study was planned.', ARRAY['indefinite', 'unsettled', 'ambiguous']),
('science-and-research', 'inherent', 'adjective', 'existing as a natural and permanent part of something', 'присущий, неотъемлемый', 'тән, ажырамас', 'Some risk is inherent in any scientific expedition.', ARRAY['intrinsic', 'built-in', 'innate']),
('science-and-research', 'meticulous', 'adjective', 'showing great attention to detail; very careful', 'скрупулёзный, тщательный', 'мұқият, ұқыпты', 'Her meticulous notes made it easy to repeat the experiment.', ARRAY['careful', 'precise', 'thorough']),
('science-and-research', 'negligible', 'adjective', 'so small that it is not important', 'незначительный, ничтожный', 'елеусіз, болмашы', 'The new filter caused a negligible change in water pressure.', ARRAY['insignificant', 'trivial', 'minor']),
('science-and-research', 'novel', 'adjective', 'new and original, unlike anything before', 'новый, оригинальный', 'жаңа, тың', 'The team developed a novel method for recycling plastic.', ARRAY['new', 'original', 'innovative']),
('science-and-research', 'phenomenon', 'noun', 'a fact or event that can be observed', 'явление, феномен', 'құбылыс', 'The northern lights are a natural phenomenon caused by solar particles.', ARRAY['occurrence', 'event', 'happening']),
('science-and-research', 'plausible', 'adjective', 'seeming reasonable or probable', 'правдоподобный', 'шындыққа жанасатын, ықтимал', 'Both explanations are plausible, but only one fits all the data.', ARRAY['credible', 'believable', 'reasonable']),
('science-and-research', 'preliminary', 'adjective', 'coming before the main part; initial', 'предварительный', 'алдын ала, бастапқы', 'Preliminary results suggest that the drug is safe.', ARRAY['initial', 'introductory', 'early']),
('science-and-research', 'prevalent', 'adjective', 'widespread in a particular area or at a particular time', 'распространённый, преобладающий', 'кең таралған', 'The disease was most prevalent in crowded cities.', ARRAY['widespread', 'common', 'pervasive']),
('science-and-research', 'rigorous', 'adjective', 'extremely thorough, careful and strict', 'строгий, тщательный', 'қатаң әрі мұқият', 'Every new medicine must pass rigorous testing before it is sold.', ARRAY['strict', 'thorough', 'exacting']),
('science-and-research', 'robust', 'adjective', 'strong; (of results) reliable under different conditions', 'надёжный, устойчивый', 'берік, сенімді', 'The finding proved robust when the study was repeated in three countries.', ARRAY['sturdy', 'strong', 'reliable']),
('science-and-research', 'substantiate', 'verb', 'to provide evidence that a claim is true', 'обосновывать, подтверждать', 'негіздеу, дәлелдеу', 'The journalist could not substantiate the rumor.', ARRAY['support', 'prove', 'validate']),
('science-and-research', 'tentative', 'adjective', 'not certain or fixed; done as a trial', 'предварительный, неуверенный', 'болжамды, түпкілікті емес', 'The scientists reached a tentative conclusion and asked for more data.', ARRAY['provisional', 'uncertain', 'hesitant']),
('science-and-research', 'uniform', 'adjective', 'the same in all cases or at all times', 'однородный, единообразный', 'біркелкі', 'The samples were heated to a uniform temperature of 50 degrees.', ARRAY['consistent', 'constant', 'even']),
('science-and-research', 'variable', 'noun', 'a factor that can change in an experiment or situation', 'переменная', 'айнымалы', 'Temperature was the only variable the researchers changed.', ARRAY['factor', 'element', 'parameter']),
('science-and-research', 'viable', 'adjective', 'capable of working successfully', 'жизнеспособный, осуществимый', 'өміршең, тиімді', 'Solar power is now a viable option for many remote villages.', ARRAY['workable', 'feasible', 'practical']),
-- ===== Society and History =====
('society-and-history', 'affluent', 'adjective', 'having a lot of money; wealthy', 'состоятельный, зажиточный', 'ауқатты, дәулетті', 'The museum was funded by donations from affluent merchants.', ARRAY['wealthy', 'prosperous', 'rich']),
('society-and-history', 'autonomy', 'noun', 'the right or ability to govern or make decisions for oneself', 'автономия, самостоятельность', 'дербестік, өзін-өзі басқару', 'The region was granted greater autonomy over its schools.', ARRAY['independence', 'self-rule', 'freedom']),
('society-and-history', 'bureaucracy', 'noun', 'a system of government or management with many officials and complicated rules', 'бюрократия', 'бюрократия, төрешілдік', 'Opening a small business required months of dealing with bureaucracy.', ARRAY['administration', 'officialdom', 'red tape']),
('society-and-history', 'coalition', 'noun', 'a group of people, parties or countries that join together for a common purpose', 'коалиция, союз', 'коалиция, одақ', 'A coalition of farmers and scientists campaigned to save the river.', ARRAY['alliance', 'union', 'partnership']),
('society-and-history', 'consensus', 'noun', 'general agreement among a group', 'консенсус, общее согласие', 'ортақ келісім, бірауызды пікір', 'There is a broad scientific consensus that the climate is warming.', ARRAY['agreement', 'accord', 'unanimity']),
('society-and-history', 'discourse', 'noun', 'serious discussion or debate on a topic, in speech or writing', 'дискурс, обсуждение', 'пікірталас, сөз', 'Social media has changed the nature of political discourse.', ARRAY['discussion', 'dialogue', 'debate']),
('society-and-history', 'egalitarian', 'adjective', 'believing that all people are equal and deserve equal rights', 'эгалитарный, уравнительный', 'теңдікті жақтайтын', 'The founders hoped to build an egalitarian society with no nobility.', ARRAY['equal', 'democratic', 'fair']),
('society-and-history', 'emancipation', 'noun', 'the act of setting someone free from legal, social or political restrictions', 'освобождение, эмансипация', 'азат ету, бостандық беру', 'The emancipation of the serfs changed rural life across the empire.', ARRAY['liberation', 'freeing', 'release']),
('society-and-history', 'entrenched', 'adjective', 'firmly established and difficult to change', 'укоренившийся', 'тамыр жайған, орнығып қалған', 'Entrenched habits are hard to change, even when people know the risks.', ARRAY['ingrained', 'rooted', 'established']),
('society-and-history', 'hierarchy', 'noun', 'a system in which people or things are ranked one above another', 'иерархия', 'иерархия, сатылы жүйе', 'The army has a strict hierarchy of ranks.', ARRAY['ranking', 'order', 'pecking order']),
('society-and-history', 'ideology', 'noun', 'a system of ideas and beliefs, especially about politics or society', 'идеология', 'идеология, көзқарастар жүйесі', 'The two parties were divided more by ideology than by policy.', ARRAY['doctrine', 'creed', 'belief system']),
('society-and-history', 'impartial', 'adjective', 'treating all sides fairly and equally', 'беспристрастный', 'әділ, бейтарап', 'Judges must remain impartial throughout a trial.', ARRAY['unbiased', 'neutral', 'fair']),
('society-and-history', 'incentive', 'noun', 'something that encourages a person to do something', 'стимул', 'ынталандыру, түрткі', 'Lower taxes were offered as an incentive to build factories in the region.', ARRAY['motivation', 'inducement', 'encouragement']),
('society-and-history', 'influx', 'noun', 'the arrival of a large number of people or things', 'приток, наплыв', 'көптеп ағылып келу', 'The city struggled to house the sudden influx of workers.', ARRAY['inflow', 'arrival', 'rush']),
('society-and-history', 'marginalize', 'verb', 'to treat a person or group as unimportant or powerless', 'маргинализировать, оттеснять на обочину', 'шетке ығыстыру', 'The law marginalized small farmers by favoring large companies.', ARRAY['sideline', 'exclude', 'isolate']),
('society-and-history', 'migration', 'noun', 'movement of people or animals from one place to another', 'миграция, переселение', 'көші-қон, қоныс аудару', 'The migration of birds across the steppe begins in early spring.', ARRAY['relocation', 'movement', 'resettlement']),
('society-and-history', 'nomadic', 'adjective', 'moving from place to place instead of living in one location', 'кочевой', 'көшпелі', 'Nomadic herders moved their animals between summer and winter pastures.', ARRAY['wandering', 'migratory', 'roving']),
('society-and-history', 'oppression', 'noun', 'long-lasting cruel or unjust treatment or control', 'угнетение', 'езгі, қанау', 'The poem speaks against oppression and for human dignity.', ARRAY['persecution', 'tyranny', 'subjugation']),
('society-and-history', 'pragmatic', 'adjective', 'dealing with problems in a practical, realistic way', 'прагматичный', 'прагматикалық, іскер', 'The mayor took a pragmatic approach and fixed the cheapest problems first.', ARRAY['practical', 'realistic', 'sensible']),
('society-and-history', 'precedent', 'noun', 'an earlier event or decision used as an example for later ones', 'прецедент', 'прецедент, бұрынғы үлгі', 'The court’s ruling set a precedent for similar cases.', ARRAY['example', 'model', 'standard']),
('society-and-history', 'prosperity', 'noun', 'the state of being successful, especially financially', 'процветание', 'өркендеу, гүлдену', 'Trade along the river brought prosperity to the town.', ARRAY['wealth', 'success', 'affluence']),
('society-and-history', 'reform', 'noun', 'a change made to improve a system or organization', 'реформа', 'реформа, түрлендіру', 'The education reform added two hours of science per week.', ARRAY['improvement', 'change', 'amendment']),
('society-and-history', 'resilient', 'adjective', 'able to recover quickly from difficulties', 'стойкий, жизнестойкий', 'төзімді, тез қалпына келетін', 'The resilient community rebuilt the school within a year of the earthquake.', ARRAY['tough', 'adaptable', 'hardy']),
('society-and-history', 'sovereign', 'adjective', 'having supreme power; fully independent', 'суверенный', 'егемен', 'Kazakhstan became a sovereign state in 1991.', ARRAY['independent', 'autonomous', 'self-governing']),
('society-and-history', 'unprecedented', 'adjective', 'never done, known or experienced before', 'беспрецедентный', 'бұрын-соңды болмаған', 'The city grew at an unprecedented rate during the 1950s.', ARRAY['unparalleled', 'extraordinary', 'unheard-of']),
-- ===== Ideas and Arguments =====
('ideas-and-arguments', 'abstract', 'adjective', 'existing as an idea rather than having a physical form', 'абстрактный', 'дерексіз, абстрактілі', 'Justice is an abstract concept, but its effects are very real.', ARRAY['theoretical', 'conceptual', 'intangible']),
('ideas-and-arguments', 'ambiguous', 'adjective', 'having more than one possible meaning', 'двусмысленный, неоднозначный', 'көп мағыналы, екіұшты', 'The ending of the story is ambiguous: we never learn whether he returns.', ARRAY['unclear', 'vague', 'equivocal']),
('ideas-and-arguments', 'arbitrary', 'adjective', 'based on random choice or personal whim rather than reason', 'произвольный', 'себепсіз, ерікті түрде таңдалған', 'The rule seemed arbitrary, since no one could explain its purpose.', ARRAY['random', 'unreasoned', 'capricious']),
('ideas-and-arguments', 'concise', 'adjective', 'giving a lot of information clearly in few words', 'краткий, сжатый', 'қысқа әрі нұсқа', 'Write a concise summary of no more than fifty words.', ARRAY['brief', 'succinct', 'compact']),
('ideas-and-arguments', 'contradictory', 'adjective', 'containing ideas that are opposed to each other', 'противоречивый', 'қайшылықты', 'The witness gave two contradictory accounts of the accident.', ARRAY['conflicting', 'inconsistent', 'opposing']),
('ideas-and-arguments', 'convoluted', 'adjective', 'extremely complex and difficult to follow', 'запутанный', 'шатасқан, тым күрделі', 'The instructions were so convoluted that nobody could assemble the shelf.', ARRAY['complicated', 'tangled', 'intricate']),
('ideas-and-arguments', 'credible', 'adjective', 'able to be believed; trustworthy', 'заслуживающий доверия', 'сенімді, сенуге болатын', 'The article cites only credible sources such as peer-reviewed journals.', ARRAY['believable', 'plausible', 'reliable']),
('ideas-and-arguments', 'dubious', 'adjective', 'probably not true or not honest; doubtful', 'сомнительный', 'күмәнді', 'The advertisement made dubious claims about curing every illness.', ARRAY['doubtful', 'questionable', 'suspicious']),
('ideas-and-arguments', 'elusive', 'adjective', 'difficult to find, catch or understand', 'неуловимый, ускользающий', 'қолға түспейтін, түсінуі қиын', 'A cure for the common cold has remained elusive.', ARRAY['evasive', 'slippery', 'hard to pin down']),
('ideas-and-arguments', 'explicit', 'adjective', 'stated clearly and directly, leaving no doubt', 'явный, чётко выраженный', 'анық, ашық айтылған', 'The contract gives explicit instructions about payment.', ARRAY['clear', 'direct', 'plain']),
('ideas-and-arguments', 'fallacious', 'adjective', 'based on a false idea or faulty reasoning', 'ошибочный, ложный', 'қате пайымға негізделген', 'It is fallacious to assume that what is popular must be true.', ARRAY['false', 'erroneous', 'flawed']),
('ideas-and-arguments', 'implicit', 'adjective', 'suggested but not directly expressed', 'подразумеваемый, неявный', 'жасырын, астарлы', 'There was an implicit warning in her calm reply.', ARRAY['implied', 'unstated', 'tacit']),
('ideas-and-arguments', 'incisive', 'adjective', 'showing clear thinking and the ability to understand quickly', 'острый, проницательный', 'өткір, терең талдайтын', 'The professor’s incisive comments improved every draft.', ARRAY['perceptive', 'sharp', 'penetrating']),
('ideas-and-arguments', 'intricate', 'adjective', 'having many small parts or details', 'замысловатый, сложный', 'күрделі, нәзік өрнекті', 'The carpet is decorated with an intricate pattern of horns and flowers.', ARRAY['complex', 'elaborate', 'detailed']),
('ideas-and-arguments', 'lucid', 'adjective', 'expressed clearly and easy to understand', 'ясный, понятный', 'анық, түсінікті', 'The textbook gives a lucid explanation of how vaccines work.', ARRAY['clear', 'transparent', 'articulate']),
('ideas-and-arguments', 'nuanced', 'adjective', 'showing subtle differences in meaning, feeling or opinion', 'тонкий, учитывающий нюансы', 'нәзік айырмашылықтарды ескеретін', 'The historian offers a nuanced view of the ruler, neither hero nor villain.', ARRAY['subtle', 'refined', 'detailed']),
('ideas-and-arguments', 'obscure', 'adjective', 'not well known; or not clearly expressed', 'малоизвестный; неясный', 'беймәлім; бұлыңғыр', 'The quotation comes from an obscure nineteenth-century pamphlet.', ARRAY['unknown', 'vague', 'unclear']),
('ideas-and-arguments', 'paradoxical', 'adjective', 'seeming to contradict itself but possibly true', 'парадоксальный', 'парадоксалды, қисынға қайшы көрінетін', 'It is paradoxical that adding roads can make traffic worse.', ARRAY['contradictory', 'ironic', 'puzzling']),
('ideas-and-arguments', 'persuasive', 'adjective', 'good at making people believe or do something', 'убедительный', 'сендіргіш', 'She wrote a persuasive letter asking the city to build a library.', ARRAY['convincing', 'compelling', 'cogent']),
('ideas-and-arguments', 'profound', 'adjective', 'very great or intense; showing deep understanding', 'глубокий', 'терең', 'The discovery had a profound effect on medicine.', ARRAY['deep', 'insightful', 'significant']),
('ideas-and-arguments', 'redundant', 'adjective', 'not needed because it repeats something already said or done', 'избыточный, лишний', 'артық, қажетсіз қайталанған', 'The phrase “past history” is redundant, because all history is past.', ARRAY['superfluous', 'unnecessary', 'repetitive']),
('ideas-and-arguments', 'speculative', 'adjective', 'based on guesses rather than knowledge', 'умозрительный, предположительный', 'болжамды, долбарлы', 'Without fossils, any picture of the animal’s color is speculative.', ARRAY['conjectural', 'theoretical', 'hypothetical']),
('ideas-and-arguments', 'subtle', 'adjective', 'so slight or delicate that it is hard to notice', 'тонкий, едва заметный', 'нәзік, әрең байқалатын', 'There is a subtle difference between the two shades of blue.', ARRAY['delicate', 'understated', 'slight']),
('ideas-and-arguments', 'superficial', 'adjective', 'concerned only with what is obvious; not thorough', 'поверхностный', 'үстірт', 'The report gives only a superficial analysis of the causes.', ARRAY['shallow', 'cursory', 'surface-level']),
('ideas-and-arguments', 'tenuous', 'adjective', 'very weak or slight', 'слабый, шаткий', 'әлсіз, берік емес', 'The link between the two events is tenuous at best.', ARRAY['weak', 'flimsy', 'shaky']),
-- ===== Advanced SAT Words =====
('advanced-words', 'aberration', 'noun', 'a departure from what is normal, usual or expected', 'отклонение, аберрация', 'ауытқу, әдеттен тыс жағдай', 'The team’s loss was an aberration in an otherwise perfect season.', ARRAY['anomaly', 'deviation', 'irregularity']),
('advanced-words', 'acrimonious', 'adjective', 'angry and bitter in speech or debate', 'язвительный, ожесточённый', 'ащы, өшпенділікке толы', 'The acrimonious debate lasted late into the night.', ARRAY['bitter', 'hostile', 'rancorous']),
('advanced-words', 'ameliorate', 'verb', 'to make something bad or unsatisfactory better', 'улучшать', 'жақсарту', 'New wells helped ameliorate the water shortage.', ARRAY['improve', 'alleviate', 'ease']),
('advanced-words', 'assiduous', 'adjective', 'showing great care, attention and effort', 'усердный, прилежный', 'ыждағатты, тынымсыз', 'Thanks to assiduous practice, she raised her score by 200 points.', ARRAY['diligent', 'industrious', 'persistent']),
('advanced-words', 'capricious', 'adjective', 'changing mood or behavior suddenly and unpredictably', 'капризный, непостоянный', 'құбылмалы, тұрақсыз', 'Mountain weather is capricious: sunshine can turn to snow in minutes.', ARRAY['fickle', 'unpredictable', 'erratic']),
('advanced-words', 'circumspect', 'adjective', 'careful to consider all risks before acting', 'осмотрительный', 'сақ, абайлап әрекет ететін', 'The bank was circumspect about lending money to the new company.', ARRAY['cautious', 'prudent', 'careful']),
('advanced-words', 'disparate', 'adjective', 'so different that they cannot be easily compared', 'несопоставимый, разнородный', 'мүлде әртүрлі, әртекті', 'The book connects disparate fields such as music and mathematics.', ARRAY['different', 'dissimilar', 'varied']),
('advanced-words', 'ephemeral', 'adjective', 'lasting for a very short time', 'мимолётный, эфемерный', 'өткінші, қысқа мерзімді', 'Fame on social media is often ephemeral.', ARRAY['fleeting', 'transient', 'short-lived']),
('advanced-words', 'equivocal', 'adjective', 'open to more than one interpretation, often to avoid giving a clear answer', 'двусмысленный, уклончивый', 'екіұшты, бұлталақ', 'The minister gave an equivocal answer about the new tax.', ARRAY['ambiguous', 'vague', 'evasive']),
('advanced-words', 'exacerbate', 'verb', 'to make a problem or bad situation worse', 'обострять, усугублять', 'ушықтыру, асқындыру', 'The drought was exacerbated by poor irrigation practices.', ARRAY['worsen', 'aggravate', 'intensify']),
('advanced-words', 'fortuitous', 'adjective', 'happening by chance, often in a lucky way', 'случайный, удачный', 'кездейсоқ (сәтті)', 'A fortuitous meeting on a train led to their business partnership.', ARRAY['accidental', 'lucky', 'chance']),
('advanced-words', 'gregarious', 'adjective', 'enjoying the company of others; sociable', 'общительный', 'көпшіл, ашық-жарқын', 'Wolves are gregarious animals that live and hunt in packs.', ARRAY['sociable', 'outgoing', 'friendly']),
('advanced-words', 'idiosyncratic', 'adjective', 'peculiar or unique to one person or thing', 'своеобразный, индивидуальный', 'өзіндік, ерекше', 'The writer’s idiosyncratic style makes her books easy to recognize.', ARRAY['distinctive', 'quirky', 'peculiar']),
('advanced-words', 'impetuous', 'adjective', 'acting quickly and without careful thought', 'импульсивный, опрометчивый', 'ұшқалақ, асығыс', 'In an impetuous moment, he quit his job without another offer.', ARRAY['impulsive', 'rash', 'hasty']),
('advanced-words', 'innocuous', 'adjective', 'not harmful or offensive', 'безвредный, безобидный', 'зиянсыз', 'The question seemed innocuous, but it started a long argument.', ARRAY['harmless', 'safe', 'inoffensive']),
('advanced-words', 'laconic', 'adjective', 'using very few words', 'лаконичный', 'аз сөзді, қысқа', 'The laconic guide answered most questions with a single word.', ARRAY['terse', 'brief', 'concise']),
('advanced-words', 'magnanimous', 'adjective', 'generous and forgiving, especially toward a rival or someone less powerful', 'великодушный', 'кеңпейіл, жомарт', 'The champion was magnanimous in victory and praised her opponent.', ARRAY['generous', 'charitable', 'noble']),
('advanced-words', 'mitigate', 'verb', 'to make something less severe, harmful or painful', 'смягчать, уменьшать', 'жеңілдету, азайту', 'Planting trees can mitigate the effects of summer heat in cities.', ARRAY['reduce', 'alleviate', 'lessen']),
('advanced-words', 'obstinate', 'adjective', 'stubbornly refusing to change an opinion or action', 'упрямый', 'қырсық, бірбеткей', 'The obstinate mule refused to cross the stream.', ARRAY['stubborn', 'inflexible', 'headstrong']),
('advanced-words', 'pervasive', 'adjective', 'spreading widely through an area or group', 'всепроникающий, повсеместный', 'жан-жаққа тараған', 'The smell of smoke was pervasive after the fire.', ARRAY['widespread', 'prevalent', 'ubiquitous']),
('advanced-words', 'prodigious', 'adjective', 'remarkably great in size, amount or degree', 'огромный, поразительный', 'орасан зор, таңғаларлық', 'The young pianist had a prodigious memory for music.', ARRAY['enormous', 'extraordinary', 'immense']),
('advanced-words', 'quixotic', 'adjective', 'extremely idealistic in an unrealistic way', 'донкихотский, нереалистичный', 'шындыққа жанаспайтын, тым идеалистік', 'His quixotic plan was to plant a forest in the desert by himself.', ARRAY['idealistic', 'impractical', 'romantic']),
('advanced-words', 'reticent', 'adjective', 'not willing to share thoughts or feelings readily', 'сдержанный, скрытный', 'тұйық, сырын ашпайтын', 'The usually reticent scientist spoke openly about her early failures.', ARRAY['reserved', 'quiet', 'restrained']),
('advanced-words', 'ubiquitous', 'adjective', 'present, appearing or found everywhere', 'вездесущий, повсеместный', 'барлық жерде кездесетін', 'Smartphones have become ubiquitous in schools.', ARRAY['omnipresent', 'everywhere', 'universal']),
('advanced-words', 'venerate', 'verb', 'to regard someone or something with great respect', 'почитать, благоговеть', 'ардақтау, қастерлеу', 'Many Kazakhs venerate Abai as a national poet and thinker.', ARRAY['revere', 'honor', 'respect'])
),
inserted AS (
    INSERT INTO vocab_words (word, part_of_speech, definition_en, translation_ru, translation_kk,
                             example_sentence, synonyms, level)
    SELECT d.word, d.pos, d.definition_en, d.ru, d.kk, d.example, d.synonyms, l.level
      FROM data d
      JOIN vocab_lists l ON l.slug = d.list_slug
     ORDER BY l.sort_order, lower(d.word)
    RETURNING id, word
)
INSERT INTO vocab_list_words (list_id, word_id, position)
SELECT l.id,
       i.id,
       row_number() OVER (PARTITION BY l.id ORDER BY lower(i.word))
  FROM inserted i
  JOIN data d        ON d.word = i.word
  JOIN vocab_lists l ON l.slug = d.list_slug;

-- ---------------------------------------------------------------------
-- 6. Уроки: 8 тем с карточек лендинга. content_md — шаг «01 See the idea»,
-- вопросы урока — шаг «02 Try it», why_md — шаг «03 Understand why».
-- Формулы в Markdown пишутся как $...$ (remark-math + KaTeX).
-- ---------------------------------------------------------------------
INSERT INTO lessons (skill_id, slug, title, glyph, summary, content_md, why_md, sort_order)
SELECT s.id, v.slug, v.title, v.glyph, v.summary, v.content_md, v.why_md, v.sort_order
  FROM (VALUES
('BOU', 'boundaries', 'Boundaries', ';—',
 'Periods, semicolons, colons, dashes and commas: when two ideas can stand alone, and how to join them correctly.',
'## Independent vs. dependent clauses

An **independent clause** has a subject and a verb and can stand alone as a sentence: *The snow leopard is hard to observe.*

A **dependent clause** cannot stand alone: *because it lives high in the mountains*.

> ✦ **Rule.** Two independent clauses can be joined by a period, a semicolon, or a comma **plus** a FANBOYS conjunction (for, and, nor, but, or, yet, so). A comma alone is never enough.

| Pattern | Example | OK? |
|---|---|---|
| IC**.** IC | The lake is salty. Fish still live in it. | ✓ |
| IC**;** IC | The lake is salty; fish still live in it. | ✓ |
| IC**, but** IC | The lake is salty, but fish still live in it. | ✓ |
| IC**,** IC | The lake is salty, fish still live in it. | ✗ comma splice |
| IC IC | The lake is salty fish still live in it. | ✗ run-on |

## Colons and dashes

A **colon** comes after a complete independent clause and introduces an explanation, a list or an example: *The exhibit has one purpose: to show how nomads adapted to the steppe.*

A pair of **dashes** (or a pair of commas) sets off extra, nonessential information. Whatever mark you open with, close with the same mark: *Sylvia Earle — a marine biologist — has spent thousands of hours underwater.*',
'### Why the SAT loves this skill
Boundaries questions are pure rule-checking, so they are the fastest points on the test once you can spot an independent clause.

### Common traps
- **The comma splice.** Choices like “wild, researchers” look natural because we pause there when we speak. Read each side of the punctuation on its own: if both sides can stand as sentences, a comma is not enough.
- **Transitions are not conjunctions.** *However*, *therefore* and *as a result* cannot join clauses by themselves. Put a semicolon before them: *…scores; as a result, two performers…*
- **Mismatched pairs.** A nonessential phrase that opens with a comma cannot close with a dash.

### A 10-second method
1. Find where the choices differ — usually only the punctuation.
2. Cover the punctuation. Independent + independent? → period, semicolon, or comma + FANBOYS.
3. Independent + explanation or list? → colon.', 1),
('WIC', 'words-in-context', 'Words in Context', 'Aa',
 'Choose the most logical and precise word by reading the clues the author leaves around the blank.',
'## Meaning comes from the sentence, not the dictionary

Words in Context questions give you a blank and ask for the most **logical and precise** choice. All four options are real words; only one fits the *meaning* and the *tone* of the text.

> ✦ **Rule.** Before looking at the choices, predict the blank in your own words. Then pick the choice closest to your prediction.

## Use the clues the author gives you

| Clue | Signal words | Example |
|---|---|---|
| Restatement | colon, dash, *that is* | The team remained ___: they repeated the trial three times. → *cautious* |
| Contrast | *although, but, instead of* | Instead of ornate carvings, the design is ___. → *austere* |
| Cause and effect | *because, so, as a result* | Because the evidence was weak, the claim was ___. → *dubious* |

## Second meanings
Common words often appear with a less common meaning: *square with* (be consistent with), *check* (stop or limit), *qualify* (limit a statement), *appreciate* (fully understand).',
'### Why the method works
The test writers make sure one choice is supported by a specific clue. If you can point to the clue, you have the answer; if you cannot, you are guessing.

### Common traps
- **Right topic, wrong direction.** In “this neglect is ___”, *customary* fits the topic (a long habit) but not the author’s criticism — the answer is *unwarranted*.
- **Too strong.** *Furious* when the text supports only *annoyed*.
- **The fancy word.** The hardest-looking word is not more likely to be correct.', 2),
('TRA', 'transitions', 'Transitions', '→',
 'Name the logical relationship between two sentences first — then the right transition almost picks itself.',
'## Transitions show logic

A transition tells the reader how the next sentence relates to the previous one. Decide the relationship first, then choose the word.

| Relationship | Transitions |
|---|---|
| Addition | additionally, moreover, furthermore, also |
| Contrast | however, nevertheless, in contrast, yet, still |
| Cause → effect | therefore, as a result, consequently, thus |
| Example | for example, for instance |
| Restatement | in other words, that is |
| Sequence | first, then, finally, subsequently |

> ✦ **Rule.** Cover the choices. Read the sentence before the blank and the sentence after it, and name the relationship in one word: *add*, *contrast*, *cause* or *example*. Only then look at the choices.

## Example
*The angle of the dance shows the direction of the food. ___ the length of the waggle shows the distance.* — a second piece of information → **addition** → *Additionally*.',
'### Why the method works
Three of the four choices usually belong to a different category from the correct one. Once you name the relationship, the question becomes quick elimination.

### Common traps
- **Two choices from the same category.** If the relationship is contrast and both *However* and *Nevertheless* appear, look closer: *nevertheless* means “despite that” and needs a concession.
- **Surface contrast.** In the sugary-drink question one number fell and another stayed flat. That looks like a contrast, but both facts support the same prediction, so the logic is *addition* (*Moreover*).
- **Reading only one sentence.** Always read both sides of the blank.', 3),
('FSS', 'form-structure-sense', 'Form, Structure, and Sense', 'S·V',
 'Agreement, verb tense, pronouns and modifiers: four grammar rules that cover most of these questions.',
'## Four rules cover most questions

**1. Subject–verb agreement.** Find the real subject and ignore the phrases in between: *The collection of letters **provides** new details.* (collection → provides)

**2. Pronoun agreement.** A pronoun must match its noun in number: *Many bird species build **their** nests on the ground.*

**3. Verb tense.** Keep tenses logical. Use the past perfect (*had* + verb) for an action completed before another past action: *By the time they reached the summit, they **had spent** two months acclimatizing.*

**4. Modifiers.** An introductory phrase describes the noun right after the comma.
- *Having analyzed the images, **the researchers** concluded…* ✓
- *Having analyzed the images, **the shoreline** was…* ✗

> ✦ **Rule.** When the choices differ only in a verb form or a pronoun, find the word the blank must agree with and connect the two in your head.',
'### Common traps
- **The nearest noun.** In *The collection of handwritten letters ___*, “letters” sits right before the blank, but the subject is “collection”.
- **its / it’s, their / there / they’re.** Possessive pronouns never take an apostrophe: *its*, *their*, *whose*.
- **Passive voice does not fix a modifier.** “The shoreline was found by researchers” is still dangling: the one who performs the action must come right after the comma.', 4),
('SYN', 'rhetorical-synthesis', 'Rhetorical Synthesis', '✎',
 'Turn a student’s notes into one sentence that does exactly what the goal asks — nothing more, nothing less.',
'## Read the goal first

Rhetorical Synthesis questions give you a student’s notes and a goal. The correct answer is the one that **accomplishes the goal** — not the one with the most information or the nicest style.

> ✦ **Rule.** Read the question (the goal) before the notes. Mark the key words of the goal: *emphasize a similarity*, *introduce to a new audience*, *present the result*, *acknowledge*…

## A checklist for every choice
1. Does it do **exactly** what the goal asks?
2. If the goal has two parts (“present X **while acknowledging** Y”), does it include both?
3. Is it accurate to the notes?

## Example
Goal: *introduce Abai to an audience unfamiliar with him.* An introduction needs **who he was** and **why he matters**, so the right answer gives his dates, his roles and his importance — not a detail about one book.',
'### Common traps
- **True but irrelevant.** Every choice is usually accurate to the notes. Accuracy is not enough; the sentence must match the goal.
- **Half the goal.** With two-part goals, a choice that completes only one part is wrong.
- **Assumes knowledge.** For “unfamiliar audience” goals, a choice that mentions a name without explaining who the person is fails the goal.', 5),
('COE', 'command-of-evidence', 'Command of Evidence', '❝',
 'Find the finding, quotation or data point that supports a claim — every part of the claim.',
'## Two kinds of evidence questions

**Textual:** which finding or quotation would most directly *support* (or *weaken*) a claim?
**Quantitative:** which choice uses data from a table or graph to complete or support a statement?

> ✦ **Rule.** Restate the claim in your own words, including every part of it. The correct evidence matches **all** parts of the claim.

## Supporting a hypothesis
Hypothesis: *saiga herds choose calving grounds mainly by distance from roads rather than by vegetation.* The strongest evidence shows herds **choosing distance over vegetation** — for example, leaving excellent pasture after a road is built.

## Using data accurately
- Read the title, labels and units of the table first.
- The choice must be **true according to the data** and **relevant to the claim**.
- A claim about a *trend* (“more X, less Y”) needs a *comparison*, not a single value.',
'### Common traps
- **Accurate data, wrong claim.** “Students who used screens for 30–60 minutes slept 7.6 hours” is true, but one value cannot show a trend.
- **Information that is not in the table.** If the table shows only averages, you cannot conclude what “most students” did.
- **Supports the topic, not the claim.** A finding about calf growth is about saigas but says nothing about where herds choose to give birth.', 6),
('LIN1', 'linear-equations', 'Linear Equations', 'x=',
 'Solve linear equations by undoing operations, build them from word problems, and count their solutions.',
'## Solve by undoing operations

A linear equation in one variable has the form $ax + b = c$. Solve it by doing the same operation to both sides until $x$ is alone:

$3x + 7 = 22 \Rightarrow 3x = 15 \Rightarrow x = 5$

> ✦ **Rule.** Whatever you do to one side, do to the other. Undo addition and subtraction first, then multiplication and division.

## Word problems: fixed part + rate × quantity
*A taxi charges 500 tenge plus 120 tenge per kilometer. A ride cost 2,780 tenge.*

$500 + 120k = 2780 \Rightarrow 120k = 2280 \Rightarrow k = 19$

## How many solutions?
Simplify both sides to the form $ax + b = cx + d$:

| Situation | Number of solutions |
|---|---|
| $a \ne c$ | exactly one |
| $a = c$ and $b \ne d$ | none |
| $a = c$ and $b = d$ | infinitely many |',
'### Common traps
- **Distributing a negative.** $-2(x - 3) = -2x + 6$, not $-2x - 6$.
- **Answering the wrong question.** If the question asks for $2x$, do not stop at $x$.
- **“No solution” vs. “infinitely many”.** Same $x$-coefficients and same constants → infinitely many; same coefficients but different constants → none.

### Check your answer
Substitute your answer back into the original equation. It takes ten seconds and catches most arithmetic slips.', 7),
(NULL, 'desmos-practice', 'Desmos Practice', 'ƒ(x)',
 'Use the built-in graphing calculator to solve systems, find maximums and count solutions in seconds.',
'## The graphing calculator is a tool, not a crutch

On the Digital SAT you can use a built-in Desmos graphing calculator for the whole Math section. Some questions become much faster with it.

> ✦ **Rule.** Reach for Desmos when a question is about where graphs meet, the highest or lowest point of a graph, or how many solutions an equation has.

## Four moves to know
1. **Intersection = solution of a system.** Type both equations and click the intersection point.
2. **Vertex = maximum or minimum.** Type $y = -5x^2 + 20x + 1$ and click the top of the parabola.
3. **Zeros = solutions of $f(x) = 0$.** Click where the graph crosses the $x$-axis.
4. **Sliders for constants.** Type $y = ax + 3$; Desmos offers a slider for $a$ — drag it to see how the line changes.

## When algebra is faster
For a one-step equation such as $3x + 7 = 22$, solving by hand is quicker than typing.',
'### Common traps
- **The window.** If you cannot see an intersection, zoom out — it may be off the screen.
- **Typing mistakes.** Use parentheses: type `2^(t/3)`, not `2^t/3`.
- **Decimals vs. fractions.** Desmos may show 0.333 while the answer choice says $\tfrac{1}{3}$.

### Practice below
Try each question with the calculator first, then ask yourself whether algebra would have been faster.', 8)
       ) AS v(skill_code, slug, title, glyph, summary, content_md, why_md, sort_order)
  LEFT JOIN skills s ON s.code = v.skill_code
 ORDER BY v.sort_order;

INSERT INTO lesson_questions (lesson_id, question_id, position)
SELECT l.id, q.id, v.position
  FROM (VALUES
        ('boundaries', 'QD-BOU-01', 1), ('boundaries', 'QD-BOU-02', 2), ('boundaries', 'QD-BOU-03', 3), ('boundaries', 'QD-BOU-04', 4),
        ('words-in-context', 'QD-WIC-01', 1), ('words-in-context', 'QD-WIC-02', 2), ('words-in-context', 'QD-WIC-03', 3), ('words-in-context', 'QD-WIC-04', 4),
        ('transitions', 'QD-TRA-01', 1), ('transitions', 'QD-TRA-02', 2), ('transitions', 'QD-TRA-03', 3), ('transitions', 'QD-TRA-04', 4),
        ('form-structure-sense', 'QD-FSS-01', 1), ('form-structure-sense', 'QD-FSS-02', 2), ('form-structure-sense', 'QD-FSS-03', 3), ('form-structure-sense', 'QD-FSS-04', 4),
        ('rhetorical-synthesis', 'QD-SYN-02', 1), ('rhetorical-synthesis', 'QD-SYN-01', 2), ('rhetorical-synthesis', 'QD-SYN-03', 3),
        ('command-of-evidence', 'QD-COE-03', 1), ('command-of-evidence', 'QD-COE-01', 2), ('command-of-evidence', 'QD-COE-02', 3),
        ('linear-equations', 'QD-LIN1-01', 1), ('linear-equations', 'QD-LIN1-02', 2), ('linear-equations', 'QD-LIN1-03', 3), ('linear-equations', 'QD-LIN1-04', 4),
        ('desmos-practice', 'QD-SYS-02', 1), ('desmos-practice', 'QD-NLF-02', 2), ('desmos-practice', 'QD-NLEQ-02', 3), ('desmos-practice', 'QD-SYS-03', 4)
       ) AS v(lesson_slug, external_id, position)
  JOIN lessons l   ON l.slug = v.lesson_slug
  JOIN questions q ON q.external_id = v.external_id;

-- ---------------------------------------------------------------------
-- 7. История активности.
-- Временные функции в схеме pg_temp живут только до конца сеанса и не
-- засоряют схему sat. setseed() делает random() воспроизводимым.
-- Все даты считаются от now(), поэтому история — это «последние 3 недели»
-- в любой день установки.
-- ---------------------------------------------------------------------
SELECT setseed(0.42);

-- Одна сессия практики: случайные активные вопросы, ответы с заданной «силой»
-- ученика по навыкам. XP за правильные ответы начисляет триггер, +20 за сессию.
CREATE FUNCTION pg_temp.seed_session(
    p_user_id   bigint,
    p_start     timestamptz,
    p_count     integer,
    p_ability   numeric,
    p_strong    text[],
    p_weak      text[]
) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    v_session  bigint;
    v_pos      integer := 0;
    v_correct  integer := 0;
    v_ok       boolean;
    v_label    char(1);
    v_spr      text;
    v_at       timestamptz;
    r          record;
BEGIN
    INSERT INTO practice_sessions (user_id, mode, filters, question_count, status, started_at)
    VALUES (p_user_id, 'practice', '{"source": "seed"}', p_count, 'active', p_start)
    RETURNING id INTO v_session;

    FOR r IN
        SELECT q.id, q.qtype, q.difficulty, s.code AS skill_code, q.spr_answers,
               (SELECT c.label FROM answer_choices c WHERE c.question_id = q.id AND c.is_correct) AS correct_label
          FROM questions q
          JOIN skills s ON s.id = q.skill_id
         WHERE q.is_active
         ORDER BY random()
         LIMIT p_count
    LOOP
        v_pos := v_pos + 1;
        v_at  := p_start + make_interval(secs => v_pos * 75);
        INSERT INTO practice_session_items (session_id, position, question_id) VALUES (v_session, v_pos, r.id);

        v_ok := random() < p_ability
                + CASE WHEN r.skill_code = ANY (p_strong) THEN 0.20
                       WHEN r.skill_code = ANY (p_weak)   THEN -0.35
                       ELSE 0 END
                + CASE r.difficulty WHEN 'easy' THEN 0.10 WHEN 'hard' THEN -0.15 ELSE 0 END;

        IF r.qtype = 'mcq' THEN
            v_spr := NULL;
            IF v_ok THEN
                v_label := r.correct_label;
            ELSE
                SELECT c.label INTO v_label FROM answer_choices c
                 WHERE c.question_id = r.id AND NOT c.is_correct ORDER BY random() LIMIT 1;
            END IF;
        ELSE
            v_label := NULL;
            v_spr := CASE WHEN v_ok THEN r.spr_answers[1] ELSE '0' END;
        END IF;

        INSERT INTO question_attempts (user_id, question_id, session_id, selected_label, spr_response,
                                       is_correct, time_spent_ms, created_at)
        VALUES (p_user_id, r.id, v_session, v_label, v_spr, v_ok,
                (30000 + random() * 90000)::integer, v_at);
        IF v_ok THEN
            v_correct := v_correct + 1;
        END IF;
    END LOOP;

    UPDATE practice_sessions
       SET question_count = v_pos, correct_count = v_correct, status = 'finished',
           finished_at = p_start + make_interval(secs => v_pos * 75 + 20)
     WHERE id = v_session;
    PERFORM fn_award_xp(p_user_id, 'session_completed', 20, p_start + make_interval(secs => v_pos * 75 + 20));
END;
$$;

-- Ответы на один модуль пробного теста; возвращает долю правильных.
CREATE FUNCTION pg_temp.seed_test_module(
    p_test_attempt_id bigint,
    p_module_id       integer,
    p_user_id         bigint,
    p_ability         numeric,
    p_start           timestamptz
) RETURNS numeric
LANGUAGE plpgsql AS $$
DECLARE
    v_tma     bigint;
    v_total   integer := 0;
    v_correct integer := 0;
    v_ok      boolean;
    v_label   char(1);
    v_spr     text;
    r         record;
BEGIN
    INSERT INTO test_module_attempts (test_attempt_id, module_id, started_at)
    VALUES (p_test_attempt_id, p_module_id, p_start)
    RETURNING id INTO v_tma;

    FOR r IN
        SELECT q.id, q.qtype, q.difficulty, q.spr_answers, mq.position,
               (SELECT c.label FROM answer_choices c WHERE c.question_id = q.id AND c.is_correct) AS correct_label
          FROM mock_test_module_questions mq
          JOIN questions q ON q.id = mq.question_id
         WHERE mq.module_id = p_module_id
         ORDER BY mq.position
    LOOP
        v_total := v_total + 1;
        v_ok := random() < p_ability + CASE r.difficulty WHEN 'easy' THEN 0.15 WHEN 'hard' THEN -0.15 ELSE 0 END;
        IF r.qtype = 'mcq' THEN
            v_spr := NULL;
            IF v_ok THEN
                v_label := r.correct_label;
            ELSE
                SELECT c.label INTO v_label FROM answer_choices c
                 WHERE c.question_id = r.id AND NOT c.is_correct ORDER BY random() LIMIT 1;
            END IF;
        ELSE
            v_label := NULL;
            v_spr := CASE WHEN v_ok THEN r.spr_answers[1] ELSE '1' END;
        END IF;
        INSERT INTO question_attempts (user_id, question_id, test_module_attempt_id, selected_label, spr_response,
                                       is_correct, is_flagged, time_spent_ms, created_at)
        VALUES (p_user_id, r.id, v_tma, v_label, v_spr, v_ok, r.position = 3,
                (40000 + random() * 50000)::integer, p_start + make_interval(secs => r.position * 60));
        IF v_ok THEN
            v_correct := v_correct + 1;
        END IF;
    END LOOP;

    UPDATE test_module_attempts
       SET submitted_at = p_start + make_interval(secs => v_total * 60 + 30), correct_count = v_correct
     WHERE id = v_tma;
    RETURN v_correct::numeric / greatest(v_total, 1);
END;
$$;

-- 7.1 Демо-студент: 21 день, 4 дня отдыха (все раньше недели назад),
-- поэтому текущая серия = 8 дней. Сильные навыки — алгебра, слабые — Boundaries/Transitions/Inferences.
DO $$
DECLARE
    v_user bigint := (SELECT id FROM users WHERE email = 'student@example.com');
    d      integer;
BEGIN
    FOR d IN REVERSE 20..0 LOOP
        CONTINUE WHEN d IN (8, 12, 15, 19);
        PERFORM pg_temp.seed_session(
            v_user,
            now() - make_interval(days => d) - make_interval(mins => CASE WHEN d = 0 THEN 45 ELSE 90 + (random() * 300)::integer END),
            10 + (random() * 5)::integer,
            0.62,
            ARRAY['LIN1', 'LINF', 'SYS', 'RATIO', 'PCT', 'WIC'],
            ARRAY['BOU', 'TRA', 'INF', 'CIRC', 'TRIG']);
    END LOOP;
END;
$$;

-- 7.2 Пять других учеников с разной активностью (для рейтинга и статистики вопросов).
DO $$
DECLARE
    r record;
    d integer;
BEGIN
    FOR r IN
        SELECT u.id, v.days, v.per_day, v.ability, v.strong, v.weak
          FROM (VALUES
                ('aruzhan@example.com',   18, 14, 0.70, ARRAY['NLF', 'NLEQ', 'EQEX'], ARRAY['WIC', 'CTC']),
                ('dias@example.com',      14,  9, 0.50, ARRAY['BOU', 'FSS'],         ARRAY['PROB', 'DATA2']),
                ('madina@example.com',    10, 16, 0.78, ARRAY['CID', 'INF', 'COE'],  ARRAY['AREA']),
                ('timur@example.com',      7,  8, 0.45, ARRAY['LIN1', 'SYS'],        ARRAY['SYN', 'TSP']),
                ('aigerim@example.com',   12, 11, 0.60, ARRAY['TRA', 'SYN'],         ARRAY['NLEQ']),
                ('nursultan@example.com',  6, 15, 0.66, ARRAY['PCT', 'RATIO'],       ARRAY['FSS'])
               ) AS v(email, days, per_day, ability, strong, weak)
          JOIN users u ON u.email = v.email
    LOOP
        FOR d IN REVERSE r.days..0 LOOP
            CONTINUE WHEN random() < 0.25;   -- случайные пропуски
            PERFORM pg_temp.seed_session(r.id,
                                         now() - make_interval(days => d, hours => 2 + (random() * 8)::integer),
                                         r.per_day, r.ability, r.strong, r.weak);
        END LOOP;
    END LOOP;
END;
$$;

-- 7.3 Пройденный пробный тест демо-студента 5 дней назад.
-- Логика выбора модуля 2 та же, что в backend (services/adaptive.py): ≥ 60% → harder.
DO $$
DECLARE
    v_user    bigint  := (SELECT id FROM users WHERE email = 'student@example.com');
    v_test    integer := (SELECT id FROM mock_tests WHERE slug = 'qadam-diagnostic');
    v_start   timestamptz := date_trunc('minute', now() - interval '5 days 3 hours');
    v_attempt bigint;
    v_share   numeric;
    v_section record;
    v_m1      integer;
    v_m2      integer;
    v_at      timestamptz;
BEGIN
    INSERT INTO test_attempts (user_id, mock_test_id, status, started_at)
    VALUES (v_user, v_test, 'in_progress', v_start)
    RETURNING id INTO v_attempt;

    v_at := v_start;
    FOR v_section IN SELECT s.id, s.code FROM sections s ORDER BY s.sort_order LOOP
        SELECT id INTO v_m1 FROM mock_test_modules
         WHERE mock_test_id = v_test AND section_id = v_section.id AND module_no = 1;
        v_share := pg_temp.seed_test_module(v_attempt, v_m1, v_user, 0.66, v_at);

        SELECT id INTO v_m2 FROM mock_test_modules
         WHERE mock_test_id = v_test AND section_id = v_section.id AND module_no = 2
           AND variant = CASE WHEN v_share >= 0.60 THEN 'harder'::module_variant ELSE 'easier'::module_variant END;
        PERFORM pg_temp.seed_test_module(v_attempt, v_m2, v_user, 0.60, v_at + interval '7 minutes');

        v_at := v_at + interval '25 minutes';  -- модуль 2 + перерыв
    END LOOP;

    CALL finish_test_attempt(v_attempt, v_at);
END;
$$;

-- 7.4 Словарь демо-студента: прогресс по 60 словам из первых трёх списков
-- и журнал повторений. Часть слов «просрочена» — их пора повторить сегодня.
DO $$
DECLARE
    v_user   bigint := (SELECT id FROM users WHERE email = 'student@example.com');
    r        record;
    k        integer;
    i        integer;
    v_day    integer;
    v_last   timestamptz;
    v_grade  smallint;
    v_interval integer;
BEGIN
    FOR r IN
        SELECT lw.word_id, row_number() OVER (ORDER BY l.sort_order, lw.position) AS n
          FROM vocab_list_words lw
          JOIN vocab_lists l ON l.id = lw.list_id
         WHERE l.sort_order <= 3
         ORDER BY l.sort_order, lw.position
         LIMIT 60
    LOOP
        k := 1 + (r.n % 5)::integer;                 -- 1..5 повторений
        v_last := NULL;
        FOR i IN 1..k LOOP
            v_day := greatest(0, 18 - (r.n % 9)::integer - (i - 1) * 4);
            IF v_day IN (8, 12, 15, 19) THEN
                v_day := v_day - 1;                  -- в дни отдыха слова не повторялись
            END IF;
            v_last  := now() - make_interval(days => v_day, hours => 1, mins => (r.n % 50)::integer);
            v_grade := CASE WHEN (r.n + i) % 6 = 0 THEN 1 WHEN (r.n + i) % 3 = 0 THEN 3 ELSE 4 END;
            INSERT INTO vocab_reviews (user_id, word_id, grade, reviewed_at) VALUES (v_user, r.word_id, v_grade, v_last);
            PERFORM fn_award_xp(v_user, 'word_reviewed', 2, v_last);
        END LOOP;

        v_interval := CASE k WHEN 1 THEN 1 WHEN 2 THEN 6 WHEN 3 THEN 15 ELSE 22 + (k - 4) * 12 END;
        INSERT INTO user_word_progress (user_id, word_id, status, ease_factor, interval_days, repetitions,
                                        due_at, last_grade, last_reviewed_at, review_count)
        VALUES (v_user, r.word_id,
                CASE WHEN k = 1 THEN 'learning' WHEN k <= 3 THEN 'review' ELSE 'mastered' END::word_status,
                CASE WHEN k >= 4 THEN 2.60 ELSE 2.36 END,
                v_interval, k,
                v_last + make_interval(days => v_interval),
                v_grade, v_last, k);
    END LOOP;
END;
$$;

-- 7.5 Закладки и заметка демо-студента.
INSERT INTO bookmarks (user_id, question_id, created_at)
SELECT u.id, q.id, now() - interval '3 days'
  FROM users u
  JOIN questions q ON q.external_id IN ('QD-BOU-04', 'QD-WIC-03', 'QD-NLEQ-03', 'QD-CIRC-02', 'QD-TRA-04')
 WHERE u.email = 'student@example.com';

INSERT INTO question_notes (user_id, question_id, body)
SELECT u.id, q.id, 'Transitions like “as a result” cannot join two sentences — I need a semicolon before them.'
  FROM users u
  JOIN questions q ON q.external_id = 'QD-BOU-04'
 WHERE u.email = 'student@example.com';

DROP FUNCTION pg_temp.seed_session(bigint, timestamptz, integer, numeric, text[], text[]);
DROP FUNCTION pg_temp.seed_test_module(bigint, integer, bigint, numeric, timestamptz);

-- Рейтинг недели строится по свежим данным.
SELECT refresh_leaderboard();
