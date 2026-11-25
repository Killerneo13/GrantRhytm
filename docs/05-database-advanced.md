# 5. База данных: продвинутые объекты

!!! info "Зачем это нужно"
    Таблицы можно сделать в любой СУБД. «Сильным» проект делают объекты, которые переносят правила и вычисления в саму базу: ограничения, индексы, представления, функции, триггеры и роли. Если правило записано в базе, его нельзя обойти никаким кодом — ни ошибкой в бэкенде, ни ручным запросом в pgAdmin.

## 5.1 ENUM-типы

ENUM — это тип с фиксированным списком значений. Файл `database/01_extensions_types.sql`:

```sql
CREATE TYPE user_role        AS ENUM ('student', 'admin');
CREATE TYPE difficulty_level AS ENUM ('easy', 'medium', 'hard');
CREATE TYPE question_type    AS ENUM ('mcq', 'spr');
CREATE TYPE module_variant   AS ENUM ('standard', 'easier', 'harder');
CREATE TYPE word_status      AS ENUM ('new', 'learning', 'review', 'mastered');
-- … всего 12 типов
```

**Зачем.** Колонка `difficulty difficulty_level` примет только три значения; `INSERT … 'medum'` упадёт с ошибкой `invalid input value for enum`. Значения ENUM хранятся компактно (4 байта) и упорядочены в порядке объявления: `'easy' < 'medium' < 'hard'`, поэтому `ORDER BY difficulty` сортирует по сложности, а не по алфавиту.

**Когда ENUM, а когда CHECK.** ENUM выбран там, где список используется в нескольких таблицах или функциях (`module_variant` — в модулях, шкале баллов и процедуре). Для `vocab_words.part_of_speech` хватило `CHECK (part_of_speech IN (…))`: список нужен в одной колонке. Минус ENUM: удалить значение из типа нельзя без пересоздания типа, добавить можно (`ALTER TYPE … ADD VALUE`).

## 5.2 CHECK-ограничения

CHECK — условие, которое должно быть истинным для каждой строки. Примеры из `02_tables.sql`:

```sql
target_score smallint CHECK (target_score BETWEEN 400 AND 1600 AND target_score % 10 = 0),
CONSTRAINT ck_questions_spr_answers CHECK (
    (qtype = 'spr' AND spr_answers IS NOT NULL AND cardinality(spr_answers) > 0)
    OR (qtype = 'mcq' AND spr_answers IS NULL)
),
CONSTRAINT ck_question_attempts_one_parent CHECK (num_nonnulls(session_id, test_module_attempt_id) <= 1),
CONSTRAINT ck_mock_test_modules_variant CHECK (
    (module_no = 1 AND variant = 'standard')
    OR (module_no = 2 AND variant IN ('easier', 'harder'))
),
```

- Ограничение может связывать **несколько колонок** одной строки (`qtype` и `spr_answers`).
- `num_nonnulls(a, b)` — встроенная функция PostgreSQL: сколько аргументов не `NULL`. Через неё удобно выразить «не больше одного родителя» или «либо буква, либо текст».
- Правила экзамена (модуль 1 всегда `standard`) записаны прямо в схеме — их невозможно нарушить.

## 5.3 Generated columns

Generated column — колонка, значение которой база вычисляет сама из других колонок той же строки. `STORED` значит, что результат хранится на диске (и его можно индексировать).

```sql
-- test_attempts
total_scaled smallint GENERATED ALWAYS AS (rw_scaled + math_scaled) STORED,

-- questions: поисковый вектор без HTML-тегов
search_tsv tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english'::regconfig,
              regexp_replace(stem_html, '<[^>]*>', ' ', 'g')), 'A')
    ||
    setweight(to_tsvector('english'::regconfig,
              regexp_replace(coalesce(stimulus_html, ''), '<[^>]*>', ' ', 'g')), 'B')
) STORED,
```

- `regexp_replace(…, '<[^>]*>', ' ', 'g')` заменяет каждый HTML-тег на пробел, чтобы в поиск не попали слова `table`, `span`.
- `setweight(…, 'A')` — слова из самого вопроса весят больше слов из пассажа; `ts_rank` учитывает веса.
- Выражение обязано быть **IMMUTABLE** (всегда давать один результат на одни входные данные). Поэтому конфигурация указана явно: `'english'::regconfig`; вариант `to_tsvector(text)` без конфигурации зависит от настройки сервера и в generated column запрещён.
- Записать значение в generated column вручную нельзя: `UPDATE test_attempts SET total_scaled = 1600` → ошибка.

