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
