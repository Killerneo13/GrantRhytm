# Журнал изменений

## Фаза 1 — База данных

**Сделано**

- `database/00…08_*.sql`: схема `sat`, 12 ENUM, 28 таблиц, 85 индексов (38 созданы явно в 03_indexes.sql и 05_views.sql — включая частичные, GIN и trigram; остальные — от PRIMARY KEY и UNIQUE), 7 функций и процедура, 7 триггеров, 5 представлений, материализованное представление, роли `sat_app` и `sat_readonly`.
- Справочник: 2 раздела, 8 доменов, 29 навыков, шкала из 404 строк (`generate_series`).
- Демо-данные: 8 пользователей, 74 оригинальных вопроса (30 R&W + 44 Math, из них 16 SPR), мини-тест Qadam Diagnostic (6 модулей × 6 вопросов), 6 списков × 25 слов, 8 уроков, история демо-студента за 3 недели (242 ответа, пройденный тест, 60 слов в SM-2) и активность ещё 6 учеников.
- `database/queries_demo.sql`: 20 запросов для защиты.
- `backend/scripts/init_db.py`, `build_all_sql.py`, `verify_db.py`.
- Главы 1 (кратко), 4, 5, 6, decisions.

**Проверка**

| Команда | Результат |
|---|---|
| `python -m scripts.init_db` | все 9 файлов выполнены, 2,4 с |
| `_all_in_one.sql` в новой пустой базе (`psql -v ON_ERROR_STOP=1`) | без ошибок, 74 вопроса |
| повторный запуск всей цепочки | без ошибок (00_reset пересоздаёт схему, роли через `IF NOT EXISTS`) |
| `python -m scripts.verify_db` | счётчики всех таблиц; попытка → `xp_event` +10 и рост `users.xp`; изменение вопроса → строка аудита `U` с `changed_by = 1`; `fn_user_streak` = 8 у демо-студента; `refresh_leaderboard()` от `sat_app`; `DROP TABLE` от `sat_app` → `must be owner of table users` |
| `queries_demo.sql` целиком | без ошибок |

**Найдено и исправлено:** функции без `SET search_path` не находили таблицы при вызове от `sat_app` (D14); ID справочников выдавались в случайном порядке — добавлены `ORDER BY` в сиды.

## Фаза 2 — Ядро backend

**Сделано**

- `app/core`: настройки из `.env` (pydantic-settings), подключение под `sat_app`, транзакция на запрос, bcrypt, JWT, refresh-токены, единый формат ошибок, ограничение попыток входа.
- `app/models`: 28 SQLAlchemy-моделей (зеркало таблиц, `create_all` не используется).
- Роутеры и сервисы: auth (register/login/refresh/logout/me/change-password), taxonomy, questions (фильтры, поиск, сортировка, пагинация, соседи, проверка ответа с XP-триггером, закладки, заметки), stats (dashboard, skills, activity, study-plan), leaderboard, public overview, health.
- Сервисы-алгоритмы: `spr_check`, `grading`, `scoring` (прогноз), `adaptive`, `streak`, `recommendations` (слабые навыки, учебный план), `leaderboard`.
- Главы 3 и 8.

**Проверка**

| Команда | Результат |
|---|---|
| `pytest -q` | 56 passed (auth, банк и фильтры, XP-триггер, SPR, шкала, адаптивность, дашборд, модели = БД) |
| `GET /docs` | 200, 22 пути в OpenAPI |
| curl-примеры главы 8 | все выполнены на живом сервере, ответы приведены в главе |