## 5.4 Индексы

Индекс — отдельная упорядоченная структура, по которой база находит строки без перебора всей таблицы (как алфавитный указатель в конце книги). Цена индекса — место на диске и чуть более медленные `INSERT/UPDATE`. Поэтому индекс создаётся только под конкретный запрос.

### Какие индексы есть и зачем

| Индекс | Тип | Какой запрос ускоряет |
|---|---|---|
| PK и UNIQUE всех таблиц | B-tree | поиск по ключу, проверка уникальности (создаются автоматически) |
| `ix_*` по FK-колонкам (`ix_questions_skill`, `ix_bookmarks_question`, …) | B-tree | JOIN по внешнему ключу и проверка FK при удалении родителя |
| `ux_users_email_lower ON users (lower(email))` | B-tree, уникальный, по выражению | вход: `WHERE lower(email) = lower(:email)`; уникальность без учёта регистра |
| `ix_questions_active_skill_difficulty ON questions (skill_id, difficulty) WHERE is_active` | B-tree, **частичный** | фильтры банка вопросов и подбор вопросов для сессии |
| `ix_questions_search_tsv ON questions USING gin (search_tsv)` | GIN | полнотекстовый поиск `search_tsv @@ query` |
| `ux_answer_choices_one_correct ON answer_choices (question_id) WHERE is_correct` | уникальный частичный | бизнес-правило «один верный вариант» |
| `ix_question_attempts_user_created (user_id, created_at DESC)` | B-tree, составной | «последние попытки ученика», дашборд |
| `ix_question_attempts_user_question (user_id, question_id, created_at DESC)` | B-tree, составной | статус вопроса (последняя попытка), XP-триггер «первый правильный ответ» |
| `ix_question_attempts_question (question_id)` | B-tree | статистика по вопросу (`v_question_stats`) и FK |
| `ux_test_module_attempts_one_open (test_attempt_id) WHERE submitted_at IS NULL` | уникальный частичный | бизнес-правило «открыт максимум один модуль» |
| `ux_vocab_words_word_lower (lower(word))` | уникальный по выражению | слово без дублей в разном регистре; upsert при импорте словаря |
| `ix_vocab_words_word_trgm USING gin (word gin_trgm_ops)` | GIN trigram | нечёткий поиск слов |
| `ix_user_word_progress_user_due (user_id, due_at)` | B-tree | «слова к повторению» |
| `ix_xp_events_created (created_at)` | B-tree | недельный рейтинг |
| `ux_mv_leaderboard_weekly_user (user_id)` | уникальный | обязателен для `REFRESH … CONCURRENTLY` |

Порядок колонок в составном индексе важен: индекс `(user_id, created_at DESC)` помогает запросу `WHERE user_id = ? ORDER BY created_at DESC`, но не помогает запросу только по `created_at` — так же, как телефонная книга, упорядоченная по фамилии, не поможет найти человека по имени.

### EXPLAIN ANALYZE: до и после индекса

`EXPLAIN ANALYZE` выполняет запрос и показывает план: как база искала строки и сколько это заняло. Запрос 20 из `queries_demo.sql` делает временную таблицу на 200 000 попыток и сравнивает. Реальный вывод:

**До индекса** — полный перебор (Seq Scan) и сортировка:

```
Limit  (actual time=13.993..13.998 rows=20)
  ->  Sort  Sort Key: created_at DESC   Sort Method: top-N heapsort
        ->  Seq Scan on demo_attempts  (actual time=0.336..13.973 rows=41)
              Filter: (user_id = 42)
              Rows Removed by Filter: 199959
Execution Time: 14.013 ms
```

**После** `CREATE INDEX … (user_id, created_at DESC)`:

```
Limit  (actual time=0.023..0.052 rows=20)
  ->  Index Scan using ix_demo_attempts_user_created on demo_attempts
        Index Cond: (user_id = 42)
Execution Time: 0.065 ms
```

Время упало примерно в 200 раз: база больше не читает 199 959 лишних строк и не сортирует — строки в индексе уже лежат в нужном порядке.

Полнотекстовый поиск на 100 000 строк — тот же эффект с GIN-индексом:

```
-- без индекса
Seq Scan on big_q  Rows Removed by Filter: 99800   Execution Time: 19.238 ms
-- с GIN-индексом
Bitmap Index Scan on big_q_tsv_idx  ...            Execution Time: 0.711 ms
```

!!! warning "Почему на демо-данных база иногда не использует индекс"
    В таблице `questions` всего 74 строки — они помещаются на нескольких страницах диска, и прочитать их подряд дешевле, чем ходить в индекс. Планировщик PostgreSQL сам выбирает Seq Scan. Это нормально: индекс начнёт работать, когда данных станет больше. Чтобы на защите показать, что индекс *рабочий*, можно временно запретить полный перебор: `SET enable_seqscan = off;` — тогда в плане появится `Bitmap Index Scan on ix_questions_search_tsv` или `Index Scan using ix_questions_active_skill_difficulty`.

### Частичные индексы

Частичный индекс содержит только строки, подходящие под `WHERE`. Он меньше обычного и точно совпадает с частым условием запроса:

```sql
CREATE INDEX ix_questions_active_skill_difficulty
    ON questions (skill_id, difficulty) WHERE is_active;
```

Банк вопросов показывает только активные вопросы, поэтому скрытые (`is_active = false`) в индекс не попадают. План с этим индексом:

```
Index Scan using ix_questions_active_skill_difficulty on questions
  Index Cond: ((skill_id = 9) AND (difficulty = 'hard'::difficulty_level))
```

Уникальный частичный индекс — способ записать бизнес-правило: `UNIQUE (question_id) WHERE is_correct` («не больше одного верного варианта») и `UNIQUE (test_attempt_id) WHERE submitted_at IS NULL` («не больше одного открытого модуля»). Обычным `UNIQUE` такие правила не выразить.

## 5.5 Полнотекстовый и trigram-поиск

**Полнотекстовый поиск** ищет по смыслу слов, а не по точной подстроке. `to_tsvector('english', 'researchers studied birds')` превращает текст в набор *лексем* (основ слов): `'bird' 'research' 'studi'`. Поэтому запрос «study» найдёт и «studied», и «studies».

```sql
SELECT q.external_id, ts_rank(q.search_tsv, query) AS rank
  FROM questions q, websearch_to_tsquery('english', 'researchers study') AS query
 WHERE q.search_tsv @@ query           -- @@ = «вектор соответствует запросу»
 ORDER BY rank DESC;
```

`websearch_to_tsquery` понимает синтаксис как в поисковике: `"exact phrase"`, `-исключить`, `or`. Так устроен поиск в Question Bank (`GET /questions?q=…`).

**Trigram-поиск** (расширение `pg_trgm`) нужен для опечаток. Слово режется на тройки букв: `cat` → `"  c"`, `" ca"`, `"cat"`, `"at "`. Похожесть двух слов — доля общих триграмм (от 0 до 1):

```sql
SELECT word, similarity(word, 'ambigous') AS sim
  FROM vocab_words
 WHERE word % 'ambigous'               -- % = similarity выше порога (0.3 по умолчанию)
 ORDER BY sim DESC;
-- ambiguous | 0.58
```

Индекс `gin (word gin_trgm_ops)` позволяет искать `%` без перебора: план показывает `Bitmap Index Scan on ix_vocab_words_word_trgm`.

## 5.6 Представления (VIEW) и материализованное представление

**VIEW** — сохранённый под именем `SELECT`. Данных не хранит: каждый раз при обращении выполняется заново, поэтому всегда показывает свежие данные. Бэкенд пишет короткий запрос к представлению, а сложная логика живёт в одном месте — в `05_views.sql`.

| Представление | Что считает | Ключевая техника |
|---|---|---|
| `v_question_stats` | попытки, доля правильных, среднее время по вопросу | `LEFT JOIN` + `count(…) FILTER (WHERE …)` |
| `v_user_skill_accuracy` | точность ученика по разделу, домену и навыку | `GROUP BY GROUPING SETS` |
| `v_user_daily_activity` | вопросы, слова и XP по дням в поясе ученика | `UNION ALL` + `AT TIME ZONE` |
| `v_user_question_last_attempt` | последняя попытка по каждому вопросу | `DISTINCT ON` |
| `v_user_mistakes` | вопросы, где последняя попытка неверна | представление поверх представления |

**GROUPING SETS** — несколько группировок в одном запросе:

```sql
GROUP BY GROUPING SETS (
    (a.user_id, sec.id, sec.code),                                   -- по разделу
    (a.user_id, sec.id, sec.code, d.id, d.code, d.name),             -- по домену
    (a.user_id, sec.id, sec.code, d.id, d.code, d.name, sk.id, ...)  -- по навыку
)
```

Функция `GROUPING(sk.id)` возвращает 1, если колонка «свёрнута» в этой строке. По ней колонка `level` получает значение `'section'`, `'domain'` или `'skill'`. Дашборду нужны все три уровня — он получает их одним запросом.

**DISTINCT ON** — особенность PostgreSQL: «из каждой группы оставь первую строку в порядке ORDER BY».

```sql
SELECT DISTINCT ON (a.user_id, a.question_id) a.user_id, a.question_id, a.is_correct, ...
  FROM question_attempts a
 ORDER BY a.user_id, a.question_id, a.created_at DESC, a.id DESC;
```

Для каждой пары (ученик, вопрос) остаётся самая свежая попытка. `v_user_mistakes` берёт из неё строки с `NOT is_correct` — это и есть журнал ошибок: если ученик потом ответил верно, вопрос из журнала уходит автоматически.

**MATERIALIZED VIEW** хранит результат на диске, как таблица. Читать его быстро, но данные обновляются только по команде `REFRESH MATERIALIZED VIEW`.

```sql
CREATE MATERIALIZED VIEW mv_leaderboard_weekly AS
WITH week AS (
    SELECT date_trunc('week', now() AT TIME ZONE 'Asia/Almaty') AT TIME ZONE 'Asia/Almaty' AS starts_at
)
SELECT u.id AS user_id, u.full_name, u.xp AS total_xp,
       coalesce(sum(e.points), 0)::integer                    AS weekly_xp,
       rank() OVER (ORDER BY coalesce(sum(e.points), 0) DESC) AS rank,
       ...
  FROM users u
  LEFT JOIN xp_events e ON e.user_id = u.id AND e.created_at >= (SELECT starts_at FROM week)
 WHERE u.role = 'student' AND u.is_active
 GROUP BY u.id, u.full_name, u.xp;

CREATE UNIQUE INDEX ux_mv_leaderboard_weekly_user ON mv_leaderboard_weekly (user_id);
```

- `date_trunc('week', …)` — начало недели (понедельник 00:00) по времени Алматы; второе `AT TIME ZONE` превращает локальное время обратно в момент UTC.
- `rank()` — оконная функция: при равенстве XP два ученика делят место, следующее место пропускается (1, 2, 2, 4).
- `REFRESH MATERIALIZED VIEW CONCURRENTLY` пересчитывает рейтинг, **не блокируя читателей**. Для этого обязателен уникальный индекс: по нему PostgreSQL сравнивает старую и новую версии и меняет только отличающиеся строки.

| | VIEW | MATERIALIZED VIEW |
|---|---|---|
| Хранит данные | нет | да |
| Свежесть | всегда актуален | на момент последнего `REFRESH` |
| Скорость чтения | как у исходного запроса | как у таблицы |
| Индексы | нельзя | можно |
| В проекте | статистика, ошибки, активность | недельный рейтинг |

Рейтинг обновляется: в конце `08_seed_demo.sql`, по кнопке в админке (`POST /admin/leaderboard/refresh`) и автоматически при открытии `/leaderboard`, если данные старше 5 минут.

## 5.7 Функции и процедура

Все функции лежат в `04_functions_triggers.sql`. У каждой, кто обращается к таблицам, задано `SET search_path = sat, public`: функция находит свои таблицы, даже если её вызвал пользователь с другим `search_path`. (Эту ошибку нашла проверка фазы 1: без `SET search_path` триггер падал с `relation "question_attempts" does not exist` при вызове от `sat_app`.)

### fn_award_xp — единая точка начисления XP

```sql
CREATE OR REPLACE FUNCTION fn_award_xp(p_user_id bigint, p_reason xp_reason,
                                       p_points integer, p_at timestamptz DEFAULT now())
RETURNS integer LANGUAGE plpgsql SET search_path = sat, public AS $$
BEGIN
    IF p_points IS NULL OR p_points = 0 THEN
        RETURN 0;
    END IF;
    INSERT INTO xp_events (user_id, reason, points, created_at)   -- 1) событие в журнал
    VALUES (p_user_id, p_reason, p_points, p_at);
    UPDATE users SET xp = greatest(0, xp + p_points) WHERE id = p_user_id;  -- 2) сумма
    RETURN p_points;
END;
$$;
```

