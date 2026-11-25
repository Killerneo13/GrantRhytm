# 2. Быстрый старт

!!! info "Зачем это нужно"
    Эта глава — пошаговая инструкция: с нуля до работающего сайта примерно за 15 минут на macOS или Windows. Её же можно показать преподавателю, если он захочет запустить проект сам.

## 2.1 Что нужно установить

| Программа | Версия | Зачем |
|---|---|---|
| PostgreSQL | 16 или 17 | база данных |
| pgAdmin 4 | любая актуальная | графическая оболочка для базы |
| Python | 3.12 | backend |
| Node.js | 18 или новее (проверено на 22) | frontend |
| Git | любая | получить проект |

### macOS

1. **PostgreSQL + pgAdmin.** Скачайте установщик PostgreSQL для macOS с сайта postgresql.org (раздел Download → macOS, установщик EDB). Он ставит сервер, pgAdmin 4 и консоль `psql`. Во время установки задайте пароль пользователя `postgres` — запомните его. Порт оставьте `5432`.
   Альтернатива: Homebrew — `brew install postgresql@16` и отдельно pgAdmin с pgadmin.org.
2. **Python 3.12:** установщик с python.org или `brew install python@3.12`.
3. **Node.js:** установщик LTS с nodejs.org или `brew install node`.

### Windows

1. **PostgreSQL + pgAdmin.** Установщик EDB с postgresql.org (Download → Windows). Отметьте компоненты *PostgreSQL Server*, *pgAdmin 4*, *Command Line Tools*. Задайте пароль `postgres`, порт `5432`.
2. **Python 3.12** с python.org — при установке отметьте *Add python.exe to PATH*.
3. **Node.js LTS** с nodejs.org.

Проверка (в терминале / PowerShell):

```bash
python --version
```

```bash
node --version
```

## 2.2 База данных

**Вариант А — через pgAdmin (как на защите):**

1. pgAdmin → Servers → ваш сервер → правый клик по **Databases** → **Create → Database…** → имя `qadam` → **Save**.
2. Выделите базу `qadam` → **Tools → Query Tool**.
3. **Open File** → `database/_all_in_one.sql` → **Execute** (F5). Через 3–5 секунд на вкладке *Messages* появится `Query returned successfully`.
4. Правый клик по **Schemas** → **Refresh** → появится схема `sat`.

Файлы можно запускать и по одному в порядке `00_reset.sql` … `08_seed_demo.sql`. Скрипты можно прогонять повторно: `00_reset.sql` пересоздаёт схему, роли создаются только если их нет.

**Вариант Б — скриптом** (после настройки backend, шаг 2.3):

```bash
python -m scripts.init_db --create-db
```

Скрипт сам создаст базу `qadam` (если её нет) и выполнит все файлы по порядку.

## 2.3 Backend

```bash
cd backend
```

```bash
python -m venv .venv
```

macOS / Linux:

```bash
source .venv/bin/activate
```

Windows (PowerShell):

```bash
.venv\Scripts\Activate.ps1
```

```bash
pip install -r requirements.txt
```

Скопируйте настройки и при необходимости поправьте пароль `postgres` в `ADMIN_DATABASE_URL`:

```bash
cp .env.example .env
```

(В Windows: `copy .env.example .env`.)

Backend подключается под ролью `sat_app` (пароль `sat_app_dev_password` задан в `database/06_roles.sql`), поэтому `DATABASE_URL` менять не нужно.

Запуск:

```bash
uvicorn app.main:app --reload --port 8000
```

Проверка: откройте `http://localhost:8000/health` → `{"status":"ok","database":"ok"}`, Swagger — `http://localhost:8000/docs`.

## 2.4 Frontend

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

Откройте `http://localhost:5173`. Vite проксирует запросы `/api` на `localhost:8000`.

Калькулятор Desmos: если у вас есть ключ API Desmos, создайте `frontend/.env` по образцу `frontend/.env.example` и впишите `VITE_DESMOS_API_KEY=…`. Без ключа кнопка Calculator откроет desmos.com/calculator в новой вкладке.

## 2.5 Демо-аккаунты

| Роль | Email | Пароль |
|---|---|---|
| Студент (заполненный дашборд, история за 3 недели) | `student@example.com` | `Student123!` |
| Администратор | `admin@example.com` | `Admin123!` |
| Ещё 6 учеников (для рейтинга) | `aruzhan@example.com`, `dias@…`, `madina@…`, `timur@…`, `aigerim@…`, `nursultan@…` | `Student123!` |

