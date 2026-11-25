# 3. Архитектура

!!! info "Зачем это нужно"
    Чтобы объяснить, как работает сайт, нужно понимать, из каких частей он состоит и как они общаются. В этой главе — общая схема, путь одного клика от кнопки до SQL и обратно и назначение каждой папки проекта.

## 3.1 Три слоя

```mermaid
flowchart LR
    subgraph Browser["Браузер"]
        UI["React 18 + TypeScript<br/>страницы, плеер, графики"]
    end
    subgraph Server["Backend (Python 3.12)"]
        API["FastAPI<br/>роутеры /api/v1"]
        SVC["services/<br/>бизнес-логика"]
        ORM["SQLAlchemy 2.0<br/>+ psycopg 3"]
    end
    subgraph DB["PostgreSQL 16 — схема sat"]
        T["таблицы + ограничения"]
        V["представления, MV"]
        F["функции, процедура,<br/>триггеры"]
    end
    UI -- "HTTP JSON<br/>Authorization: Bearer JWT" --> API
    API --> SVC --> ORM -- "SQL (роль sat_app)" --> T
    ORM --> V
    ORM --> F
```

| Слой | Технология | Отвечает за |
|---|---|---|
| Frontend | React, Vite, Tailwind, TanStack Query | показ данных, ввод ответов, таймеры на экране |
| Backend | FastAPI, Pydantic, SQLAlchemy | проверка прав, валидация, проверка ответов, сборка ответа API |
| База | PostgreSQL | хранение, целостность (FK, CHECK), подсчёт статистики (VIEW), XP и аудит (триггеры), баллы (процедура) |

Важный принцип: **правила, которые нельзя нарушить, живут в базе** (ограничения, триггеры, права), а бэкенд только решает, *кто* и *что* может запросить. Поэтому даже ошибка в коде не запишет, например, балл 1605 или второй правильный вариант ответа.

В разработке frontend запускается отдельно (Vite, порт 5173) и проксирует `/api` на backend (порт 8000). В продакшене FastAPI сам отдаёт собранный `frontend/dist`, и всё работает на одном адресе.

## 3.2 Путь одного запроса: клик «Check answer»

Ученик выбрал вариант B и нажал **Check**.

```mermaid
sequenceDiagram
    participant U as Ученик
    participant R as React (плеер)
    participant A as FastAPI router<br/>questions.py
    participant S as services/questions.py
    participant P as PostgreSQL
    U->>R: клик «Check»
    R->>A: POST /api/v1/questions/26/check<br/>{"selected_label":"B","time_spent_ms":42000}<br/>Authorization: Bearer eyJ…
    A->>A: Pydantic проверяет тело (AnswerIn)<br/>get_current_user проверяет JWT
    A->>S: check_answer(db, user_id, 26, data)
    S->>P: SELECT вопрос + варианты (selectinload)
    S->>S: grading.is_answer_correct → true
    S->>P: SELECT xp FROM users (до)
    S->>P: INSERT INTO question_attempts (…)
    P->>P: триггер trg_question_attempts_xp →<br/>fn_award_xp: INSERT xp_events, UPDATE users.xp
    S->>P: SELECT xp (после), v_question_stats
    S-->>A: CheckResult
    A->>P: COMMIT (get_db, scope="function")
    A-->>R: 200 {"is_correct":true,"correct_label":"B","explanation_html":"…","xp_awarded":20,…}
    R-->>U: зелёный вариант, объяснение, «+20 XP»
```

По шагам:

1. **Браузер** отправляет JSON и access-токен в заголовке `Authorization`.
2. **FastAPI** сам проверяет тело запроса по Pydantic-схеме `AnswerIn` (`backend/app/schemas/questions.py`): например, нельзя прислать одновременно букву и число. Ошибка → `422 validation_error`.
3. **Зависимость** `get_current_user` (`backend/app/core/security.py`) расшифровывает JWT и загружает пользователя. Нет токена → `401`.
4. **Зависимость** `get_db` открывает сеанс SQLAlchemy — одну транзакцию на весь запрос.
5. **Роутер** ничего не считает сам: он вызывает `question_service.check_answer`.
6. **Сервис** загружает вопрос, проверяет ответ на сервере (`services/grading.py`), записывает попытку. После `INSERT` срабатывает **триггер** в базе и начисляет XP.
7. После возврата из роутера `get_db` делает `COMMIT`. Если на любом шаге была ошибка — `ROLLBACK`, и в базе не останется «половины» действия.
8. Ответ собирается по схеме `CheckResult`; правильный ответ и объяснение уходят клиенту только теперь — после того как ученик ответил.

## 3.3 Структура папок

```
qadam/
├── PROMPT.md              техническое задание
├── README.md              коротко: что это и как запустить
├── mkdocs.yml             настройки этой книги
├── database/              ИСТОЧНИК ИСТИНЫ для структуры БД
│   ├── 00…08_*.sql        схема, индексы, функции, представления, роли, сиды
│   ├── _all_in_one.sql    все файлы подряд (генерируется)
│   └── queries_demo.sql   20 запросов для защиты
├── backend/
│   ├── app/
│   │   ├── main.py        создание приложения, CORS, подключение роутеров, раздача frontend
│   │   ├── core/          config (.env), database (engine, сессия), security (bcrypt, JWT),
│   │   │                  errors (единый формат ошибок), rate_limit, timeutils
│   │   ├── models/        SQLAlchemy-модели — зеркало таблиц (create_all не используется)
│   │   ├── schemas/       Pydantic-схемы: что API принимает и что отдаёт
│   │   ├── routers/       тонкие обработчики HTTP: auth, taxonomy, questions, stats, public, health…
│   │   └── services/      бизнес-логика: grading, spr_check, scoring, adaptive, streak,
│   │                      recommendations, leaderboard, stats, questions, auth…
│   ├── scripts/           init_db, build_all_sql, verify_db, импорт CSV, сборка теста
│   ├── tests/             pytest на отдельной базе qadam_test
│   ├── requirements.txt
│   └── .env.example       образец настроек (сам .env в git не попадает)
├── frontend/              React-приложение (src/app, pages, components, features, api, styles)
├── data/                  CSV для импорта и маппинг колонок
└── docs/                  эта книга
```

Почему роутеры и сервисы разделены. Роутер знает про HTTP (URL, заголовки, cookie, коды ответа), но не знает правил предметной области. Сервис знает правила (как проверить SPR-ответ, как выбрать модуль 2), но ничего не знает про HTTP. Поэтому сервисы легко тестировать и переиспользовать: одна функция `record_attempt` используется и в банке вопросов, и в практике.

## Проверь себя

??? question "1. Где проверяется, правильный ли ответ, — в браузере или на сервере? Почему?"
    На сервере (`services/grading.py`). Если бы проверял браузер, правильный ответ пришлось бы заранее отправить клиенту, и его можно было бы подсмотреть в инструментах разработчика. Сервер отдаёт правильный ответ только после записи попытки.

??? question "2. Кто начисляет XP за правильный ответ?"
    Триггер базы `trg_question_attempts_xp`, срабатывающий после `INSERT` в `question_attempts`. Бэкенд только записывает попытку; поэтому XP начисляется одинаково, откуда бы ни пришла попытка.

??? question "3. Что произойдёт, если во время запроса упадёт база после INSERT попытки?"
    Зависимость `get_db` поймает исключение и выполнит `ROLLBACK`: попытка, событие XP и изменение `users.xp` отменятся вместе. Клиент получит ошибку `500` в едином формате.

??? question "4. Зачем нужна папка `schemas`, если есть `models`?"
    `models` описывают таблицы базы, `schemas` — то, что API принимает и отдаёт. Они не совпадают: например, в ответе `GET /questions/{id}` нет поля `is_correct`, а у пользователя никогда не отдаётся `password_hash`.
