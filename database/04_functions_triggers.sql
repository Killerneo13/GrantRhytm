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
