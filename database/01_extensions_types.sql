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
