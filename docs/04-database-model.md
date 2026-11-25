# 4. База данных: модель данных

!!! info "Зачем это нужно"
    База данных — главная часть проекта: все страницы сайта только показывают то, что лежит в таблицах схемы `sat`. В этой главе разобрана каждая таблица: зачем она нужна, какие в ней колонки, почему выбран именно такой тип и что произойдёт со строками при удалении «родителя». На защите почти все вопросы будут отсюда.

Все объекты лежат в отдельной **схеме** `sat` (схема — это «папка» внутри базы). Источник истины — файлы в папке `database/`:

| Файл | Что внутри |
|---|---|
| `00_reset.sql` | `DROP SCHEMA sat CASCADE; CREATE SCHEMA sat;` — чистый старт |
| `01_extensions_types.sql` | расширения `pg_trgm`, `pgcrypto` и 12 ENUM-типов |
| `02_tables.sql` | 29 таблиц с первичными и внешними ключами и CHECK-ограничениями |
| `03_indexes.sql` | индексы (кроме тех, что создаются автоматически для PK и UNIQUE) |
| `04_functions_triggers.sql` | функции, процедура `finish_test_attempt`, триггеры |
| `05_views.sql` | 5 представлений и материализованное представление рейтинга |
| `06_roles.sql` | роли `sat_app`, `sat_readonly` и права |
| `07_seed_reference.sql` | разделы, домены, 29 навыков, таблица перевода баллов |
| `08_seed_demo.sql` | демо-пользователи, 74 вопроса, тест, 150 слов, уроки, история |

## 4.1 Общая ER-диаграмма

ER-диаграмма (Entity–Relationship, «сущность–связь») показывает таблицы и связи между ними. Обозначения: `||--o{` — «один ко многим» (у одного раздела много доменов), `||--o|` — «один к нулю или одному».

```mermaid
erDiagram
    sections ||--o{ domains : has
    domains ||--o{ skills : has
    skills ||--o{ questions : classifies
    skills |o--o{ lessons : "taught in"
    questions ||--o{ answer_choices : has
    sections ||--o{ score_conversion : "scale for"

    users ||--o{ refresh_tokens : owns
    users ||--o{ practice_sessions : starts
    practice_sessions ||--o{ practice_session_items : contains
    questions ||--o{ practice_session_items : "used in"
    users ||--o{ question_attempts : answers
    questions ||--o{ question_attempts : "answered in"
    practice_sessions |o--o{ question_attempts : groups
    test_module_attempts |o--o{ question_attempts : groups
    users ||--o{ bookmarks : saves
    questions ||--o{ bookmarks : "saved as"
    users ||--o{ question_notes : writes
    questions ||--o{ question_notes : "noted in"

    mock_tests ||--o{ mock_test_modules : has
    sections ||--o{ mock_test_modules : "section of"
    mock_test_modules ||--o{ mock_test_module_questions : contains
    questions ||--o{ mock_test_module_questions : "used in"
    users ||--o{ test_attempts : takes
    mock_tests ||--o{ test_attempts : "taken as"
    test_attempts ||--o{ test_module_attempts : has
    mock_test_modules ||--o{ test_module_attempts : "taken as"

    vocab_lists ||--o{ vocab_list_words : contains
    vocab_words ||--o{ vocab_list_words : "listed in"
    users ||--o{ user_word_progress : learns
    vocab_words ||--o{ user_word_progress : "learned as"
    users ||--o{ vocab_reviews : reviews
    vocab_words ||--o{ vocab_reviews : "reviewed in"

    lessons ||--o{ lesson_questions : contains
    questions ||--o{ lesson_questions : "used in"
    users ||--o{ xp_events : earns
    users |o--o{ import_jobs : runs
    users |o--o{ question_audit : "changed by"
```

Таблицы удобно делить на пять модулей. Ниже каждый модуль разобран отдельно.

## 4.2 Модуль «Справочник навыков»

```mermaid
erDiagram
    sections ||--o{ domains : has
    domains ||--o{ skills : has
    sections ||--o{ score_conversion : "scale for"
    sections {
        smallint id PK
        varchar code UK "RW | MATH"
        varchar name
        smallint sort_order
    }
    domains {
        smallint id PK
        smallint section_id FK
        varchar code UK
        varchar name
        numeric exam_weight "0..1"
        smallint sort_order
    }
    skills {
        smallint id PK
        smallint domain_id FK
        varchar code UK
        varchar name
        text description
        smallint sort_order
    }
    score_conversion {
        smallint section_id PK,FK
        module_variant module2_variant PK
        smallint percent_correct PK "0..100"
        smallint scaled_score "200..800"
    }
```

### sections — разделы SAT

**Назначение.** Два раздела экзамена: Reading and Writing и Math. Таблица маленькая, но на неё ссылаются домены, модули тестов и шкала баллов.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `id` | `smallint` | PK, `GENERATED ALWAYS AS IDENTITY` | разделов два, `smallint` (2 байта) хватит с запасом; IDENTITY — стандарт SQL вместо устаревшего `serial` |
| `code` | `varchar(8)` | `NOT NULL UNIQUE`, `CHECK (code ~ '^[A-Z]+$')` | короткий код для кода программы и URL: `RW`, `MATH` |
| `name` | `varchar(64)` | `NOT NULL` | название для интерфейса |
| `sort_order` | `smallint` | `DEFAULT 0` | порядок показа (R&W всегда первым) |

