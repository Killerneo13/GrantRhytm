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
