# ПРОМПТ: SAT-платформа «Qadam» — FastAPI + PostgreSQL + React

> **Как использовать:** положи этот файл в пустую папку проекта под именем `PROMPT.md`, открой папку в Claude Code (или в другом ИИ-агенте, который умеет создавать файлы и запускать команды) и напиши: «Прочитай PROMPT.md и выполняй его по фазам из раздела 15. После каждой фазы покажи отчёт и результат проверки».

## 0. Твоя роль и правила работы

Ты — senior full-stack разработчик и преподаватель баз данных. Ты делаешь настоящий рабочий сайт для подготовки к Digital SAT. Одновременно это учебный проект по базам данных (PostgreSQL + pgAdmin 4), который студент будет защищать устно. Поэтому ему нужно понимать каждую таблицу и каждую строчку кода.

Правила:

1. Работай строго по фазам (раздел 15). Не переходи к следующей фазе, пока проверка текущей не прошла.
2. Никаких заглушек: ни захардкоженных данных во фронтенде, ни `TODO: implement`, ни фейкового API. Всё берётся из настоящей PostgreSQL через настоящий FastAPI.
3. Если что-то неясно, выбери разумный вариант сам и не останавливайся. Запиши решение в `docs/decisions.md`: что выбрал и почему.
4. Документацию (раздел 13) пиши вместе с кодом, после каждой фазы, а не в конце.
5. Код чистый: понятные имена, маленькие функции, короткие комментарии только там, где логика неочевидна. Подробные объяснения живут в документации.
6. В конце каждой фазы выведи: что сделано, какие команды ты запустил и с каким результатом, что осталось.
7. Если что-то не успел или не работает, скажи прямо. Не выдавай недоделанное за готовое.

## 1. О проекте

**Название:** Qadam («шаг» по-казахски). **Слоган:** *Your SAT score, one step at a time.* Название и слоган меняются в одном месте (конфиг фронтенда и бэкенда).

**Цель:** бесплатная платформа подготовки к Digital SAT для школьников и студентов Казахстана. В ней есть банк вопросов с фильтрами по навыкам, словарь SAT-слов с интервальным повторением, пробные тесты с адаптивным вторым модулем, аналитика слабых мест и учебный план до даты экзамена.

**Проблема:** материалы для подготовки разбросаны по разным сайтам, официальный Question Bank не отслеживает прогресс, а платные курсы дорогие. Qadam собирает практику, словарь, тесты и аналитику в одном месте и хранит всю историю ученика.

**Аудитория:** ученики 10–12 классов и студенты колледжей, которые поступают в зарубежные вузы. Роли: студент, администратор.

Функционал по образцу платформ вроде dsatuz.com: dashboard, question bank, vocab, practice tests, score calculator, study plan, аналитика. Стилистика по мотивам jellytestprep.com, подробно в разделе 7. Повторяем настроение, а не бренд.

## 2. Стек (фиксированный)

**База данных**

- PostgreSQL 16+ (17 тоже подходит). Администрирование через pgAdmin 4.
- Все объекты лежат в отдельной схеме `sat`.
- Источник истины для структуры БД — SQL-файлы в `database/`. ORM таблицы не создаёт (никакого `Base.metadata.create_all`).

**Backend**

- Python 3.12, FastAPI, Uvicorn.
- SQLAlchemy 2.0 (синхронный режим, стиль `Mapped[...]`) + psycopg 3 (`postgresql+psycopg://`).
- Pydantic v2 + pydantic-settings (`.env`).
- Пароли: пакет `bcrypt`. Токены: PyJWT.
- Санитайз HTML: `nh3`. Импорт: `csv`/`pandas` (на выбор) + `PyYAML`.
- Тесты: pytest + httpx (TestClient) на настоящей тестовой БД PostgreSQL.

**Frontend**

- React 18 + TypeScript + Vite.
- Tailwind CSS (цвета и размеры берутся из CSS-переменных дизайн-системы).
- React Router, TanStack Query (запросы и кэш), Zustand (состояние плеера тестов).
- Recharts (графики), DOMPurify (безопасный HTML вопросов), KaTeX (LaTeX), react-markdown (уроки).
- Шрифты через `@fontsource` (локально, без CDN).
- Калькулятор Desmos через официальный API. Ключ лежит в `VITE_DESMOS_API_KEY`. Если ключа нет, кнопка открывает desmos.com/calculator в новой вкладке.

**Документация:** MkDocs Material (`mkdocs.yml`), Mermaid-диаграммы.

**Окружение:** работает на macOS и Windows. В разработке Vite проксирует `/api` на `http://localhost:8000`. В продакшене FastAPI отдаёт собранный `frontend/dist`, всё работает на одном origin.

## 3. Структура репозитория