XP начисляют триггер (правильный ответ), бэкенд (сессия +20, слово +2) и процедура (тест +100), но все через эту функцию. Поэтому `users.xp` всегда равен сумме `xp_events.points`.

### fn_scaled_score — процент → балл

```sql
CREATE OR REPLACE FUNCTION fn_scaled_score(p_section_id integer, p_variant module_variant, p_percent numeric)
RETURNS smallint LANGUAGE plpgsql STABLE ...
DECLARE
    v_percent smallint := greatest(0, least(100, round(coalesce(p_percent, 0))))::smallint;
BEGIN
    IF p_variant NOT IN ('easier', 'harder') THEN
        RAISE EXCEPTION 'fn_scaled_score: module 2 variant must be easier or harder, got %', p_variant;
    END IF;
    SELECT sc.scaled_score INTO v_score FROM score_conversion sc
     WHERE sc.section_id = p_section_id AND sc.module2_variant = p_variant AND sc.percent_correct = v_percent;
    ...
```

`STABLE` сообщает планировщику, что внутри одного запроса функция с теми же аргументами вернёт тот же результат (она только читает таблицу). Процент округляется и зажимается в 0…100, поэтому функция никогда не ищет несуществующую строку.

### fn_user_streak — серия дней через «gaps and islands»

Задача: сколько дней подряд ученик занимается. Метод «острова и промежутки»: пронумеруем активные дни по порядку; у дней, идущих подряд, разность «дата − номер» одинакова.

| day | row_number | day − row_number | остров |
|---|---|---|---|
| 10 ноября | 1 | 9 ноября | A |
| 11 ноября | 2 | 9 ноября | A |
| 12 ноября | 3 | 9 ноября | A |
| 14 ноября | 4 | 10 ноября | B |
| 15 ноября | 5 | 10 ноября | B |

```sql
WITH user_tz AS (SELECT u.timezone FROM users u WHERE u.id = p_user_id),
active_days AS (                                   -- дни с ответами или повторениями слов
    SELECT (a.created_at AT TIME ZONE t.timezone)::date AS day
      FROM question_attempts a CROSS JOIN user_tz t
     WHERE a.user_id = p_user_id AND num_nonnulls(a.selected_label, a.spr_response) = 1
    UNION
    SELECT (r.reviewed_at AT TIME ZONE t.timezone)::date FROM vocab_reviews r CROSS JOIN user_tz t
     WHERE r.user_id = p_user_id
),
islands AS (
    SELECT day, day - (row_number() OVER (ORDER BY day))::integer AS island FROM active_days
),
streaks AS (
    SELECT max(day) AS last_day, count(*)::integer AS length FROM islands GROUP BY island
)
SELECT coalesce((SELECT s.length FROM streaks s CROSS JOIN user_tz t
                  WHERE s.last_day >= (now() AT TIME ZONE t.timezone)::date - 1
                  ORDER BY s.last_day DESC LIMIT 1), 0);
```

- `AT TIME ZONE t.timezone` переводит момент UTC в местное время ученика, `::date` берёт дату. Ответ в 01:00 по Алматы (20:00 UTC предыдущего дня) засчитывается в правильный день.
- Серия «жива», если последний активный день — сегодня или вчера: ученик, который ещё не занимался сегодня утром, не теряет серию.
- Пример расчёта по календарю — в главе 10.

### finish_test_attempt — процедура завершения теста

Процедура (`PROCEDURE`) отличается от функции тем, что ничего не возвращает и вызывается через `CALL`. Бэкенд выполняет `CALL finish_test_attempt(:id)`.

