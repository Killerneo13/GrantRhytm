-- =====================================================================
-- queries_demo.sql — 20 запросов для показа на защите (pgAdmin Query Tool).
-- Выделите один запрос мышью и нажмите F5 (или кнопку ▶ Execute).
-- Запросы 18–20 меняют данные только внутри транзакции и откатывают её.
-- =====================================================================
SET search_path TO sat, public;

-- 1. Сколько строк в каждой таблице схемы sat (динамический SQL через query_to_xml).
SELECT t.table_name,
       (xpath('/row/c/text()',
              query_to_xml(format('SELECT count(*) AS c FROM sat.%I', t.table_name), false, true, '')))[1]::text::integer AS row_count
  FROM information_schema.tables t
 WHERE t.table_schema = 'sat' AND t.table_type = 'BASE TABLE'
 ORDER BY t.table_name;

-- 2. JOIN четырёх таблиц: вопрос → навык → домен → раздел и число вариантов ответа.
SELECT q.id, q.external_id, sec.code AS section, d.name AS domain, sk.name AS skill,
       q.difficulty, q.qtype, count(c.id) AS choices
  FROM questions q
  JOIN skills sk    ON sk.id = q.skill_id
  JOIN domains d    ON d.id = sk.domain_id
  JOIN sections sec ON sec.id = d.section_id
  LEFT JOIN answer_choices c ON c.question_id = q.id
 GROUP BY q.id, sec.code, d.name, sk.name
 ORDER BY q.id
 LIMIT 15;

-- 3. GROUP BY + HAVING + FILTER: навыки, где 3 и больше вопросов, и распределение по сложности.
SELECT sk.code, sk.name,
       count(*)                                        AS total,
       count(*) FILTER (WHERE q.difficulty = 'easy')   AS easy,
       count(*) FILTER (WHERE q.difficulty = 'medium') AS medium,
       count(*) FILTER (WHERE q.difficulty = 'hard')   AS hard
  FROM questions q
  JOIN skills sk ON sk.id = q.skill_id
 WHERE q.is_active
 GROUP BY sk.code, sk.name
HAVING count(*) >= 3
 ORDER BY total DESC, sk.code;

-- 4. Представление v_question_stats: самые «трудные» вопросы (не меньше 5 попыток).
SELECT q.external_id, sk.code AS skill, q.difficulty, s.attempts, s.accuracy_pct, s.avg_time_sec
  FROM v_question_stats s
  JOIN questions q ON q.id = s.question_id
  JOIN skills sk   ON sk.id = q.skill_id
 WHERE s.attempts >= 5
 ORDER BY s.accuracy_pct ASC, s.attempts DESC
 LIMIT 10;

-- 5. Оконные функции RANK / DENSE_RANK / PERCENT_RANK: рейтинг учеников по общему XP.
SELECT full_name, xp,
       rank()         OVER (ORDER BY xp DESC) AS rank,
       dense_rank()   OVER (ORDER BY xp DESC) AS dense_rank,
       round(percent_rank() OVER (ORDER BY xp)::numeric * 100) AS percentile
  FROM users
 WHERE role = 'student'
 ORDER BY xp DESC;

-- 6. LAG: как менялось число решённых вопросов у демо-студента день ко дню.
SELECT a.activity_date,
       a.questions_answered,
       lag(a.questions_answered) OVER w                       AS previous_day,
       a.questions_answered - lag(a.questions_answered) OVER w AS change
  FROM v_user_daily_activity a
  JOIN users u ON u.id = a.user_id
 WHERE u.email = 'student@example.com'
WINDOW w AS (ORDER BY a.activity_date)
 ORDER BY a.activity_date;