```
qadam/
├── PROMPT.md
├── README.md                    # коротко: что это, как запустить, ссылка на docs
├── mkdocs.yml
├── .gitignore                   # .env, node_modules, __pycache__, dist, .venv
├── database/
│   ├── 00_reset.sql             # DROP SCHEMA sat CASCADE; CREATE SCHEMA sat;
│   ├── 01_extensions_types.sql  # расширения + ENUM-типы
│   ├── 02_tables.sql
│   ├── 03_indexes.sql
│   ├── 04_functions_triggers.sql
│   ├── 05_views.sql
│   ├── 06_roles.sql
│   ├── 07_seed_reference.sql    # разделы, домены, навыки, таблица перевода баллов
│   ├── 08_seed_demo.sql         # демо-пользователи, вопросы, слова, уроки, мини-тест
│   ├── _all_in_one.sql          # генерируется скриптом: все файлы подряд
│   └── queries_demo.sql         # 20 запросов для показа на защите
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/        # config.py, database.py, security.py, errors.py
│   │   ├── models/      # SQLAlchemy-модели (зеркало таблиц)
│   │   ├── schemas/     # Pydantic-схемы
│   │   ├── routers/     # auth, taxonomy, questions, practice, tests, vocab, stats, lessons, tools, admin
│   │   └── services/    # scoring, adaptive, sm2, streak, recommendations, importer, spr_check
│   ├── scripts/
│   │   ├── init_db.py           # прогоняет database/*.sql по порядку
│   │   ├── build_all_sql.py     # собирает _all_in_one.sql
│   │   ├── import_questions.py  # CLI-импорт CSV
│   │   ├── import_vocab.py
│   │   └── build_mock_test.py   # собирает полноразмерный пробный тест из банка
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/  (app/, pages/, components/ui/, components/player/, features/, api/, styles/tokens.css)
├── data/
│   ├── import_mapping.yaml      # соответствие колонок CSV полям БД
│   ├── sample_questions.csv     # оригинальные вопросы в формате импорта
│   └── vocab.csv
└── docs/                        # книга-документация (раздел 13)
```

## 4. База данных (главная часть проекта)

### 4.1 Правила совместимости с pgAdmin 4

- Базу `qadam` студент создаёт через интерфейс pgAdmin (Databases → Create → Database). Не помещай `CREATE DATABASE` в скрипты: в Query Tool он падает внутри транзакции.
- В SQL-файлах запрещены команды psql (`\c`, `\i`, `\copy`, `\set`): pgAdmin их не понимает.
- Каждый файл начинается с `SET search_path TO sat, public;`.
- Расширения ставятся в public: `CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;` (так же `pgcrypto`).
- Файлы запускаются по порядку под пользователем `postgres`. После `00_reset.sql` всю цепочку можно прогнать заново без ошибок. Роли создаются через `DO $$ ... IF NOT EXISTS ... $$`.
- `scripts/build_all_sql.py` склеивает все файлы в `_all_in_one.sql`, чтобы всё разворачивалось одним нажатием F5 в Query Tool.
- Проверь: каждый файл выполняется в чистой базе без единой ошибки.

### 4.2 Таблицы (минимальный набор; добавляй, если нужно, и объясняй в доках)

**Справочник навыков** (официальная классификация Digital SAT):

- `sections` — `RW` (Reading and Writing), `MATH`.
- `domains` (section_id FK) — R&W: Information and Ideas; Craft and Structure; Expression of Ideas; Standard English Conventions. Math: Algebra; Advanced Math; Problem-Solving and Data Analysis; Geometry and Trigonometry.
- `skills` (domain_id FK) — все 29 навыков:
  - R&W (10): Central Ideas and Details; Inferences; Command of Evidence; Words in Context; Text Structure and Purpose; Cross-Text Connections; Rhetorical Synthesis; Transitions; Boundaries; Form, Structure, and Sense.
  - Math (19): Linear equations in one variable; Linear functions; Linear equations in two variables; Systems of two linear equations in two variables; Linear inequalities in one or two variables; Nonlinear functions; Nonlinear equations in one variable and systems of equations in two variables; Equivalent expressions; Ratios, rates, proportional relationships, and units; Percentages; One-variable data: distributions and measures of center and spread; Two-variable data: models and scatterplots; Probability and conditional probability; Inference from sample statistics and margin of error; Evaluating statistical claims: observational studies and experiments; Area and volume; Lines, angles, and triangles; Right triangles and trigonometry; Circles.
  - У каждого навыка есть `code` (короткий, уникальный), `name`, `sort_order`.

**Пользователи и сессии**

- `users` — email (уникальный без учёта регистра, индекс по `lower(email)`), password_hash, full_name, role (`user_role`: student/admin), target_score (CHECK: 400–1600 и кратно 10), sat_date, timezone (по умолчанию `Asia/Almaty`), xp, is_active, created_at, updated_at, last_login_at.
- `refresh_tokens` — user_id, token_hash, expires_at, revoked_at, user_agent, created_at.

**Вопросы**

- `questions` — external_id (ID из Question Bank, UNIQUE, может быть NULL), skill_id FK, difficulty (`difficulty_level`: easy/medium/hard), qtype (`question_type`: mcq/spr), stimulus_html (пассаж или график), stem_html, explanation_html, spr_answers `text[]` (допустимые ответы для spr), source (`question_source`: collegeboard/original/admin), is_active, created_at, updated_at, а также `search_tsv tsvector GENERATED ALWAYS AS (...) STORED`: теги HTML вырезаются через `regexp_replace`, конфигурация `'english'`.
- `answer_choices` — question_id FK (ON DELETE CASCADE), label CHAR(1) (CHECK A–D), content_html, is_correct; UNIQUE(question_id, label) и частичный уникальный индекс «ровно один правильный вариант на вопрос»: `UNIQUE (question_id) WHERE is_correct`.

**Практика**