```sql
SELECT * INTO v_attempt FROM test_attempts WHERE id = p_attempt_id FOR UPDATE;   -- 1
...
UPDATE test_module_attempts tma                                                   -- 2
   SET submitted_at  = coalesce(tma.submitted_at, greatest(p_finished_at, tma.started_at)),
       correct_count = (SELECT count(*) FROM question_attempts qa
                         WHERE qa.test_module_attempt_id = tma.id AND qa.is_correct)
 WHERE tma.test_attempt_id = p_attempt_id;

FOR v_section IN SELECT DISTINCT m.section_id, s.code FROM mock_test_modules m ... LOOP   -- 3
    -- какой вариант модуля 2 ученик проходил (не дошёл → 'easier')
    -- v_total: вопросов в модуле 1 + в пройденном варианте модуля 2
    -- v_correct: сумма correct_count по модулям раздела
    v_scaled := fn_scaled_score(v_section.section_id, v_variant, 100.0 * v_correct / v_total);
END LOOP;

UPDATE test_attempts SET status = 'finished', finished_at = ..., rw_scaled = v_rw, math_scaled = v_math
 WHERE id = p_attempt_id;                                                          -- 4
PERFORM fn_award_xp(v_attempt.user_id, 'test_completed', 100, p_finished_at);     -- 5
```

1. `FOR UPDATE` блокирует строку попытки: если пользователь дважды нажмёт «Finish», второй вызов дождётся первого и получит ошибку «already finished», а не начислит XP повторно.
2. Все модули закрываются, `correct_count` пересчитывается из ответов.
3. Для каждого раздела — процент правильных и балл по шкале.
4. Баллы записываются; `total_scaled` посчитает generated column.
5. +100 XP.

Всё это — **одна транзакция**: если на любом шаге ошибка, откатится всё (баллы, статус и XP).

## 5.8 Триггеры

Триггер — функция, которую база запускает сама при `INSERT`, `UPDATE` или `DELETE`.

### updated_at

```sql
CREATE OR REPLACE FUNCTION fn_set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();   -- NEW — новая версия строки, её можно менять в BEFORE-триггере
    RETURN NEW;                -- вернуть строку, которая будет записана
END;
$$;
CREATE TRIGGER trg_questions_updated_at BEFORE UPDATE ON questions
    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
```

`BEFORE` — триггер срабатывает до записи и может изменить строку. Одна функция подключена к пяти таблицам: `users`, `questions`, `vocab_words`, `lessons`, `question_notes`.

### Начисление XP за правильный ответ

```sql
CREATE TRIGGER trg_question_attempts_xp
AFTER INSERT ON question_attempts
FOR EACH ROW
WHEN (NEW.is_correct AND NEW.test_module_attempt_id IS NULL)   -- только верные ответы вне тестов
EXECUTE FUNCTION fn_award_xp_for_attempt();
```

Построчно функция `fn_award_xp_for_attempt`:

1. `IF EXISTS (SELECT 1 FROM question_attempts a WHERE a.user_id = NEW.user_id AND a.question_id = NEW.question_id AND a.is_correct AND a.test_module_attempt_id IS NULL AND a.id < NEW.id) THEN RETURN NULL;` — если ученик уже решал этот вопрос верно, XP не даём. Иначе один лёгкий вопрос можно было бы «фармить» бесконечно. Условие `a.id < NEW.id` корректно работает, даже если одним `INSERT` вставлено несколько строк.
2. `SELECT CASE q.difficulty WHEN 'easy' THEN 10 WHEN 'medium' THEN 15 WHEN 'hard' THEN 20 END INTO v_points …` — очки по сложности.
3. `PERFORM fn_award_xp(NEW.user_id, 'correct_answer', v_points, NEW.created_at);` — событие датируется временем ответа (важно для сидов с историей).
4. `RETURN NULL;` — у `AFTER`-триггера возвращаемое значение не используется.

`WHEN (…)` в определении триггера — фильтр: для неверных ответов функция даже не вызывается.

### Аудит вопросов

```sql
CREATE OR REPLACE FUNCTION fn_question_audit() RETURNS trigger ... AS $$
DECLARE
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
    ELSE
        INSERT INTO question_audit (question_id, action, changed_by, old_data)
        VALUES (OLD.id, 'D', v_user_id, to_jsonb(OLD) - 'search_tsv');
        RETURN OLD;
    END IF;
END;
$$;
CREATE TRIGGER trg_questions_audit AFTER INSERT OR UPDATE OR DELETE ON questions
    FOR EACH ROW EXECUTE FUNCTION fn_question_audit();
```