**Связи.** Родитель для `domains`, `mock_test_modules`, `score_conversion`.

| id | code | name | sort_order |
|---|---|---|---|
| 1 | RW | Reading and Writing | 1 |
| 2 | MATH | Math | 2 |

### domains — домены (области содержания)

**Назначение.** По 4 домена в каждом разделе (Information and Ideas, Algebra и т.д.). Колонка `exam_weight` — примерная доля вопросов домена на реальном экзамене; её используют учебный план и сборщик теста `build_mock_test.py`.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `id` | `smallint` | PK, IDENTITY | |
| `section_id` | `smallint` | `NOT NULL`, FK → `sections`, `ON DELETE RESTRICT` | раздел нельзя удалить, пока у него есть домены |
| `code` | `varchar(8)` | `NOT NULL UNIQUE` | `INI`, `CAS`, `ALG`, `PSDA`… |
| `name` | `varchar(80)` | `NOT NULL`, `UNIQUE (section_id, name)` | название уникально внутри раздела |
| `exam_weight` | `numeric(4,3)` | `CHECK (exam_weight > 0 AND exam_weight <= 1)` | `numeric` хранит десятичную дробь точно (0.260), без ошибок округления, как у `float` |
| `sort_order` | `smallint` | `DEFAULT 0` | |

| id | section_id | code | name | exam_weight |
|---|---|---|---|---|
| 1 | 1 | INI | Information and Ideas | 0.260 |
| 5 | 2 | ALG | Algebra | 0.350 |
| 7 | 2 | PSDA | Problem-Solving and Data Analysis | 0.150 |

### skills — 29 навыков Digital SAT

**Назначение.** Официальная классификация: 10 навыков в R&W и 19 в Math. Каждый вопрос привязан ровно к одному навыку — на этом построены фильтры банка, тепловая карта и поиск слабых мест.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `id` | `smallint` | PK, IDENTITY | |
| `domain_id` | `smallint` | `NOT NULL`, FK → `domains`, `ON DELETE RESTRICT` | |
| `code` | `varchar(12)` | `NOT NULL UNIQUE`, `CHECK (code ~ '^[A-Z0-9]+$')` | `BOU`, `WIC`, `LIN1`… — по коду навык ищет импорт CSV |
| `name` | `varchar(120)` | `NOT NULL`, `UNIQUE (domain_id, name)` | |
| `description` | `text` | | одна фраза для подсказки в интерфейсе |
| `sort_order` | `smallint` | | официальный порядок 1…29 |

| id | domain_id | code | name |
|---|---|---|---|
| 1 | 1 | CID | Central Ideas and Details |
| 9 | 4 | BOU | Boundaries |
| 11 | 5 | LIN1 | Linear equations in one variable |

### score_conversion — шкала «% правильных → балл»

**Назначение.** Таблица перевода доли правильных ответов раздела в балл 200–800. Для каждого раздела и каждого варианта модуля 2 (`easier`/`harder`) — 101 строка (0…100 %), всего 404 строки. **Это приблизительная оценка, а не официальная шкала College Board.**

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `section_id` | `smallint` | часть PK, FK → `sections`, `ON DELETE CASCADE` | шкала не имеет смысла без раздела |
| `module2_variant` | `module_variant` | часть PK, `CHECK (module2_variant IN ('easier','harder'))` | `standard` бывает только у модуля 1 |
| `percent_correct` | `smallint` | часть PK, `CHECK 0..100` | целый процент |
| `scaled_score` | `smallint` | `CHECK (scaled_score BETWEEN 200 AND 800 AND scaled_score % 10 = 0)` | реальные баллы SAT всегда кратны 10 |

Составной первичный ключ `(section_id, module2_variant, percent_correct)` сам по себе гарантирует, что для одной комбинации нет двух баллов. Таблица заполняется одной командой `INSERT … SELECT … generate_series(0, 100)` по формуле (глава 10).

| section_id | module2_variant | percent_correct | scaled_score |
|---|---|---|---|
| 1 | easier | 75 | 530 |
| 1 | harder | 75 | 670 |
| 1 | harder | 100 | 800 |

## 4.3 Модуль «Пользователи и банк вопросов»

```mermaid
erDiagram
    users ||--o{ refresh_tokens : owns
    skills ||--o{ questions : classifies
    questions ||--o{ answer_choices : has
    users {
        bigint id PK
        varchar email "unique lower(email)"
        text password_hash
        varchar full_name
        user_role role
        smallint current_score
        smallint target_score
        date sat_date
        varchar timezone
        integer xp
        boolean is_active
    }
    refresh_tokens {
        bigint id PK
        bigint user_id FK
        char token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
    }
    questions {
        bigint id PK
        varchar external_id UK
        smallint skill_id FK
        difficulty_level difficulty
        question_type qtype
        text stimulus_html
        text stem_html
        text explanation_html
        text_array spr_answers
        question_source source
        boolean is_active
        tsvector search_tsv "GENERATED"
    }
    answer_choices {
        bigint id PK
        bigint question_id FK
        char label "A-D"
        text content_html
        boolean is_correct
    }
```