История демо-студента строится от текущей даты, поэтому после разворачивания базы дашборд всегда показывает «последние 3 недели».

## 2.6 Продакшен: всё на одном адресе

```bash
cd frontend
```

```bash
npm run build
```

```bash
cd ../backend
```

```bash
uvicorn app.main:app --port 8000
```

Теперь `http://localhost:8000` отдаёт и сайт, и API (FastAPI раздаёт `frontend/dist`; неизвестные пути возвращают `index.html`, чтобы работали ссылки вида `/dashboard`). На реальном сервере нужно: свой `JWT_SECRET`, `ENVIRONMENT=production`, `COOKIE_SECURE=true` и HTTPS, новые пароли ролей (`ALTER ROLE sat_app PASSWORD '…'`).

## 2.7 Тесты и книга

```bash
cd backend
```

```bash
pytest -q
```

Тесты сами создают базу `qadam_test` и разворачивают её из тех же SQL-файлов (нужен рабочий `ADMIN_DATABASE_URL`).

Книга (эта документация), из корня проекта:

```bash
pip install -r docs/requirements.txt
```

```bash
mkdocs serve -a localhost:8001
```

## 2.8 Частые ошибки

| Симптом | Причина | Что сделать |
|---|---|---|
| `password authentication failed for user "postgres"` | в `.env` другой пароль | исправьте `ADMIN_DATABASE_URL` в `backend/.env` |
| `password authentication failed for user "sat_app"` | роли ещё нет (не выполнен `06_roles.sql`) или пароль изменён | выполните `_all_in_one.sql`; если меняли пароль роли — поправьте `DATABASE_URL` |
| `connection refused` / `could not connect to server` | PostgreSQL не запущен или другой порт | запустите службу PostgreSQL (Windows: Services → postgresql-x64-16; macOS: приложение PostgreSQL или `brew services start postgresql@16`) |
| `relation "users" does not exist` | запрос выполнен не в схеме `sat` (`search_path`) | пишите `sat.users` или выполните `SET search_path TO sat, public;`; для `sat_app` путь уже задан ролью |
| `database "qadam" does not exist` | база не создана | шаг 2.2, пункт 1, или `python -m scripts.init_db --create-db` |
| `[Errno 48/10048] address already in use` | порт 8000 или 5173 занят | закройте другой процесс или запустите `--port 8010` (и поправьте `target` в `vite.config.ts`) |
| `ModuleNotFoundError: No module named 'app'` | команда запущена не из папки `backend` | `cd backend` |
| `psycopg.OperationalError … libpq` (Windows) | нет бинарной сборки psycopg | убедитесь, что установлен `psycopg[binary]` из `requirements.txt` и Python 3.12 64-bit |
| `ZoneInfoNotFoundError: Asia/Almaty` (Windows) | нет базы часовых поясов | `pip install -r requirements.txt` ставит пакет `tzdata` |
| Ошибка CORS в консоли браузера | фронтенд открыт с другого адреса | добавьте адрес в `CORS_ORIGINS` в `.env` или открывайте сайт через `localhost:5173` |
| После входа сразу снова экран входа | cookie не сохраняется (`COOKIE_SECURE=true` без HTTPS) | для локальной работы `COOKIE_SECURE=false` |
| В pgAdmin `NOTICE: drop cascades to …` | это не ошибка — `00_reset.sql` удалил старую схему | ничего |

## Проверь себя

??? question "1. Почему базу `qadam` создают руками, а не скриптом?"
    `CREATE DATABASE` нельзя выполнить внутри транзакции, а Query Tool pgAdmin выполняет скрипт как транзакцию. Поэтому базу создают через интерфейс (или `init_db.py --create-db`, который подключается к служебной базе `postgres` в режиме autocommit).

??? question "2. Под каким пользователем работает backend и почему не под postgres?"
    Под ролью `sat_app`, у которой есть только права на чтение и изменение данных. Даже если в коде найдут уязвимость, через неё нельзя удалить таблицы или поменять структуру базы.

??? question "3. Что делает Vite proxy?"
    Перенаправляет запросы браузера с `localhost:5173/api/...` на `localhost:8000/api/...`. Для браузера сайт и API находятся на одном адресе, поэтому не нужны дополнительные настройки CORS и cookie.