- `TG_OP` — какая операция вызвала триггер.
- `to_jsonb(NEW)` превращает строку целиком в JSON; `- 'search_tsv'` убирает из него громоздкий поисковый вектор.
- **Кто изменил.** База не знает, какой человек сидит за сайтом: бэкенд подключается как `sat_app`. Поэтому в транзакции админского изменения бэкенд выполняет `SELECT set_config('app.user_id', '1', true)` — это то же самое, что `SET LOCAL app.user_id = '1'`, но с параметром (защита от SQL-инъекций). `true` означает «только до конца транзакции». Триггер читает значение через `current_setting('app.user_id', true)`; второй аргумент `true` — «вернуть NULL, если параметр не задан» (например, при сидах).

Проверка из фазы 1 (`python -m scripts.verify_db`):

```
=== 3. Audit trigger (as sat_app, SET LOCAL app.user_id) ===
  question_audit: action=U, changed_by=1, difficulty easy → hard
```

## 5.9 Роли и права

Файл `06_roles.sql` реализует принцип минимальных привилегий: каждый получает только те права, без которых не может работать.

```sql
REVOKE ALL ON SCHEMA sat FROM PUBLIC;
GRANT USAGE ON SCHEMA sat TO sat_app, sat_readonly;          -- видеть объекты, но не создавать

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA sat TO sat_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA sat TO sat_app;
REVOKE INSERT, UPDATE, DELETE ON sections, domains, skills, score_conversion FROM sat_app;
REVOKE UPDATE, DELETE ON question_audit FROM sat_app;         -- аудит нельзя переписать
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA sat TO sat_app;

GRANT SELECT ON ALL TABLES IN SCHEMA sat TO sat_readonly;
REVOKE SELECT ON users, refresh_tokens FROM sat_readonly;
GRANT SELECT (id, full_name, role, ...) ON users TO sat_readonly;   -- права на колонки
```

| Действие | postgres | sat_app (backend) | sat_readonly (аналитика) |
|---|---|---|---|
| `CREATE/DROP TABLE` | ✓ | ✗ `must be owner of table` | ✗ |
| `SELECT/INSERT/UPDATE/DELETE` в обычных таблицах | ✓ | ✓ | только `SELECT` |
| менять справочники и шкалу | ✓ | ✗ | ✗ |
| `UPDATE/DELETE question_audit` | ✓ | ✗ | ✗ |
| читать `users.password_hash` | ✓ | ✓ (нужно для входа) | ✗ (права на колонки) |
| `refresh_leaderboard()` | ✓ | ✓ через `SECURITY DEFINER` | ✗ |

Почему это важно: если в бэкенде найдут SQL-инъекцию, атакующий получит права `sat_app` — он не сможет удалить таблицы, подделать журнал аудита или поменять шкалу баллов.

**SECURITY DEFINER.** Обновить материализованное представление может только его владелец (`postgres`). Функция `refresh_leaderboard()` объявлена `SECURITY DEFINER` — она выполняется с правами владельца функции, поэтому `sat_app` может её вызвать, не получая никаких других прав. Обязательная защита: `SET search_path = sat, public, pg_temp` (злоумышленник не подсунет свою таблицу с тем же именем через временную схему) и `REVOKE ALL ON FUNCTION refresh_leaderboard() FROM PUBLIC` + `GRANT EXECUTE … TO sat_app`.

`ALTER ROLE sat_app SET search_path = sat, public;` — при подключении под этой ролью можно писать `users` вместо `sat.users`.

## 5.10 Транзакции

Транзакция — группа команд, которая выполняется целиком или не выполняется вовсе. PostgreSQL гарантирует свойства **ACID**:

- **A**tomicity (атомарность): в `finish_test_attempt` баллы, статус и XP записываются вместе или не записываются вовсе;
- **C**onsistency (согласованность): после транзакции все ограничения (CHECK, FK, UNIQUE) выполняются;
- **I**solation (изолированность): параллельные транзакции не видят незавершённых изменений друг друга; `FOR UPDATE` блокирует строку от одновременного изменения;
- **D**urability (надёжность): после `COMMIT` данные не пропадут даже при сбое питания (журнал WAL).

Где транзакции в проекте:

| Место | Что объединено |
|---|---|
| `POST /questions/{id}/check` | запись попытки + триггер XP |
| `POST /test-attempts/{id}/finish` | `CALL finish_test_attempt` |
| `POST /admin/questions` | `set_config('app.user_id')` + вопрос + варианты + аудит |
| импорт CSV (commit) | все строки файла: либо весь файл, либо ничего |
| `scripts/verify_db.py` | проверки выполняются и откатываются `ROLLBACK` |