### users — ученики и администраторы

**Назначение.** Учётная запись, цель (балл и дата SAT) и сумма XP. По `role` бэкенд решает, пускать ли в админку.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `id` | `bigint` | PK, IDENTITY | пользователей может быть много; `bigint` не переполнится |
| `email` | `varchar(254)` | `NOT NULL`, `CHECK` по шаблону `x@y.z`, уникальный индекс `lower(email)` | 254 — максимальная длина адреса по стандарту; уникальность без учёта регистра: `Ann@x.kz` = `ann@x.kz` |
| `password_hash` | `text` | `NOT NULL` | хранится только bcrypt-хеш (`$2b$12$…`), пароля в базе нет |
| `full_name` | `varchar(100)` | `CHECK (length(btrim(full_name)) > 0)` | имя не может быть пустым или из пробелов |
| `role` | `user_role` (ENUM) | `DEFAULT 'student'` | только `student` или `admin` |
| `current_score`, `target_score` | `smallint` | `CHECK (… BETWEEN 400 AND 1600 AND … % 10 = 0)` | итоговый балл SAT всегда 400–1600 и кратен 10 |
| `sat_date` | `date` | | дата экзамена без времени — для обратного отсчёта и учебного плана |
| `goal_text` | `varchar(200)` | | «цель в одном предложении» из анкеты |
| `timezone` | `varchar(64)` | `DEFAULT 'Asia/Almaty'` | имя пояса IANA; нужно, чтобы «день» в стрике и календаре был днём ученика |
| `xp` | `integer` | `CHECK (xp >= 0)` | **денормализованная** сумма `xp_events.points` (глава 5) |
| `is_active` | `boolean` | `DEFAULT true` | админ может заблокировать вход, не удаляя историю |
| `created_at`, `updated_at`, `last_login_at` | `timestamptz` | | `timestamptz` хранит момент времени в UTC и корректно переводится в любой пояс |

| id | email | full_name | role | target_score | sat_date | xp |
|---|---|---|---|---|---|---|
| 1 | admin@example.com | Qadam Admin | admin | — | — | 0 |
| 2 | student@example.com | Aliya Serikova | student | 1400 | через 56 дней | ≈1665 |
| 3 | aruzhan@example.com | Aruzhan Bekova | student | 1450 | через 35 дней | ≈1410 |

### refresh_tokens — долгоживущие токены входа

