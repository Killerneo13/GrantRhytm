# Qadam

**Qadam** («шаг» по-казахски) — бесплатная учебная платформа подготовки к Digital SAT.
*Your SAT score, one step at a time.*

Учебный проект по дисциплине «Базы данных»: основная часть логики — в PostgreSQL (ограничения, индексы, представления, функции, процедура, триггеры, роли), поверх неё — API на FastAPI и интерфейс на React.

## Что умеет

| Раздел | Возможности |
|---|---|
| Dashboard | прогноз балла, серия дней, дневная цель, точность по доменам, тепловая карта 29 навыков, календарь активности |
| Question Bank | фильтры по разделу, домену, навыку, сложности и статусу; полнотекстовый поиск; практика по фильтрам |
| Плеер вопросов | в стиле экзамена: таймер, Desmos, зачёркивание вариантов, отметка, хайлайтер, горячие клавиши |
| Practice Tests | адаптивный тест (модуль 2 зависит от модуля 1), серверный таймер, перерыв, восстановление после перезагрузки, отчёт |
| Vocabulary | 150 слов с переводами RU/KK, флеш-карты с SM-2, квиз, нечёткий поиск |
| Lessons, Mistakes, Leaderboard, Tools | уроки по навыкам, журнал ошибок, недельный рейтинг, калькулятор баллов и учебный план |
| Admin | редактор вопросов с аудитом, импорт CSV (dry-run и commit), пользователи |

## Стек

PostgreSQL 16 + pgAdmin 4 · Python 3.12, FastAPI, SQLAlchemy 2.0, psycopg 3 · React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Zustand, Recharts, KaTeX · MkDocs Material.

## Быстрый старт

Подробная инструкция для macOS и Windows — [docs/02-quickstart.md](docs/02-quickstart.md). Коротко (нужны PostgreSQL 16+, Python 3.12, Node.js 18+):

```bash
cd backend
```

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

```bash
cp .env.example .env
```

Впишите пароль пользователя `postgres` в `ADMIN_DATABASE_URL` в `backend/.env`, затем разверните базу (создаст базу `qadam` и выполнит `database/00…08_*.sql`):

```bash
python -m scripts.init_db --create-db
```

```bash
uvicorn app.main:app --reload --port 8000
```

Во втором терминале:

```bash
cd frontend
```

```bash
npm install
```

```bash
npm run dev
```

Сайт — `http://localhost:5173`, Swagger — `http://localhost:8000/docs`.

Базу можно развернуть и вручную в pgAdmin 4: создать базу `qadam` и выполнить `database/_all_in_one.sql` в Query Tool.

**Продакшен-режим** (сайт и API на одном адресе `http://localhost:8000`): `npm run build` в `frontend`, затем `uvicorn app.main:app --port 8000` в `backend`.

## Демо-аккаунты

| Роль | Email | Пароль |
|---|---|---|
| Студент (заполненный дашборд, история за 3 недели) | `student@example.com` | `Student123!` |
| Администратор | `admin@example.com` | `Admin123!` |

Ещё 6 учеников для рейтинга — `aruzhan@`, `dias@`, `madina@`, `timur@`, `aigerim@`, `nursultan@example.com`, пароль `Student123!`.

Это учебные пароли из `database/08_seed_demo.sql`; в реальной установке их нужно сменить.

## Тесты

```bash
cd backend
```

```bash
pytest -q
```

Тесты разворачивают отдельную базу `qadam_test` из тех же SQL-файлов и работают под ролью `sat_app` (глава 13).

## Документация

Книга проекта на русском — папка [`docs/`](docs/index.md): от быстрого старта до каждой таблицы, эндпоинта и алгоритма, вопросы к защите и глоссарий. Материалы презентации на казахском — [docs/presentation_kk.md](docs/presentation_kk.md).

```bash
pip install -r docs/requirements.txt
```

```bash
mkdocs serve
```

Книга откроется на `http://127.0.0.1:8000` (если там уже запущен backend — `mkdocs serve -a 127.0.0.1:8001`).

## Структура

```
database/   SQL-файлы 00…08, _all_in_one.sql, queries_demo.sql (20 запросов для защиты)
backend/    FastAPI: app/ (core, models, schemas, services, routers), scripts/, tests/
frontend/   React + Vite: src/ (pages, components, features, api, styles)
data/       CSV для импорта и маппинг колонок import_mapping.yaml
docs/       книга проекта (MkDocs)
```

## Важно

- Все демо-вопросы, уроки и примеры написаны для этого проекта; вопросы с других сайтов не копировались.
- Шкала перевода в баллы и адаптивный алгоритм — упрощённые учебные модели, а не официальная методика.
- SAT — товарный знак College Board. Проект не связан с College Board и не одобрен College Board.