- `practice_sessions` — user_id, mode (`session_mode`: practice/timed/mistakes_review), filters `jsonb`, question_count, time_limit_sec, status (active/finished/abandoned), correct_count, started_at, finished_at.
- `practice_session_items` — PK(session_id, position), question_id, UNIQUE(session_id, question_id).
- `question_attempts` — user_id, question_id, session_id NULL, test_module_attempt_id NULL, selected_label, spr_response, is_correct, is_flagged, time_spent_ms (CHECK ≥ 0), created_at. CHECK: не больше одного из двух родительских FK (`num_nonnulls(...) <= 1`). UNIQUE(test_module_attempt_id, question_id), чтобы автосохранение в тесте работало как upsert.
- `bookmarks` — PK(user_id, question_id).
- `question_notes` — PK(user_id, question_id), body, updated_at.

**Пробные тесты (адаптивные)**

- `mock_tests` — title, slug, description, is_published.
- `mock_test_modules` — mock_test_id, section_id, module_no (CHECK 1–2), variant (`module_variant`: standard/easier/harder), time_limit_sec. Модуль 1 всегда standard, у модуля 2 два варианта.
- `mock_test_module_questions` — PK(module_id, position), question_id.
- `test_attempts` — user_id, mock_test_id, status, rw_scaled, math_scaled, `total_scaled GENERATED ALWAYS AS (rw_scaled + math_scaled) STORED`, started_at, finished_at.
- `test_module_attempts` — test_attempt_id, module_id, started_at, submitted_at, correct_count; UNIQUE(test_attempt_id, module_id).
- `score_conversion` — PK(section_id, module2_variant, percent_correct 0–100), scaled_score (CHECK 200–800, кратно 10). Заполняется через `generate_series` по монотонной формуле. Для варианта easier потолок ниже, примерно 600–650. Формулу опиши в доках и везде помечай: «приблизительная оценка, не официальная шкала College Board».

**Словарь**

- `vocab_words` — word (уникальное по `lower(word)`), part_of_speech, definition_en, translation_ru, translation_kk, example_sentence, synonyms `text[]`, level (CHECK 1–5). Для нечёткого поиска нужен GIN-индекс `gin_trgm_ops` по word.
- `vocab_lists` — title, slug, description, level, sort_order.
- `vocab_list_words` — PK(list_id, word_id), position.
- `user_word_progress` — PK(user_id, word_id), status (`word_status`: new/learning/review/mastered), ease_factor NUMERIC(4,2) DEFAULT 2.50 CHECK ≥ 1.30, interval_days, repetitions, due_at, last_grade (CHECK 0–5), last_reviewed_at. Индекс по (user_id, due_at).

**Уроки, геймификация, админка**

- `lessons` — skill_id, slug, title, glyph (например `;—`, `Aa`, `ƒ(x)`), summary, content_md, sort_order, is_published. `lesson_questions` — PK(lesson_id, question_id), position.
- `xp_events` — user_id, reason (`xp_reason`), points, created_at.
- `import_jobs` — kind (questions/vocab), filename, status, rows_total/inserted/updated/failed, errors `jsonb`, created_by, started_at, finished_at.
- `question_audit` — question_id, action (I/U/D), changed_by, old_data `jsonb`, new_data `jsonb`, changed_at.

Для каждого FK осознанно выбери `ON DELETE CASCADE / RESTRICT / SET NULL` и объясни выбор в доках. Все FK-колонки индексируются.

### 4.3 Продвинутые объекты БД (это и делает проект «сильным» на защите)

- ENUM-типы, CHECK-ограничения, generated columns, составные PK, частичные индексы.
- Индексы: B-tree по FK; GIN по `questions.search_tsv`; GIN trigram по `vocab_words.word`; частичный `questions(skill_id, difficulty) WHERE is_active`; `question_attempts(user_id, created_at DESC)`.
- Представления (VIEW):
  - `v_question_stats`: попыток, доля правильных, среднее время по каждому вопросу.
  - `v_user_skill_accuracy`: точность пользователя по разделу, домену и навыку.
  - `v_user_daily_activity`: активность по дням в часовом поясе пользователя.
  - `v_user_mistakes`: вопросы, последняя попытка по которым неверная (`DISTINCT ON`).
- Материализованное представление `mv_leaderboard_weekly`: XP за текущую неделю + `RANK() OVER`, уникальный индекс для `REFRESH ... CONCURRENTLY`. Функцию `refresh_leaderboard()` сделай `SECURITY DEFINER` с `SET search_path`, чтобы её мог вызывать `sat_app`.
- Функции:
  - `fn_set_updated_at()` — триггерная функция для updated_at.
  - `fn_user_streak(user_id)` — серия дней подряд, через «gaps and islands» на оконных функциях.
  - `fn_scaled_score(section_id, variant, percent)` — перевод доли правильных в балл.
- Процедура `finish_test_attempt(attempt_id)` — в одной транзакции считает баллы разделов, закрывает попытку и начисляет XP. Бэкенд вызывает её через `CALL`.
- Триггеры:
  - `updated_at` на нужных таблицах.
  - Аудит `questions` → `question_audit`. Кто изменил, триггер берёт из `current_setting('app.user_id', true)`; бэкенд делает `SET LOCAL app.user_id = ...` в транзакции админских изменений.
  - Начисление XP после INSERT в `question_attempts`, только для практики (не для тестов): easy 10, medium 15, hard 20. Пишет `xp_events` и обновляет `users.xp`.
- Роли:
  - `sat_app` (LOGIN, пароль из `.env.example`): только DML на таблицы схемы, `USAGE` на последовательности, `EXECUTE` на функции, без DDL. Бэкенд подключается под ней.
  - `sat_readonly`: только SELECT, для аналитики.