-- 7. Скользящее среднее: точность за 7 последних активных дней (ROWS BETWEEN 6 PRECEDING AND CURRENT ROW).
SELECT a.activity_date,
       round(100.0 * a.questions_correct / nullif(a.questions_answered, 0), 1) AS day_accuracy,
       round(avg(100.0 * a.questions_correct / nullif(a.questions_answered, 0))
             OVER (ORDER BY a.activity_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS moving_avg_7
  FROM v_user_daily_activity a
  JOIN users u ON u.id = a.user_id
 WHERE u.email = 'student@example.com' AND a.questions_answered > 0
 ORDER BY a.activity_date;

-- 8. CTE: три самых слабых навыка демо-студента (только навыки, где ≥ 5 попыток).
WITH me AS (
    SELECT id FROM users WHERE email = 'student@example.com'
),
skill_accuracy AS (
    SELECT v.skill_code, v.skill_name, v.attempts, v.accuracy_pct
      FROM v_user_skill_accuracy v
      JOIN me ON me.id = v.user_id
     WHERE v.level = 'skill'
)
SELECT *
  FROM skill_accuracy
 WHERE attempts >= 5
 ORDER BY accuracy_pct ASC, attempts DESC
 LIMIT 3;

-- 9. Рекурсивный CTE: расписание SM-2, если ученик 5 раз подряд ставит оценку Good (q = 4).
WITH RECURSIVE sm2 (review_no, repetitions, interval_days, ease_factor, day) AS (
    SELECT 1, 1, 1, 2.50::numeric, 1                         -- первое повторение: интервал 1 день
    UNION ALL
    SELECT review_no + 1,
           repetitions + 1,
           CASE WHEN repetitions + 1 = 2 THEN 6 ELSE round(interval_days * ease_factor)::integer END,
           greatest(1.30, ease_factor + (0.1 - (5 - 4) * (0.08 + (5 - 4) * 0.02))),
           day + CASE WHEN repetitions + 1 = 2 THEN 6 ELSE round(interval_days * ease_factor)::integer END
      FROM sm2
     WHERE review_no < 5
)
SELECT review_no, interval_days, ease_factor, day AS next_review_on_day FROM sm2;

-- 10. NOT EXISTS: активные вопросы, которые демо-студент ещё ни разу не решал.
SELECT q.external_id, sk.code AS skill, q.difficulty
  FROM questions q
  JOIN skills sk ON sk.id = q.skill_id
 WHERE q.is_active
   AND NOT EXISTS (SELECT 1
                     FROM question_attempts a
                     JOIN users u ON u.id = a.user_id
                    WHERE a.question_id = q.id AND u.email = 'student@example.com')
 ORDER BY q.external_id;

-- 11. Подзапрос в WHERE и в SELECT: ученики, ещё не начинавшие пробный тест, и их число попыток.
SELECT u.full_name,
       (SELECT count(*) FROM question_attempts a WHERE a.user_id = u.id) AS practice_answers
  FROM users u
 WHERE u.role = 'student'
   AND u.id NOT IN (SELECT ta.user_id FROM test_attempts ta)
 ORDER BY practice_answers DESC;

-- 12. Полнотекстовый поиск: websearch_to_tsquery + ранжирование ts_rank + подсветка ts_headline.
SELECT q.external_id,
       ts_rank(q.search_tsv, query) AS rank,
       ts_headline('english', regexp_replace(q.stem_html || ' ' || coalesce(q.stimulus_html, ''), '<[^>]*>', ' ', 'g'),
                   query, 'MaxWords=18, MinWords=8') AS snippet
  FROM questions q,
       websearch_to_tsquery('english', 'researchers study') AS query
 WHERE q.search_tsv @@ query
 ORDER BY rank DESC
 LIMIT 5;

-- 13. Триграммный (нечёткий) поиск: слово с опечаткой 'ambigous' всё равно находит 'ambiguous'.
SELECT word, similarity(word, 'ambigous') AS sim, definition_en
  FROM vocab_words
 WHERE word % 'ambigous'
 ORDER BY sim DESC
 LIMIT 5;

-- 14. Вызов функций: серия дней (gaps and islands) и перевод процента в балл.
SELECT u.full_name,
       fn_user_streak(u.id)                     AS streak_days,
       fn_scaled_score(1, 'harder', 75)         AS rw_75pct_harder,
       fn_scaled_score(1, 'easier', 75)         AS rw_75pct_easier
  FROM users u
 WHERE u.role = 'student'
 ORDER BY streak_days DESC;

-- 15. GROUPING SETS внутри v_user_skill_accuracy: точность по разделу, домену и навыку в одном результате.
SELECT level, section_code, domain_name, skill_name, attempts, accuracy_pct, weighted_accuracy_pct
  FROM v_user_skill_accuracy v
  JOIN users u ON u.id = v.user_id
 WHERE u.email = 'student@example.com' AND v.level IN ('section', 'domain')
 ORDER BY section_code, domain_name NULLS FIRST;

-- 16. DISTINCT ON (через v_user_mistakes): журнал ошибок демо-студента по навыкам.
SELECT m.skill_code, m.skill_name, count(*) AS open_mistakes, sum(m.wrong_attempts) AS wrong_attempts_total
  FROM v_user_mistakes m
  JOIN users u ON u.id = m.user_id
 WHERE u.email = 'student@example.com'
 GROUP BY m.skill_code, m.skill_name
 ORDER BY open_mistakes DESC;

-- 17. jsonb: что хранится в журнале аудита и в фильтрах сессий практики.
SELECT a.action, a.question_id, a.new_data ->> 'external_id' AS external_id,
       a.new_data ->> 'difficulty' AS difficulty, a.changed_at
  FROM question_audit a
 ORDER BY a.id DESC
 LIMIT 5;
SELECT filters, filters ->> 'source' AS source, count(*) AS sessions
  FROM practice_sessions
 GROUP BY filters;

-- 18. Материализованное представление: обновить и прочитать недельный рейтинг.
SELECT refresh_leaderboard();
SELECT rank, full_name, weekly_xp, total_xp, week_starts_at, refreshed_at
  FROM mv_leaderboard_weekly
 ORDER BY rank, full_name;

-- 19. Транзакция с ROLLBACK: процедура finish_test_attempt и триггер аудита с SET LOCAL app.user_id.
BEGIN;
    INSERT INTO test_attempts (user_id, mock_test_id)
    SELECT u.id, t.id FROM users u, mock_tests t
     WHERE u.email = 'student@example.com' AND t.slug = 'qadam-diagnostic';
    CALL finish_test_attempt(currval(pg_get_serial_sequence('sat.test_attempts', 'id')));
    SELECT id, status, rw_scaled, math_scaled, total_scaled FROM test_attempts ORDER BY id DESC LIMIT 1;

    SET LOCAL app.user_id = '1';                           -- «изменения делает admin (id = 1)»
    UPDATE questions SET difficulty = 'hard' WHERE external_id = 'QD-BOU-01';
    SELECT action, changed_by, old_data ->> 'difficulty' AS was, new_data ->> 'difficulty' AS now
      FROM question_audit ORDER BY id DESC LIMIT 1;
ROLLBACK;                                                  -- всё выше отменено
SELECT count(*) AS finished_attempts FROM test_attempts WHERE status = 'finished';

-- 20. EXPLAIN ANALYZE до и после индекса (на временной таблице из 200 000 строк).
CREATE TEMP TABLE demo_attempts AS
SELECT g AS id,
       (random() * 5000)::bigint + 1                   AS user_id,
       now() - random() * interval '365 days'          AS created_at,
       random() < 0.6                                  AS is_correct
  FROM generate_series(1, 200000) AS g;
ANALYZE demo_attempts;
-- до: Seq Scan по всей таблице + сортировка
EXPLAIN ANALYZE SELECT * FROM demo_attempts WHERE user_id = 42 ORDER BY created_at DESC LIMIT 20;
CREATE INDEX ix_demo_attempts_user_created ON demo_attempts (user_id, created_at DESC);
ANALYZE demo_attempts;
-- после: Index Scan, сортировка не нужна — индекс уже упорядочен
EXPLAIN ANALYZE SELECT * FROM demo_attempts WHERE user_id = 42 ORDER BY created_at DESC LIMIT 20;
DROP TABLE demo_attempts;