Пример из `queries_demo.sql` (запрос 19): `BEGIN; … CALL finish_test_attempt(…); … UPDATE questions …; ROLLBACK;` — после `ROLLBACK` все изменения исчезают.

## 5.11 Нормализация

Нормализация — разбиение данных на таблицы так, чтобы каждый факт хранился в одном месте. Это избавляет от противоречий (когда один и тот же факт записан в двух местах по-разному).

**1НФ — атомарные значения, нет повторяющихся групп.** Варианты ответа вынесены в `answer_choices`, а не лежат колонками `choice_a, choice_b, …` или строкой `"A|B|C|D"` в `questions`. Поэтому легко найти верный вариант (`WHERE is_correct`) и наложить на него уникальный индекс.

**2НФ — каждая неключевая колонка зависит от всего составного ключа.** В `practice_session_items` ключ `(session_id, position)`; колонка `question_id` зависит от пары целиком. А, например, `user_id` зависит только от `session_id` — поэтому он лежит в `practice_sessions`, а не в `practice_session_items`.

**3НФ — нет транзитивных зависимостей (неключевое не зависит от неключевого).** Название домена зависит от навыка через `domain_id`, поэтому в `questions` хранится только `skill_id`, а не `skill_name` и `domain_name`. Переименование навыка — одна строка в `skills`.

### Сознательная денормализация

| Где | Что дублируется | Почему так лучше |
|---|---|---|
| `users.xp` | сумма `xp_events.points` | XP показывается на каждой странице; суммировать сотни событий каждый раз дорого. Согласованность гарантирует то, что XP меняется только через `fn_award_xp`, где обе записи делаются в одной транзакции |
| `practice_sessions.filters jsonb` | снимок фильтров | фильтры нужны только «для истории», их состав может меняться, JOIN по ним не делается. Отдельные таблицы под каждый фильтр усложнили бы схему без пользы |
| `practice_sessions.correct_count`, `test_module_attempts.correct_count` | число верных ответов | считается один раз при завершении; список сессий не пересчитывает попытки |
| `mv_leaderboard_weekly` | недельные суммы XP | кэш тяжёлого запроса, обновляется по команде |
| `questions.search_tsv` | текст вопроса в виде вектора | generated column — дублирование, которое база поддерживает сама |

## Проверь себя

??? question "1. Чем VIEW отличается от MATERIALIZED VIEW и почему рейтинг сделан материализованным?"
    VIEW не хранит данных и пересчитывается при каждом обращении — всегда свежий. MATERIALIZED VIEW хранит результат и обновляется командой `REFRESH`. Рейтинг суммирует XP всех учеников за неделю — это тяжёлый запрос, а точность до секунды не нужна. Поэтому он материализован и обновляется раз в несколько минут, причём `CONCURRENTLY`, чтобы не блокировать читателей.

??? question "2. Что будет без индекса `ix_question_attempts_user_created`?"
    Запрос «последние попытки ученика» будет читать всю таблицу `question_attempts` (Seq Scan) и сортировать результат. На демо-данных разницы не видно, но на 200 000 строк время растёт с 0,07 мс до 14 мс (запрос 20). С индексом база сразу находит строки ученика в нужном порядке.

??? question "3. Как триггер аудита узнаёт, какой админ изменил вопрос, если backend подключается одной ролью sat_app?"
    Бэкенд в начале транзакции выполняет `set_config('app.user_id', '<id>', true)` (эквивалент `SET LOCAL`). Триггер читает значение через `current_setting('app.user_id', true)`. Параметр живёт только до конца транзакции, поэтому не «перетекает» в чужие запросы.

??? question "4. Зачем у `refresh_leaderboard()` указано `SECURITY DEFINER` и `SET search_path`?"
    `REFRESH MATERIALIZED VIEW` может выполнить только владелец представления. `SECURITY DEFINER` запускает функцию с правами владельца, поэтому `sat_app` может обновить рейтинг, не имея прав владельца. Фиксированный `search_path` не даёт подменить объекты через другую схему.

??? question "5. Почему `users.xp` — допустимая денормализация?"
    XP нужен почти на каждой странице, а считать сумму событий каждый раз дорого. Риск рассогласования снят тем, что XP меняется только функцией `fn_award_xp`, которая в одной транзакции добавляет событие и увеличивает сумму.
