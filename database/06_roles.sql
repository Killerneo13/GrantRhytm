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