- `queries_demo.sql` — 20 пронумерованных запросов для показа в pgAdmin: JOIN нескольких таблиц, GROUP BY/HAVING, оконные функции (RANK, LAG, скользящее среднее), CTE, подзапросы/EXISTS, полнотекстовый поиск, trigram-поиск, вызовы функций и процедуры, пример транзакции с ROLLBACK, `EXPLAIN ANALYZE` до и после индекса. Перед каждым запросом — одна строка-комментарий о том, что он показывает.

## 5. Backend API (`/api/v1`)

Общие правила: единый формат ошибок `{"error": {"code", "message", "details"}}`, единый формат пагинации `{items, total, page, page_size}`, Swagger на `/docs` с описанием каждого эндпоинта, `GET /health` (проверяет соединение с БД). Бизнес-логика живёт в `services/`, роутеры тонкие. Только параметризованные запросы.

- **Auth:** `POST /auth/register` (с онбордингом: дата SAT, текущий и целевой балл), `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET/PATCH /auth/me`, `POST /auth/change-password`. Access JWT живёт 30 минут и хранится в памяти фронта. Refresh-токен лежит в httpOnly cookie (SameSite=Lax), в БД хранится его хеш, поддерживается отзыв.
- **Таксономия:** `GET /taxonomy` — разделы → домены → навыки с количеством активных вопросов.
- **Вопросы:** `GET /questions` (фильтры: section, domain, skills[], difficulty[], status = all/unattempted/correct/incorrect/bookmarked, source, q = полнотекстовый поиск или ID; сортировка; пагинация), `GET /questions/{id}` (без правильного ответа), `POST /questions/{id}/check` (проверка ответа, запись попытки, возврат правильного ответа и объяснения), `POST/DELETE /questions/{id}/bookmark`, `PUT /questions/{id}/note`.
- **Практика:**
  - `POST /practice-sessions` (фильтры + количество + режим + лимит времени; случайный подбор с балансом сложности, недавно решённые верно исключаются).
  - `GET /practice-sessions/{id}`.
  - `POST /practice-sessions/{id}/answers`: в режиме practice сразу возвращает результат и объяснение, в режиме timed — только после finish.
  - `POST /practice-sessions/{id}/finish`, `GET /practice-sessions/{id}/results`.
  - `GET /mistakes` и `POST /mistakes/review-session`.
- **Пробные тесты:**
  - `GET /mock-tests`, `POST /mock-tests/{id}/attempts`.
  - `GET /test-attempts/{id}/current`: текущий модуль, вопросы без ответов, оставшееся время. Время считает сервер от `started_at`, а не клиент.
  - `PUT /test-attempts/{id}/answers` (автосохранение ответа и флажка, upsert).
  - `POST /test-attempts/{id}/submit-module`: закрывает модуль; после модуля 1 выбирает вариант модуля 2; после R&W следует перерыв.
  - `POST /test-attempts/{id}/finish` (через `CALL finish_test_attempt`), `GET /test-attempts/{id}/report`, `GET /test-attempts` (история).
- **Словарь:** `GET /vocab/lists` (с прогрессом пользователя), `GET /vocab/lists/{slug}/words?status=`, `GET /vocab/search?q=` (trigram), `GET /vocab/review/due`, `POST /vocab/review` ({word_id, grade} → SM-2), `GET /vocab/quiz?list=&n=` (вопросы с 4 вариантами; дистракторы — определения из того же списка).
- **Статистика:** `GET /stats/dashboard` (все виджеты дашборда одним запросом), `GET /stats/skills`, `GET /stats/activity?weeks=12`, `GET /stats/study-plan`, `GET /leaderboard`.
- **Инструменты и уроки:** `POST /tools/score-estimate`, `GET /lessons`, `GET /lessons/{slug}`.
- **Admin** (только role=admin, проверка зависимостью FastAPI): CRUD `/admin/questions` (с `SET LOCAL app.user_id` для аудита), `POST /admin/import/questions?dry_run=true|false` (multipart CSV), `POST /admin/import/vocab`, `GET /admin/import-jobs`, `GET /admin/users` + смена роли и деактивация, `POST /admin/leaderboard/refresh`, `GET /admin/overview`.

## 6. Страницы сайта

Интерфейс на английском (как на настоящем SAT). У слов в словаре есть переводы на русский и казахский.

**Публичные**

- `/` Лендинг в стиле раздела 7. Hero с крупным заголовком, где одно слово выделено синим. Сбоку карточка-акцент «Start your plan» с выбором даты SAT пилюлями и кнопкой. Блок «One skill at a time»: 8 карточек тем (Boundaries, Words in Context, Transitions, Form/Structure/Sense, Rhetorical Synthesis, Command of Evidence, Linear Equations, Desmos Practice) с глифом, пилюлей статуса, описанием, строкой статистики из БД и ссылкой «Explore →». Блок «How it works» с шагами 01/02/03. Полоса живых цифр (сколько вопросов, слов и учеников, из API). Футер.
- `/login`, `/register`. Регистрация в 3 шага, как анкета: дата SAT (пилюли: ближайшие даты + «Other»), текущий и целевой балл (400–1600), цель в одном предложении.

**Приложение (после входа).** Сайдбар: Dashboard, Question Bank, Practice Tests, Vocabulary, Lessons, Mistakes, Leaderboard, Tools.

