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