**Назначение.** Когда ученик входит на сайт, сервер выдаёт короткий access-токен (30 минут) и длинный refresh-токен (14 дней). Сам refresh-токен лежит только в httpOnly-cookie браузера, а в базе — его SHA-256-хеш. Так даже утечка таблицы не даёт войти от имени ученика. `revoked_at` позволяет «отозвать» токен при выходе или смене пароля.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id` | `bigint` | FK → `users`, `ON DELETE CASCADE` | токены удалённого пользователя не нужны |
| `token_hash` | `char(64)` | `NOT NULL UNIQUE` | SHA-256 в hex — ровно 64 символа, поэтому `char(64)` |
| `expires_at` | `timestamptz` | `CHECK (expires_at > created_at)` | |
| `revoked_at` | `timestamptz` | | `NULL` — токен действует |
| `user_agent` | `varchar(300)` | | браузер, из которого вошли (для отладки) |

| id | user_id | token_hash | expires_at | revoked_at |
|---|---|---|---|---|
| 1 | 2 | 9f2c…e1 (64 символа) | +14 дней | NULL |
| 2 | 2 | 1ab7…40 | +14 дней | время выхода |

### questions — банк вопросов

**Назначение.** Каждая строка — один вопрос: пассаж (`stimulus_html`), сам вопрос (`stem_html`), объяснение и метаданные. Варианты ответов MCQ вынесены в отдельную таблицу `answer_choices` (1НФ: в одной ячейке не хранится список).

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `external_id` | `varchar(40)` | `UNIQUE`, может быть `NULL` | ID из внешнего банка; ключ upsert при импорте CSV. В PostgreSQL несколько `NULL` в UNIQUE-колонке разрешены |
| `skill_id` | `smallint` | FK → `skills`, `ON DELETE RESTRICT` | нельзя удалить навык, к которому привязаны вопросы |
| `difficulty` | `difficulty_level` | | ENUM: `easy`/`medium`/`hard` |
| `qtype` | `question_type` | `DEFAULT 'mcq'` | `mcq` — выбор из 4 вариантов, `spr` — ученик вводит число |
| `stimulus_html`, `stem_html`, `explanation_html` | `text` | `stem_html` не пустой | `text` в PostgreSQL не медленнее `varchar` и без лимита длины; HTML санитайзится при импорте |
| `spr_answers` | `text[]` | `CHECK`: у SPR массив не пустой, у MCQ — `NULL` | у SPR бывает несколько верных записей (`3/10` и `0.3`) |
| `source` | `question_source` | | `collegeboard` / `original` / `admin` |
| `is_active` | `boolean` | | «мягкое удаление»: вопрос с историей не удаляют, а скрывают |
| `search_tsv` | `tsvector` | `GENERATED ALWAYS AS (…) STORED` | вектор для полнотекстового поиска, считается базой автоматически (глава 5) |

| id | external_id | skill_id | difficulty | qtype | spr_answers | source |
|---|---|---|---|---|---|---|
| 23 | QD-BOU-01 | 9 | easy | mcq | NULL | original |
| 34 | QD-LIN1-04 | 11 | hard | spr | {-3/2,-1.5} | original |
| 62 | QD-PROB-02 | 23 | easy | spr | {3/10,0.3} | original |

### answer_choices — варианты ответа

**Назначение.** Четыре варианта (A–D) для каждого MCQ-вопроса и пометка, какой из них верный.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `question_id` | `bigint` | FK → `questions`, `ON DELETE CASCADE` | варианты — часть вопроса и без него бессмысленны |
| `label` | `char(1)` | `CHECK (label IN ('A','B','C','D'))`, `UNIQUE (question_id, label)` | ровно одна буква; две «B» у одного вопроса невозможны |
| `content_html` | `text` | `NOT NULL` | |
| `is_correct` | `boolean` | частичный уникальный индекс `ux_answer_choices_one_correct (question_id) WHERE is_correct` | в каждом вопросе не больше одного верного варианта |

| id | question_id | label | content_html | is_correct |
|---|---|---|---|---|
| 89 | 23 | A | wild, researchers | false |
| 90 | 23 | B | wild; researchers | true |
| 91 | 23 | C | wild researchers | false |

## 4.4 Модуль «Практика и попытки»

```mermaid
erDiagram
    users ||--o{ practice_sessions : starts
    practice_sessions ||--o{ practice_session_items : contains
    questions ||--o{ practice_session_items : "used in"
    users ||--o{ question_attempts : answers
    questions ||--o{ question_attempts : "answered in"
    practice_sessions |o--o{ question_attempts : groups
    test_module_attempts |o--o{ question_attempts : groups
    users ||--o{ bookmarks : saves
    users ||--o{ question_notes : writes
    practice_sessions {
        bigint id PK
        bigint user_id FK
        session_mode mode
        jsonb filters
        smallint question_count
        integer time_limit_sec
        session_status status
        smallint correct_count
    }
    practice_session_items {
        bigint session_id PK,FK
        smallint position PK
        bigint question_id FK
    }
    question_attempts {
        bigint id PK
        bigint user_id FK
        bigint question_id FK
        bigint session_id FK "NULL"
        bigint test_module_attempt_id FK "NULL"
        char selected_label
        varchar spr_response
        boolean is_correct
        boolean is_flagged
        integer time_spent_ms
    }
    bookmarks {
        bigint user_id PK,FK
        bigint question_id PK,FK
    }
    question_notes {
        bigint user_id PK,FK
        bigint question_id PK,FK
        text body
    }
```

### practice_sessions — сессии практики

**Назначение.** Ученик нажимает «Start practice» в банке вопросов — создаётся сессия с выбранными фильтрами, числом вопросов, режимом и таймером.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id` | `bigint` | FK → `users`, `ON DELETE CASCADE` | |
| `mode` | `session_mode` | | `practice` — ответ сразу; `timed` — результат после finish; `mistakes_review` — работа над ошибками |
| `filters` | `jsonb` | `CHECK (jsonb_typeof(filters) = 'object')` | снимок фильтров из URL. Сознательная денормализация: фильтры нужны только для истории («что я тренировал») и могут менять форму, а JOIN по ним никто не делает |
| `question_count` | `smallint` | `CHECK 1..100` | |
| `time_limit_sec` | `integer` | `NULL` или `> 0` | `NULL` — без таймера |
| `status` | `session_status` | `CHECK`: `active` ⇔ `finished_at IS NULL` | |
| `correct_count` | `smallint` | `CHECK (correct_count <= question_count)` | итог считается при finish |

| id | user_id | mode | filters | question_count | status | correct_count |
|---|---|---|---|---|---|---|
| 1 | 2 | practice | {"source": "seed"} | 12 | finished | 8 |
| 73 | 2 | timed | {"skills": ["BOU","TRA"], "difficulty": ["hard"]} | 10 | active | 0 |

### practice_session_items — какие вопросы в сессии и в каком порядке

**Назначение.** Связывает сессию с вопросами (связь «многие ко многим») и хранит их порядок.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `session_id` | `bigint` | часть PK, FK → `practice_sessions`, `ON DELETE CASCADE` | |
| `position` | `smallint` | часть PK, `CHECK (position >= 1)` | составной PK `(session_id, position)` — «третий вопрос сессии 7» один |
| `question_id` | `bigint` | FK → `questions`, `ON DELETE RESTRICT`, `UNIQUE (session_id, question_id)` | вопрос не повторяется в сессии; вопрос из истории нельзя удалить |

| session_id | position | question_id |
|---|---|---|
| 1 | 1 | 40 |
| 1 | 2 | 44 |

### question_attempts — все ответы учеников

**Назначение.** Самая важная таблица для аналитики: каждая строка — один ответ. Из неё считаются точность, тепловая карта, стрик, журнал ошибок и прогноз балла. Ответ может принадлежать сессии практики, модулю теста или ничему (одиночный вопрос из банка).

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id` | `bigint` | FK → `users`, `ON DELETE CASCADE` | |
| `question_id` | `bigint` | FK → `questions`, `ON DELETE RESTRICT` | нельзя потерять историю, удалив вопрос |
| `session_id` | `bigint` | FK → `practice_sessions`, `ON DELETE SET NULL` | если удалить сессию, ответ остаётся в статистике как «свободная практика» |
| `test_module_attempt_id` | `bigint` | FK → `test_module_attempts`, `ON DELETE CASCADE` | ответы теста — часть попытки теста |
| — | — | `CHECK (num_nonnulls(session_id, test_module_attempt_id) <= 1)` | у ответа не больше одного «родителя» |
| `selected_label` / `spr_response` | `char(1)` / `varchar(20)` | `CHECK (num_nonnulls(selected_label, spr_response) <= 1)` | либо буква, либо число; оба `NULL` — «только флажок» в тесте |
| `is_correct` | `boolean` | | вычисляет сервер, не клиент |
| `is_flagged` | `boolean` | | «Mark for review» |
| `time_spent_ms` | `integer` | `CHECK (time_spent_ms >= 0)` | миллисекунды — целое число без дробей |
| — | — | `UNIQUE (test_module_attempt_id, question_id)` | в модуле теста один ответ на вопрос → автосохранение = upsert |
| — | — | `UNIQUE (session_id, question_id)` | в сессии на вопрос отвечают один раз |

Почему уникальность не мешает ответам из банка вопросов? В обоих UNIQUE первая колонка у таких ответов `NULL`, а `NULL` не равен `NULL` — PostgreSQL считает такие строки разными.

| id | user_id | question_id | session_id | test_module_attempt_id | selected_label | spr_response | is_correct |
|---|---|---|---|---|---|---|---|
| 1 | 2 | 40 | 1 | NULL | C | NULL | true |
| 2 | 2 | 44 | 1 | NULL | NULL | 13 | true |
| 862 | 2 | 1 | NULL | 1 | A | NULL | true |

### bookmarks и question_notes — закладки и заметки

**Назначение.** Ученик может сохранить вопрос в закладки и написать к нему заметку. Обе таблицы — связь «многие ко многим» между `users` и `questions` с составным PK `(user_id, question_id)`: у одного ученика одна закладка и одна заметка на вопрос.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id`, `question_id` | `bigint` | PK, FK `ON DELETE CASCADE` (оба) | закладка без вопроса или без ученика не нужна |
| `body` (notes) | `text` | `CHECK (length(body) <= 5000)` | защита от гигантских заметок |
| `created_at` / `updated_at` | `timestamptz` | | у заметки `updated_at` обновляет триггер |

| user_id | question_id | body |
|---|---|---|
| 2 | 26 | Transitions like “as a result” cannot join two sentences… |

## 4.5 Модуль «Пробные тесты»

```mermaid
erDiagram
    mock_tests ||--o{ mock_test_modules : has
    mock_test_modules ||--o{ mock_test_module_questions : contains
    users ||--o{ test_attempts : takes
    test_attempts ||--o{ test_module_attempts : has
    mock_test_modules ||--o{ test_module_attempts : "taken as"
    test_module_attempts |o--o{ question_attempts : groups
    mock_tests {
        integer id PK
        varchar title
        varchar slug UK
        integer break_sec
        boolean is_published
    }
    mock_test_modules {
        integer id PK
        integer mock_test_id FK
        smallint section_id FK
        smallint module_no "1-2"
        module_variant variant
        integer time_limit_sec
    }
    mock_test_module_questions {
        integer module_id PK,FK
        smallint position PK
        bigint question_id FK
    }
    test_attempts {
        bigint id PK
        bigint user_id FK
        integer mock_test_id FK
        test_status status
        smallint rw_scaled
        smallint math_scaled
        smallint total_scaled "GENERATED"
    }
    test_module_attempts {
        bigint id PK
        bigint test_attempt_id FK
        integer module_id FK
        timestamptz started_at
        timestamptz submitted_at
        smallint correct_count
    }
```

### mock_tests — пробные тесты

**Назначение.** Тест целиком: название, `slug` для URL, длина перерыва и флаг публикации.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `slug` | `varchar(80)` | `UNIQUE`, `CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$')` | читаемый адрес `qadam-diagnostic` |
| `break_sec` | `integer` | `DEFAULT 600`, `CHECK (>= 0)` | перерыв 10 минут между разделами |
| `is_published` | `boolean` | | черновик теста ученики не видят |

| id | title | slug | break_sec | is_published |
|---|---|---|---|---|
| 1 | Qadam Diagnostic | qadam-diagnostic | 600 | true |

### mock_test_modules — модули теста

**Назначение.** Тест состоит из модулей: в каждом разделе модуль 1 (`standard`) и **два** варианта модуля 2 (`easier`, `harder`). Ученик проходит только один вариант модуля 2 — какой, решает адаптивный алгоритм.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `mock_test_id` | `integer` | FK, `ON DELETE CASCADE` | модули — часть теста |
| `section_id` | `smallint` | FK → `sections`, `ON DELETE RESTRICT` | |
| `module_no` | `smallint` | `CHECK (module_no BETWEEN 1 AND 2)` | |
| `variant` | `module_variant` | `CHECK`: модуль 1 → `standard`, модуль 2 → `easier`/`harder` | правило экзамена записано прямо в базе |
| `time_limit_sec` | `integer` | `CHECK (> 0)` | лимит считает сервер |
| — | — | `UNIQUE (mock_test_id, section_id, module_no, variant)` | двух «R&W модуль 2 harder» в одном тесте быть не может |

| id | mock_test_id | section_id | module_no | variant | time_limit_sec |
|---|---|---|---|---|---|
| 1 | 1 | 1 | 1 | standard | 420 |
| 2 | 1 | 1 | 2 | easier | 420 |
| 3 | 1 | 1 | 2 | harder | 420 |

### mock_test_module_questions — вопросы модуля

Устроена как `practice_session_items`: PK `(module_id, position)`, `UNIQUE (module_id, question_id)`, `question_id` с `ON DELETE RESTRICT` (нельзя сломать опубликованный тест, удалив вопрос), `module_id` с `ON DELETE CASCADE`.

| module_id | position | question_id |
|---|---|---|
| 1 | 1 | 1 |
| 1 | 2 | 9 |

### test_attempts — попытки прохождения теста

**Назначение.** Ученик начал тест — создаётся попытка. Статус: `in_progress` → `on_break` (между разделами) → `finished`. Баллы записывает процедура `finish_test_attempt`.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id` | `bigint` | FK, `ON DELETE CASCADE` | |
| `mock_test_id` | `integer` | FK, `ON DELETE RESTRICT` | нельзя удалить тест, который уже кто-то проходил |
| `status` | `test_status` | `CHECK`: `on_break` ⇒ `break_started_at` задан; `finished` ⇒ есть оба балла и `finished_at` | |
| `rw_scaled`, `math_scaled` | `smallint` | `CHECK 200..800, кратно 10` | |
| `total_scaled` | `smallint` | `GENERATED ALWAYS AS (rw_scaled + math_scaled) STORED` | итог нельзя «рассинхронизировать» с баллами разделов: его считает база |

| id | user_id | mock_test_id | status | rw_scaled | math_scaled | total_scaled |
|---|---|---|---|---|---|---|
| 1 | 2 | 1 | finished | 670 | 580 | 1250 |

### test_module_attempts — прохождение одного модуля

**Назначение.** Когда начат модуль, записывается `started_at`. От него сервер считает оставшееся время — таймер нельзя «подкрутить» в браузере. После сдачи модуля ставится `submitted_at`, и вернуться в модуль нельзя.

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `test_attempt_id` | `bigint` | FK, `ON DELETE CASCADE` | |
| `module_id` | `integer` | FK, `ON DELETE RESTRICT` | |
| `started_at`, `submitted_at` | `timestamptz` | `CHECK (submitted_at >= started_at)` | |
| `correct_count` | `smallint` | `CHECK (>= 0)` | |
| — | — | `UNIQUE (test_attempt_id, module_id)` | модуль проходится один раз |
| — | — | частичный уникальный индекс `(test_attempt_id) WHERE submitted_at IS NULL` | в попытке открыт максимум один модуль |

| id | test_attempt_id | module_id | started_at | submitted_at | correct_count |
|---|---|---|---|---|---|
| 1 | 1 | 1 | 5 дней назад, 05:43 | 05:49 | 4 |
| 2 | 1 | 3 | 05:50 | 05:56 | 5 |

## 4.6 Модуль «Словарь»

```mermaid
erDiagram
    vocab_lists ||--o{ vocab_list_words : contains
    vocab_words ||--o{ vocab_list_words : "listed in"
    users ||--o{ user_word_progress : learns
    vocab_words ||--o{ user_word_progress : "learned as"
    users ||--o{ vocab_reviews : reviews
    vocab_words ||--o{ vocab_reviews : "reviewed in"
    vocab_words {
        integer id PK
        varchar word "unique lower(word)"
        varchar part_of_speech
        text definition_en
        text translation_ru
        text translation_kk
        text example_sentence
        text_array synonyms
        smallint level "1-5"
    }
    vocab_lists {
        integer id PK
        varchar title
        varchar slug UK
        smallint level
    }
    vocab_list_words {
        integer list_id PK,FK
        integer word_id PK,FK
        smallint position
    }
    user_word_progress {
        bigint user_id PK,FK
        integer word_id PK,FK
        word_status status
        numeric ease_factor
        integer interval_days
        integer repetitions
        timestamptz due_at
    }
    vocab_reviews {
        bigint id PK
        bigint user_id FK
        integer word_id FK
        smallint grade
        timestamptz reviewed_at
    }
```

### vocab_words — слова

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `word` | `varchar(60)` | `CHECK (word = btrim(word))`, уникальный индекс `lower(word)`, GIN trigram-индекс | слово без пробелов по краям и без дублей в разном регистре |
| `part_of_speech` | `varchar(20)` | `CHECK (… IN ('noun','verb','adjective',…))` | короткий закрытый список — CHECK проще, чем ещё один ENUM |
| `definition_en`, `translation_ru`, `translation_kk`, `example_sentence` | `text` | определение обязательно | казахские переводы черновые — помечены в `COMMENT` и в decisions |
| `synonyms` | `text[]` | `DEFAULT '{}'` | синонимы — простой список строк без собственных свойств, отдельная таблица была бы избыточной |
| `level` | `smallint` | `CHECK 1..5` | сложность слова |

| id | word | part_of_speech | translation_ru | translation_kk | synonyms | level |
|---|---|---|---|---|---|---|
| 1 | advocate | verb | выступать за, отстаивать | жақтау, қолдау көрсету | {support,champion,promote} | 2 |
| 26 | ambivalent | adjective | двойственный… | екіұшты… | {conflicted,uncertain,torn} | 3 |

### vocab_lists и vocab_list_words — списки слов

`vocab_lists` — 6 тематических списков (`slug`, `title`, `level`, `sort_order`). `vocab_list_words` связывает списки и слова («многие ко многим»): PK `(list_id, word_id)`, `UNIQUE (list_id, position)`, оба FK `ON DELETE CASCADE` — удаление списка не удаляет слова, а только связь.

| list_id | word_id | position |
|---|---|---|
| 1 | 1 | 1 |
| 1 | 2 | 2 |

### user_word_progress — состояние SM-2 для пары «ученик + слово»

**Назначение.** Текущее состояние интервального повторения: когда слово показывать в следующий раз (`due_at`) и насколько оно «лёгкое» для этого ученика (`ease_factor`).

| Колонка | Тип | Ограничения | Почему так |
|---|---|---|---|
| `user_id`, `word_id` | | PK, FK `ON DELETE CASCADE` | одна строка на пару |
| `status` | `word_status` | | `new` → `learning` → `review` → `mastered` |
| `ease_factor` | `numeric(4,2)` | `DEFAULT 2.50`, `CHECK (>= 1.30)` | коэффициент SM-2; минимум 1.3 записан в правилах алгоритма |
| `interval_days`, `repetitions` | `integer` | `CHECK (>= 0)` | |
| `due_at` | `timestamptz` | индекс `(user_id, due_at)` | «какие слова пора повторить» |
| `last_grade` | `smallint` | `CHECK 0..5` | |

| user_id | word_id | status | ease_factor | interval_days | repetitions | due_at |
|---|---|---|---|---|---|---|
| 2 | 1 | review | 2.36 | 6 | 2 | неделю назад (пора повторить) |
| 2 | 2 | review | 2.36 | 15 | 3 | через 8 дней |

### vocab_reviews — журнал повторений

**Назначение.** `user_word_progress` хранит *текущее состояние*, а `vocab_reviews` — *историю событий*: каждое повторение отдельной строкой. Из журнала строятся календарь активности и стрик. Это классическое разделение «состояние + журнал событий».

| id | user_id | word_id | grade | reviewed_at |
|---|---|---|---|---|
| 1 | 2 | 1 | 4 | 18 дней назад |
| 2 | 2 | 1 | 3 | 14 дней назад |

## 4.7 Модуль «Уроки, геймификация, администрирование»

```mermaid
erDiagram
    skills |o--o{ lessons : "taught in"
    lessons ||--o{ lesson_questions : contains
    questions ||--o{ lesson_questions : "used in"
    users ||--o{ xp_events : earns
    users |o--o{ import_jobs : runs
    users |o--o{ question_audit : "changed by"
    lessons {
        integer id PK
        smallint skill_id FK "NULL"
        varchar slug UK
        varchar title
        varchar glyph
        text content_md
        text why_md
    }
    lesson_questions {
        integer lesson_id PK,FK
        bigint question_id PK,FK
        smallint position
    }
    xp_events {
        bigint id PK
        bigint user_id FK
        xp_reason reason
        integer points
        timestamptz created_at
    }
    import_jobs {
        bigint id PK
        import_kind kind
        varchar filename
        boolean is_dry_run
        import_status status
        integer rows_total
        jsonb errors
        bigint created_by FK
    }
    question_audit {
        bigint id PK
        bigint question_id "no FK"
        char action "I U D"
        bigint changed_by FK
        jsonb old_data
        jsonb new_data
    }
```

### lessons и lesson_questions — уроки

Урок — это правило (`content_md`, шаг «01 See the idea»), 3–5 привязанных вопросов (шаг «02 Try it») и разбор ловушек (`why_md`, шаг «03 Understand why»). `skill_id` может быть `NULL` для урока по нескольким навыкам (Desmos Practice); FK с `ON DELETE RESTRICT`. `glyph` — короткий значок карточки (`;—`, `Aa`, `ƒ(x)`). В `lesson_questions` оба FK — `ON DELETE CASCADE`: урок без вопроса или вопрос вне урока не ломают ничего важного.

| id | skill_id | slug | title | glyph |
|---|---|---|---|---|
| 1 | 9 | boundaries | Boundaries | ;— |
| 8 | NULL | desmos-practice | Desmos Practice | ƒ(x) |

### xp_events — начисления XP

**Назначение.** Каждое начисление очков — отдельная строка с причиной (`correct_answer`, `session_completed`, `test_completed`, `word_reviewed`). Это источник истины для недельного рейтинга. `points` — `CHECK (points <> 0)`. FK на `users` с `CASCADE`.

| id | user_id | reason | points | created_at |
|---|---|---|---|---|
| 1 | 2 | correct_answer | 20 | 3 недели назад |
| 2 | 2 | session_completed | 20 | 3 недели назад |

### import_jobs — журнал импорта CSV

Каждый импорт (и пробный dry-run, и настоящий) записывается: файл, режим, счётчики строк (`rows_total/inserted/updated/failed`, все `CHECK (>= 0)`), список ошибок в `jsonb` (`CHECK (jsonb_typeof(errors) = 'array')`), кто запустил (`created_by` → `users`, `ON DELETE SET NULL`: удаление админа не стирает историю импортов).

| id | kind | filename | is_dry_run | status | rows_total | rows_inserted | rows_failed |
|---|---|---|---|---|---|---|---|
| 1 | questions | sample_questions.csv | true | completed | 12 | 0 | 1 |

### question_audit — журнал изменений вопросов

Заполняется **только триггером**: любая вставка, изменение или удаление вопроса оставляет строку с копией данных «до» и «после» в `jsonb`. У `question_id` намеренно **нет** внешнего ключа: журнал должен пережить удаление вопроса. `changed_by` → `users` с `ON DELETE SET NULL`.

| id | question_id | action | changed_by | old_data | new_data |
|---|---|---|---|---|---|
| 1 | 1 | I | NULL | NULL | {"id": 1, "difficulty": "easy", …} |
| 75 | 23 | U | 1 | {"difficulty": "easy", …} | {"difficulty": "hard", …} |

## 4.8 Сводка: как выбирались правила ON DELETE

| Правило | Когда применяем | Примеры |
|---|---|---|
| `CASCADE` | дочерняя строка — **часть** родителя и без него не имеет смысла | `answer_choices → questions`, `practice_session_items → practice_sessions`, все таблицы `→ users` (удаление аккаунта удаляет его данные), `test_module_attempts → test_attempts` |
| `RESTRICT` | удаление родителя **сломало бы историю или справочник** | `questions → skills`, `question_attempts → questions`, `practice_session_items → questions`, `test_attempts → mock_tests`, `mock_test_modules → sections` |
| `SET NULL` | связь полезна, но не обязательна, и **история важнее связи** | `question_attempts.session_id`, `import_jobs.created_by`, `question_audit.changed_by` |
| без FK | журнал должен жить дольше объекта | `question_audit.question_id` |

Все FK-колонки проиндексированы: либо отдельным индексом из `03_indexes.sql`, либо потому что стоят первыми в PK/UNIQUE (например, `answer_choices.question_id` покрыт `UNIQUE (question_id, label)`). Без такого индекса PostgreSQL при удалении родителя вынужден перебирать всю дочернюю таблицу, чтобы проверить ограничение.

## Проверь себя

??? question "1. Почему у `answer_choices.question_id` стоит CASCADE, а у `question_attempts.question_id` — RESTRICT?"
    Варианты ответа — часть вопроса: без вопроса они бессмысленны, поэтому удаляются вместе с ним. А попытки — это история ученика и основа статистики. Если бы удаление вопроса стирало попытки, у учеников «пропадали» бы решённые задачи и менялась точность. Поэтому вопрос с историей удалить нельзя (RESTRICT) — его скрывают через `is_active = false`.

??? question "2. Как база гарантирует, что у вопроса не два правильных варианта?"
    Частичным уникальным индексом `ux_answer_choices_one_correct ON answer_choices (question_id) WHERE is_correct`. Он проверяет уникальность `question_id` только среди строк, где `is_correct = true`: два верных варианта у одного вопроса дадут ошибку `duplicate key`.

??? question "3. Зачем отдельная таблица `vocab_reviews`, если есть `user_word_progress`?"
    `user_word_progress` хранит только текущее состояние (одна строка на слово, она перезаписывается). Чтобы знать, *в какие дни* ученик повторял слова (календарь, стрик), нужна история событий — она в `vocab_reviews`, где каждое повторение — новая строка.

??? question "4. Почему `total_scaled` — generated column, а не обычная колонка?"
    Итог всегда равен `rw_scaled + math_scaled`. Если хранить его отдельно и заполнять из кода, рано или поздно кто-то обновит один балл и забудет про итог. Generated column считает база, вручную записать туда значение нельзя.

??? question "5. Почему `email` уникален через индекс `lower(email)`, а не через `UNIQUE`?"
    Обычный `UNIQUE` различает регистр: `Ann@mail.kz` и `ann@mail.kz` считались бы разными адресами, и человек мог бы зарегистрироваться дважды. Уникальный индекс по выражению `lower(email)` сравнивает адреса в нижнем регистре.