- `/dashboard`: приветствие; обратный отсчёт до SAT; прогноз балла против цели (кольцо); стрик; дневная цель (вопросы + слова) с прогрессом; точность по доменам (бары); тепловая карта всех 29 навыков; календарь активности за 12 недель; 3 самых слабых навыка с кнопкой «Practice now»; последние сессии; сколько слов к повторению; XP за неделю и место в рейтинге.
- `/questions` — Question Bank. Слева панель фильтров: раздел, дерево домены → навыки с чекбоксами и счётчиками, сложность, статус, источник. Сверху поиск (текст или ID). Таблица: ID, навык, бейдж сложности, статус (✓/✗/—), общая точность по вопросу, закладка. Серверная пагинация. Кнопка «Start practice» создаёт сессию по текущим фильтрам (количество, режим, таймер). Фильтры хранятся в URL.
- `/questions/:id` — один вопрос в плеере, с «Prev/Next» в рамках текущей выборки.
- `/practice/:id` и `/practice/:id/results` — плеер (ниже) и итоги: процент, время на каждый вопрос, разбор, «Retry incorrect».
- **Плеер** в духе экзаменационного интерфейса:
  - R&W: пассаж слева, вопрос справа, разделитель можно тянуть. Math: одна колонка.
  - Верхняя панель: раздел/модуль, таймер (можно скрыть), кнопки Calculator (Desmos в плавающем окне) и Reference sheet (для Math).
  - Answer eliminator (зачёркивание вариантов), Mark for review, highlighter по пассажу.
  - Нижняя панель: «Question X of Y» с навигатором-сеткой, Back/Next.
  - SPR: поле ввода с подсказкой формата и превью введённого.
  - Горячие клавиши: A–D — выбор, Enter — проверить/далее, ←/→ — навигация.
  - После ответа в практике: правильный/неправильный вариант, объяснение, закладка, заметка.
- `/tests`, `/tests/:attemptId`, `/tests/:attemptId/report`. Пробный тест: инструкция → R&W модуль 1 → R&W модуль 2 (адаптивный) → перерыв 10 минут → Math модуль 1 → Math модуль 2. Перед сдачей модуля экран «Check your work» с сеткой (отвечено / не отвечено / отмечено). После сдачи вернуться в модуль нельзя. Если обновить страницу, тест продолжается с того же места. Отчёт: баллы R&W, Math и итог 400–1600 (пометка «приблизительно»), разбивка по доменам, разбор каждого вопроса.
- `/vocab`: сетка списков с прогрессом. `/vocab/:slug`: таблица слов (word, POS, definition, RU, KZ, статус) и три режима: Flashcards (переворот карточки, оценки Again/Hard/Good/Easy → SM-2), Quiz, Review due (все слова, которые пора повторить). Нечёткий поиск слов.
- `/mistakes`: журнал ошибок (последняя попытка неверная), фильтр по навыку, «Retry all».
- `/lessons`, `/lessons/:slug`: урок по навыку в 3 шагах (01 See the idea → 02 Try it → 03 Understand why): правило с примерами, затем 3–5 привязанных вопросов прямо на странице.
- `/leaderboard`: рейтинг недели, текущий пользователь выделен.
- `/tools/score-calculator`: ввод правильных ответов по модулям → примерный балл. `/tools/study-plan`: план до даты SAT.
- `/profile`: цель, дата, часовой пояс, смена пароля.
- Admin `/admin`: обзор (пользователи, вопросы, попытки за 7 дней); CRUD вопросов (HTML-редактор + живое превью); импорт CSV (загрузка → dry-run отчёт с превью первых 10 строк и списком ошибок → «Import»); импорт словаря; история импортов; пользователи; кнопка обновления рейтинга.

Каждая страница поддерживает состояния загрузки (скелетоны), пустые состояния и ошибки.

## 7. Дизайн-система (по мотивам jellytestprep.com, НЕ копия)

**Настроение:** светлый, дружелюбный, «журнальный» стиль. Много воздуха; крупные очень жирные заголовки с плотным трекингом; белые карточки с тонкой тёмной обводкой и сдвинутой голубой тенью; пастельные плашки; кнопки-пилюли. Логотип, тексты и вёрстку делай свои.

**Токены** (CSS-переменные в `styles/tokens.css`, Tailwind на них ссылается):

```
--bg: #F7F9FE;          --bg-hero: #EEF3FD;      --surface: #FFFFFF;
--ink: #0E1220;         --text: #3F4660;          --muted: #6B7290;   --line: #DDE3F0;
--primary: #2456E5;     --primary-dark: #102F8C;  --primary-soft: #DCE6FB;
--green: #A9E5A1;       --green-ink: #1F5A1C;
--olive-soft: #E7F0D2;  --olive-line: #C6D79B;
--yellow-soft: #FFF2CC; --yellow-line: #F0D27E;   --yellow-ink: #6A4D00;
--lavender: #EFEAFB;    --purple: #6B4FA8;
--red: #D93F45;         --red-soft: #FDECEC;
```

- Радиусы: карточки 20px, пилюли и кнопки 999px, инпуты 12px.
- Карточка-акцент: `border: 1.5px solid var(--ink); box-shadow: 8px 8px 0 0 #C9D8F7;`
- Главная кнопка: фон primary, белый текст, `border-bottom: 4px solid var(--primary-dark)`; при нажатии сдвиг на 2px вниз; стрелка «→» справа.
- Вторичная кнопка: контурная пилюля с обводкой ink. Акцентная: зелёная пилюля (green / green-ink) со стрелкой «↗».
- Навигация: логотип слева (простая геометрическая иконка + «Qadam»), пункты-пилюли (у активного фон primary-soft, текст primary).
- Типографика: заголовки — Inter Tight 800, letter-spacing −0.04em, line-height ~1.02, H1 56–72px на десктопе. Текст — Inter 16–18px, line-height 1.6. «Eyebrow»-подписи над заголовками: 12px, UPPERCASE, letter-spacing 0.14em, вес 600. Глиф `Aa` набирается serif-шрифтом Fraunces.
- Бейджи: сложность Easy (зелёный), Medium (жёлтый), Hard (красный); статусы-пилюли с точкой («● Due today»).
- Callout-блок (подсказки, правила в уроках): olive-soft фон, olive-line обводка, глиф ✦.
- Карточки тем: пастельный фон (голубой, лавандовый, оливковый, жёлтый по очереди), крупный глиф, пилюля статуса, заголовок, описание, строка статистики, «Explore →».
- Плеер спокойнее, как настоящий экзамен: белый фон, без цветных теней, цвет только для состояний.
- Адаптивность от 360px; на мобиле в плеере пассаж сверху, вопрос снизу.
- Доступность: контраст AA, видимый focus-ring, всё работает с клавиатуры.
- Компоненты UI (свои, в `components/ui`): Button, Card, Pill, Badge, Input, Select, Checkbox, Tabs, Modal, Drawer, Tooltip, ProgressRing, ProgressBar, Skeleton, EmptyState, Toast, DataTable, Pagination.

## 8. Алгоритмы (каждый объясни в доках: формула, пример расчёта, где в коде)

1. **Адаптивный модуль 2:** доля правильных в модуле 1 ≥ порога (конфиг, по умолчанию 0.60) → вариант harder, иначе easier. Это упрощение реального IRT, так и напиши.
2. **Перевод в баллы:** `fn_scaled_score(section, variant, percent)` по таблице `score_conversion`. Итог = R&W + Math (generated column).
3. **Прогноз балла на дашборде:** если есть завершённый тест — берётся он; если нет — точность по разделу с весами сложности (easy 1, medium 1.5, hard 2) → та же шкала. Показывается диапазон ±40 с пометкой «оценка».
4. **SM-2:** оценка q ∈ {Again=1, Hard=3, Good=4, Easy=5}. Если q < 3: repetitions = 0, interval = 1. Иначе интервалы 1 → 6 → round(interval × EF). EF = EF + (0.1 − (5−q)(0.08 + (5−q)·0.02)), минимум 1.3. Статус mastered при interval ≥ 21.
5. **Стрик:** gaps-and-islands в SQL с учётом часового пояса пользователя.
6. **XP:** правильный ответ 10/15/20 (триггер), завершённая сессия +20, тест +100, повторённое слово +2.
7. **Слабые навыки:** навыки, где ≥ 5 попыток, сортируются по точности; нерешённые навыки предлагаются отдельно.
8. **Учебный план:** дни до SAT → дневная норма вопросов и слов; фокус-навыки по формуле (1 − точность) × вес домена на экзамене.
9. **Проверка SPR:** нормализация (пробелы, `.5` = `0.5`, дроби `1/2` = `0.5`, отрицательные числа) и сравнение со списком допустимых ответов.
10. **`build_mock_test.py`:** собирает полноразмерный тест из банка (R&W: 2 × 27 вопросов, 32 минуты на модуль; Math: 2 × 22 вопроса, 35 минут на модуль), соблюдая примерные доли доменов. R&W: Information and Ideas ≈ 26%, Craft and Structure ≈ 28%, Expression of Ideas ≈ 20%, Conventions ≈ 26%. Math: Algebra ≈ 35%, Advanced Math ≈ 35%, PSDA ≈ 15%, Geometry ≈ 15%. В easier-модуле больше лёгких вопросов, в harder — больше сложных.

## 9. Импорт CSV (студент сам подложит выгрузку вопросов)

- Ты ничего не скачиваешь и не парсишь с сайтов — файл даёт студент.
- Структура CSV заранее неизвестна, поэтому импорт управляется файлом `data/import_mapping.yaml`. Нужно поддержать:
  - варианты ответа в 4 отдельных колонках или в одной JSON-колонке;
  - правильный ответ буквой или текстом;
  - сложность в виде `E/M/H` или `Easy/Medium/Hard`;
  - навык по коду или по названию (без учёта регистра; неизвестный навык — ошибка строки);
  - HTML в тексте, включая MathML и простые SVG. Санитайз через `nh3` по белому списку тегов.
- Режим dry-run: разбор и валидация без записи; отчёт: всего строк, валидных, ошибок по номерам строк, найденные колонки, превью.
- Режим commit: одна транзакция, upsert по `external_id` (`ON CONFLICT ... DO UPDATE`), журнал в `import_jobs`.
- CLI: `python -m scripts.import_questions data/questions.csv --mapping data/import_mapping.yaml --dry-run`.
- `data/sample_questions.csv` — оригинальные демо-вопросы в формате, который ожидает импорт, чтобы импорт можно было проверить сразу.
- У вопросов с `source='collegeboard'` под вопросом выводится строка «Source: College Board SAT Suite Question Bank · ID …».

## 10. Демо-данные (сайт должен быть «живым» сразу после установки)

- Аккаунты: `admin@example.com / Admin123!` и `student@example.com / Student123!`. Хеши в SQL-сиде делаются через `crypt('...', gen_salt('bf', 12))` (pgcrypto); бэкенд проверяет их библиотекой `bcrypt`.
- Оригинальные вопросы (не копируй College Board и другие сайты): минимум 2 на каждый из 29 навыков (≥ 58), разной сложности, у каждого есть объяснение. В R&W у каждого вопроса короткий пассаж. В Math есть и MCQ, и SPR.
- Мини-тест «Qadam Diagnostic»: модули по 6–8 вопросов (standard + easier + harder для каждого раздела), чтобы весь адаптивный сценарий можно было пройти за 15 минут.
- Словарь: 6 списков по 25 слов (≥ 150 слов, все полезны для SAT): определение на английском, перевод RU и KZ, пример, синонимы. Казахские переводы помечены в доках как требующие проверки.
- 8 уроков (по темам карточек лендинга) с правилами и привязанными вопросами.
- У демо-студента история за последние 3 недели (попытки, слова, один пройденный тест), чтобы дашборд, тепловая карта, стрик и рейтинг выглядели заполненными. Плюс 5–7 дополнительных демо-учеников для рейтинга.

## 11. Безопасность

bcrypt для паролей; JWT + refresh с отзывом; роли в приложении (зависимости FastAPI) и в БД (`sat_app`, `sat_readonly`); только параметризованные запросы; HTML санитайзится на импорте (nh3) и при выводе (DOMPurify); CORS только для своих origin; секреты лежат в `.env` (в репозитории только `.env.example`); правильные ответы не уходят на клиент, пока вопрос не отвечен; простое ограничение частоты попыток входа.

## 12. Тесты

Pytest на отдельной БД `qadam_test`: фикстура разворачивает её из тех же SQL-файлов. Покрыть: регистрацию/вход/refresh, фильтры банка, проверку ответа + XP-триггер, нормализацию SPR, SM-2 (unit), перевод баллов, адаптивный выбор модуля, импорт (dry-run и commit, повторный импорт = update), запрет доступа студенту к admin. Команда: `pytest -q`, всё зелёное.

## 13. Документация-книга (ОБЯЗАТЕЛЬНО)

Папка `docs/`, язык русский, стиль учебника для студента 1–2 курса: просто, по шагам, на примерах из этого проекта. Читатель — автор проекта, которому нужно понимать и защищать каждую строчку. Книга собирается через MkDocs Material (навигация по главам, поиск, Mermaid) и открывается командой `mkdocs serve -a localhost:8001`.

Каждая глава начинается с блока «Зачем это нужно» (2–3 предложения) и заканчивается блоком «Проверь себя» (3–5 вопросов с ответами под спойлером). Фрагменты кода — настоящие, из проекта, с указанием файла.

1. Введение: цель, проблема, аудитория, функции, место для скриншотов.
2. Быстрый старт: установка PostgreSQL + pgAdmin 4 (macOS и Windows), создание БД `qadam` через pgAdmin, запуск SQL-файлов (по одному или `_all_in_one.sql`), запуск backend и frontend, демо-аккаунты, частые ошибки (занятый порт, пароль postgres, ошибки psycopg, CORS, «relation does not exist» из-за search_path).
3. Архитектура: схема (Mermaid); путь одного запроса от клика «Check answer» до SQL и обратно; структура папок с объяснением каждой.
4. База данных: модель данных: ER-диаграмма (Mermaid `erDiagram`) целиком и по модулям. Для каждой таблицы: назначение, колонки (тип, ограничения, почему такой тип), связи, ON DELETE, 2–3 примера строк.
5. База данных: продвинутые объекты: ENUM, CHECK, generated columns, каждый индекс (зачем он и `EXPLAIN ANALYZE` до/после), частичные индексы, полнотекстовый и trigram-поиск, VIEW и MATERIALIZED VIEW, функции, процедура, каждый триггер построчно, роли и права, транзакции. Нормализация: 1НФ/2НФ/3НФ на примерах из проекта; где сознательно сделана денормализация (`users.xp`, `filters jsonb`) и почему.
6. Работа в pgAdmin 4: где что лежит в дереве объектов, Query Tool, ERD Tool (автоматическая ER-диаграмма для презентации), просмотр данных, запуск `queries_demo.sql`, какие скриншоты снять.
7. Выбор СУБД: сравнение PostgreSQL vs MySQL vs MongoDB по 10+ критериям: модель данных; ACID и транзакции; сложный SQL (CTE, оконные функции); JSON (jsonb + GIN); полнотекстовый поиск; расширения (pg_trgm, pgcrypto); материализованные представления; CHECK/ENUM/generated columns; масштабирование; лицензия; инструменты (pgAdmin 4 / MySQL Workbench / MongoDB Compass); поддержка в Python; порог входа. Честно указать, в чём конкуренты лучше, и обосновать выбор 5 конкретными доводами из этого проекта. Факты не выдумывать.
8. Backend: FastAPI с нуля (зависимости, Pydantic, SQLAlchemy-модели, сервисы, роутеры); таблица всех эндпоинтов (метод, путь, кто имеет доступ, что делает); авторизация (sequence-диаграмма); обработка ошибок; построчный разбор 3 ключевых файлов.
9. Frontend: страницы, компоненты, TanStack Query, состояние плеера, как устроена дизайн-система.
10. Алгоритмы: все пункты раздела 8 с псевдокодом, ручным примером расчёта (SM-2 на 4 повторения, стрик на примере календаря) и ссылкой на код.
11. Импорт данных: формат CSV, маппинг, dry-run, upsert, ошибки, как подключить свою выгрузку.
12. Безопасность.
13. Тестирование: что покрыто, как запускать.
14. Вопросы к защите: 40+ вопросов, которые может задать преподаватель (по БД, выбору СУБД, backend), с короткими ответами. Например: «Почему здесь CASCADE, а там RESTRICT?», «Что будет без этого индекса?», «Чем VIEW отличается от MATERIALIZED VIEW?», «Зачем отдельная роль sat_app?», «Как сайт защищён от SQL-инъекций?».
15. Глоссарий: все термины простыми словами (PK, FK, индекс, транзакция, ACID, нормализация, ORM, JWT, эндпоинт, триггер и т.д.).

Плюс `docs/decisions.md` (принятые решения) и `docs/changelog.md` (что сделано в каждой фазе).

## 14. Материалы для презентации (на казахском)

Задание преподавателя: «Жобаңызды презентация түрінде таныстырыңыз: мақсаты, деректер базасының құрылымы және таңдалған ДҚБЖ. Үш ДҚБЖ-ны салыстырып, таңдауыңызды негіздеңіз.»

Создай `docs/presentation_kk.md`: 11 слайдов. Для каждого: заголовок, 3–5 коротких пунктов на казахском, что показать на слайде (скриншот или диаграмма) и текст выступления на 30–40 секунд на казахском.

1. Титул (жоба атауы, автор, топ)
2. Мәселе және жобаның мақсаты
3. Мүмкіндіктер (функционал)
4. Архитектура (React → FastAPI → PostgreSQL)
5. ДҚ құрылымы: ER-диаграмма (скриншот из ERD Tool в pgAdmin)
6. Негізгі кестелер және олардың байланыстары
7. ДҚ-ның күрделі объектілері: индекстер, көріністер (view), триггерлер, функциялар
8. Үш ДҚБЖ салыстыру: PostgreSQL / MySQL / MongoDB (кесте)
9. Неліктен PostgreSQL — нақты дәлелдер осы жобадан
10. Демо (сайт скриншоттары)
11. Қорытынды және дамыту жоспары

В конце — чек-лист скриншотов (что снять в pgAdmin и на сайте) и мини-словарь терминов на казахском: деректер базасы (ДҚ), ДҚБЖ, кесте, баған, жол, бастапқы кілт, сыртқы кілт, индекс, сұраныс, триггер, көрініс.

## 15. Порядок работы (фазы и проверки)

- **Фаза 1 — База данных.** Все SQL-файлы, сиды, `queries_demo.sql`, `init_db.py`, `build_all_sql.py`. Проверка: развернуть чистую БД из файлов; вывести количество строк в каждой таблице; вставить попытку и показать, что появились `xp_event` и выросли `users.xp`; изменить вопрос и показать запись в `question_audit`; вызвать `fn_user_streak`, `refresh_leaderboard()`; убедиться, что `sat_app` не может выполнить `DROP TABLE`. Главы доков 4, 5, 6.
- **Фаза 2 — Ядро backend.** Конфиг, подключение под `sat_app`, модели, auth, taxonomy, questions, bookmarks/notes, stats/dashboard, health. Проверка: `pytest -q`, `/docs` открывается, curl-примеры в доках работают. Главы 3, 8.
- **Фаза 3 — Каркас frontend и дизайн-система.** Токены, UI-компоненты, layout, лендинг, вход/регистрация с онбордингом, dashboard. Проверка: сборка без ошибок TypeScript, в консоли браузера нет ошибок, дашборд показывает настоящие данные демо-студента.
- **Фаза 4** — Question Bank, плеер, практика, журнал ошибок.
- **Фаза 5** — Словарь (списки, флеш-карты с SM-2, квиз, повторение, поиск).
- **Фаза 6** — Пробные тесты (адаптивность, серверные таймеры, перерыв, восстановление после перезагрузки, отчёт), калькулятор баллов, `build_mock_test.py`.
- **Фаза 7** — Админка и импорт CSV, уроки, рейтинг, учебный план.
- **Фаза 8 — Финал.** Книга целиком, `presentation_kk.md`, README, production-сборка (FastAPI отдаёт `frontend/dist`), проход по чек-листу раздела 16 с отчётом.
- **Фаза 9** (опционально, только если всё остальное готово): тёмная тема, русский язык интерфейса, `docker-compose.yml` (postgres + pgadmin + backend).

## 16. Критерии готовности (Definition of Done)

- [ ] По главе 2 «Быстрый старт» проект с нуля запускается за ≤ 15 минут.
- [ ] Все SQL-файлы и `_all_in_one.sql` выполняются в pgAdmin Query Tool без ошибок; ERD Tool показывает связанную схему.
- [ ] `pytest -q` — всё зелёное.
- [ ] Демо-аккаунты работают; у студента заполнен дашборд.
- [ ] Каждая страница из раздела 6 работает на настоящих данных, в консоли браузера нет ошибок.
- [ ] Импорт `sample_questions.csv` работает в режимах dry-run и commit; повторный импорт обновляет записи, а не дублирует.
- [ ] Адаптивный тест проходится целиком, отчёт считается.
- [ ] Книга описывает каждую таблицу, каждый эндпоинт и каждый алгоритм; `mkdocs serve` работает.
- [ ] `presentation_kk.md` готов.

## 17. Чего НЕ делать

- Не копировать логотип, тексты, название и вёрстку jellytestprep.com, dsatuz.com или Bluebook; не использовать логотипы College Board.
- Не скачивать и не парсить вопросы с чужих сайтов; демо-вопросы только оригинальные.
- Не использовать `create_all` и не менять структуру БД мимо SQL-файлов.
- Не использовать psql-команды в SQL-файлах.
- Не хранить секреты в репозитории.
- Не пропускать документацию и проверки фаз.
