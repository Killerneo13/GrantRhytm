# 8. Backend на FastAPI

!!! info "Зачем это нужно"
    Backend — посредник между браузером и базой: он проверяет, кто пришёл и что ему можно, принимает и валидирует данные, вызывает SQL и собирает ответ. В этой главе — как устроен FastAPI-проект с нуля, полный список эндпоинтов, авторизация и разбор ключевых файлов.

## 8.1 FastAPI с нуля

**Эндпоинт** — пара «HTTP-метод + путь», например `GET /api/v1/questions`. В FastAPI эндпоинт — обычная функция Python с декоратором:

```python
# backend/app/routers/questions.py
@router.post("/{question_id}/check", response_model=CheckResult,
             summary="Check an answer: records the attempt, returns the correct answer and explanation")
def check_answer(question_id: int, data: AnswerIn, user: CurrentUser, db: DbSession) -> CheckResult:
    return question_service.check_answer(db, user.id, question_id, data)
```

FastAPI сам разбирает аргументы функции:

| Аргумент | Откуда берётся | Что делает FastAPI |
|---|---|---|
| `question_id: int` | из пути `/{question_id}` | приводит к `int`; `/questions/abc` → 422 |
| `data: AnswerIn` | тело запроса (JSON) | проверяет по Pydantic-схеме |
| `user: CurrentUser` | **зависимость** `get_current_user` | проверяет JWT, загружает пользователя, иначе 401 |
| `db: DbSession` | **зависимость** `get_db` | открывает сессию/транзакцию, после — COMMIT или ROLLBACK |

Все админские эндпоинты получают пользователя через `AdminUser`: студент получает `403 forbidden`, гость — `401` (тест `test_student_cannot_use_admin_endpoints` перебирает их все).

**Зависимости (Dependency Injection).** `CurrentUser = Annotated[User, Depends(get_current_user)]` — это «перед вызовом функции выполни `get_current_user` и подставь результат». Так проверка входа пишется один раз, а используется в десятках эндпоинтов. Админские эндпоинты используют `AdminUser = Annotated[User, Depends(require_admin)]` — та же проверка плюс `role == 'admin'`, иначе 403.

**Pydantic-схемы** описывают JSON на входе и выходе (`backend/app/schemas/`). Пример валидации из `schemas/auth.py`:

```python
Score = Field(default=None, ge=400, le=1600, multiple_of=10)

class RegisterIn(ApiModel):
    email: EmailStr
    password: str = Password                 # 8–72 символа
    target_score: int | None = Score
    timezone: str = "Asia/Almaty"
```

Ошибочный запрос даже не дойдёт до базы — FastAPI вернёт `422` со списком полей. Но и база проверит то же самое своим CHECK: это «двойная защита».

**SQLAlchemy-модели** (`backend/app/models/`) — Python-классы, повторяющие таблицы. Стиль 2.0 — аннотации `Mapped[...]`:

```python
class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    difficulty: Mapped[str] = mapped_column(DIFFICULTY)          # ENUM из базы, create_type=False
    spr_answers: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    search_tsv: Mapped[str | None] = mapped_column(TSVECTOR, Computed("see database/02_tables.sql", persisted=True))
    choices: Mapped[list[AnswerChoice]] = relationship(back_populates="question", order_by="AnswerChoice.label")
```

Таблицы из моделей **не создаются** (`create_all` не вызывается): структура базы задаётся только SQL-файлами. Чтобы модели не «разъехались» с базой, тест `tests/test_models_match_db.py` сравнивает каждую таблицу и колонку моделей с реальной базой.

Простые операции (найти пользователя, добавить закладку) написаны через ORM, аналитика — через `text()` с SQL и параметрами `:name`: там удобнее использовать представления, оконные функции и `LATERAL`.

**Сервисы** (`backend/app/services/`) — вся бизнес-логика. **Роутеры** (`backend/app/routers/`) — тонкие: принять запрос → вызвать сервис → вернуть ответ.

## 8.2 Все эндпоинты

Префикс всех путей — `/api/v1`. «Студент» = любой вошедший пользователь (у админа те же права плюс админские).

| Метод | Путь | Доступ | Что делает |
|---|---|---|---|
| POST | `/auth/register` | все | регистрация с анкетой (дата SAT, текущий и целевой балл, цель) → access-токен + refresh-cookie |
| POST | `/auth/login` | все | вход; 5 неудач за 5 минут → 429 |
| POST | `/auth/refresh` | по cookie | новый access-токен, ротация refresh-токена |
| POST | `/auth/logout` | все | отзыв refresh-токена, удаление cookie |
| GET | `/auth/me` | студент | профиль |
| PATCH | `/auth/me` | студент | изменить имя, цель, дату, баллы, часовой пояс |
| POST | `/auth/change-password` | студент | смена пароля, выход из других сеансов |
| GET | `/taxonomy` | студент | разделы → домены → навыки с числом активных вопросов |
| GET | `/questions` | студент | банк: фильтры `section, domain, skills[], difficulty[], status, source, q`, сортировка, пагинация |
| GET | `/questions/{id}` | студент | вопрос без правильного ответа + закладка, заметка, последняя попытка |
| GET | `/questions/{id}/neighbors` | студент | предыдущий/следующий вопрос в той же выборке |
| POST | `/questions/{id}/check` | студент | проверка ответа, запись попытки, правильный ответ, объяснение, XP |
| POST | `/questions/{id}/bookmark` | студент | добавить закладку |
| DELETE | `/questions/{id}/bookmark` | студент | убрать закладку |
| PUT | `/questions/{id}/note` | студент | сохранить заметку (пустая — удалить) |
| POST | `/practice-sessions` | студент | сессия по фильтрам банка или по списку `question_ids`; режим `practice`/`timed`, лимит времени |
| GET | `/practice-sessions/{id}` | студент | вопросы сессии, свои ответы, оставшееся время (сервер считает от `started_at`) |
| POST | `/practice-sessions/{id}/answers` | студент | ответ на вопрос сессии: в `practice` сразу результат и объяснение, в `timed` — только сохранение |
| POST | `/practice-sessions/{id}/finish` | студент | завершение, +20 XP, итоги |
| GET | `/practice-sessions/{id}/results` | студент | итоги: процент, время по вопросам, разбор, разбивка по навыкам |
| GET | `/mistakes` | студент | журнал ошибок (`v_user_mistakes`), фильтр по разделу и навыкам |
| POST | `/mistakes/review-session` | студент | сессия из своих ошибок |
| GET | `/mock-tests` | студент | опубликованные тесты: структура, активная попытка, последний балл |
| POST | `/mock-tests/{id}/attempts` | студент | начать тест (или вернуться к незавершённому): открывается R&W модуль 1 |
| GET | `/test-attempts` | студент | история попыток с баллами |
| GET | `/test-attempts/{id}/current` | студент | текущий этап: вопросы модуля без ответов, сохранённые ответы, оставшееся время (сервер) или перерыв |
| PUT | `/test-attempts/{id}/answers` | студент | автосохранение ответа и флажка (upsert, время копится) |
| POST | `/test-attempts/{id}/submit-module` | студент | сдать модуль: после модуля 1 — адаптивный модуль 2, после R&W — перерыв, после последнего — завершение |
| POST | `/test-attempts/{id}/continue` | студент | закончить перерыв, начать Math |
| POST | `/test-attempts/{id}/finish` | студент | завершить (`CALL finish_test_attempt`) и получить отчёт |
| GET | `/test-attempts/{id}/report` | студент | отчёт: R&W, Math, итог, модули, домены, разбор вопросов |
| POST | `/tools/score-estimate` | студент | калькулятор: верные ответы по модулям → примерный балл |
| GET | `/vocab/lists` | студент | 6 списков слов с прогрессом (new/learning/review/mastered) и числом слов «к повторению» |
| GET | `/vocab/lists/{slug}/words?status=` | студент | слова списка с переводами RU/KZ и статусом SM-2 |
| GET | `/vocab/search?q=` | студент | нечёткий поиск (pg_trgm, `word % :q`) |
| GET | `/vocab/review/due` | студент | слова, у которых `due_at <= now()` |
| POST | `/vocab/review` | студент | оценка слова `{word_id, grade}` → SM-2, журнал, +2 XP |
| GET | `/vocab/quiz?list=&n=` | студент | квиз: 4 определения, неверные — из того же списка |
| GET | `/lessons` | студент | 8 уроков с прогрессом (решено вопросов урока) |
| GET | `/lessons/{slug}` | студент | урок: правило (Markdown), вопросы без ответов, ловушки, соседние уроки |
| GET | `/admin/overview` | **admin** | пользователи, вопросы, активность за 7 дней, трудные вопросы, импорты |
| GET | `/admin/questions` | **admin** | все вопросы, включая скрытые; поиск, навык, статус |
| GET | `/admin/questions/{id}` | **admin** | вопрос с правильными ответами, статистикой и историей аудита |
| POST | `/admin/questions` | **admin** | создать вопрос (nh3, `SET LOCAL app.user_id` → аудит) |
| PUT | `/admin/questions/{id}` | **admin** | изменить вопрос и варианты |
| DELETE | `/admin/questions/{id}` | **admin** | удалить неиспользованный вопрос или скрыть вопрос с историей |
| POST | `/admin/import/questions?dry_run=` | **admin** | импорт CSV вопросов (multipart `file`, необязательно `mapping`) |
| POST | `/admin/import/vocab?dry_run=` | **admin** | импорт CSV слов |
| GET | `/admin/import-jobs` | **admin** | журнал импортов |
| GET | `/admin/users` | **admin** | пользователи с поиском |
| PATCH | `/admin/users/{id}` | **admin** | смена роли, (де)активация (отключение отзывает все сеансы) |
| POST | `/admin/leaderboard/refresh` | **admin** | `REFRESH MATERIALIZED VIEW CONCURRENTLY` через `refresh_leaderboard()` |
| GET | `/stats/dashboard` | студент | все виджеты дашборда одним запросом |
| GET | `/stats/skills` | студент | точность по разделам, доменам, навыкам |
| GET | `/stats/activity?weeks=12` | студент | активность по дням |
| GET | `/stats/study-plan` | студент | учебный план до даты SAT |
| GET | `/leaderboard` | студент | недельный рейтинг |
| GET | `/public/overview` | все | живые цифры и карточки тем для лендинга |
| GET | `/public/sat-dates` | все | ближайшие типичные даты SAT для анкеты |
| GET | `/health` (и `/api/v1/health`) | все | статус сервиса и соединения с БД |

Swagger со всеми схемами и кнопкой «Try it out» — `http://localhost:8000/docs`.

## 8.3 Авторизация

Используются **два токена**:

| | Access token | Refresh token |
|---|---|---|
| Что это | JWT, подписанный `JWT_SECRET` (HS256) | случайная строка 64 символа (`secrets.token_urlsafe`) |
| Срок | 30 минут | 14 дней |
| Где хранится в браузере | в памяти JavaScript (не в localStorage) | httpOnly-cookie `qadam_refresh`, `SameSite=Lax`, путь `/api/v1/auth` |
| Где хранится на сервере | нигде (проверяется подпись) | SHA-256 хеш в `refresh_tokens.token_hash` |
| Можно отозвать | нет (живёт 30 минут) | да (`revoked_at`) |

```mermaid
sequenceDiagram
    participant B as Браузер
    participant A as FastAPI
    participant D as PostgreSQL
    B->>A: POST /auth/login {email, password}
    A->>D: SELECT users WHERE lower(email)=lower(:email)
    A->>A: bcrypt.checkpw(password, password_hash)
    A->>D: INSERT refresh_tokens (sha256(token), expires_at)
    A-->>B: 200 {access_token} + Set-Cookie: qadam_refresh (httpOnly)
    Note over B: access_token хранится в памяти
    B->>A: GET /stats/dashboard  Authorization: Bearer access
    A-->>B: 200 данные
    Note over B: прошло 30 минут или страница перезагружена
    B->>A: POST /auth/refresh  (cookie уходит сама)
    A->>D: SELECT refresh_tokens WHERE token_hash = sha256(cookie)
    A->>D: UPDATE старый: revoked_at = now(); INSERT новый
    A-->>B: 200 {новый access_token} + новый Set-Cookie
    B->>A: POST /auth/logout
    A->>D: UPDATE refresh_tokens SET revoked_at = now()
    A-->>B: 200 + удаление cookie
```

Почему так безопасно:

- **Пароли.** Хранится только bcrypt-хеш с солью и 12 раундами. bcrypt специально медленный: перебор паролей по украденной таблице занимает годы. Демо-хеши в сидах сделаны `crypt(…, gen_salt('bf', 12))` (pgcrypto) — это тот же алгоритм, и `bcrypt.checkpw` их принимает.
- **XSS.** Скрипт на странице не может прочитать httpOnly-cookie, а access-токен живёт только в памяти и недолго.
- **CSRF.** Cookie отправляется только на `/api/v1/auth/*` и только с того же сайта (`SameSite=Lax`); все остальные эндпоинты требуют заголовок `Authorization`, который чужой сайт подставить не может.
- **Ротация и обнаружение кражи.** Каждый refresh-токен работает один раз. Если кто-то пришёл с уже использованным токеном, сервер отзывает **все** токены пользователя (`refresh_token_reused`).
- **Ограничение попыток входа.** `core/rate_limit.py`: 5 неудачных попыток за 5 минут для пары «IP + email» → `429 too_many_requests`.

## 8.4 Обработка ошибок

Все ошибки возвращаются в одном формате (`backend/app/core/errors.py`):

```json
{"error": {"code": "not_found", "message": "Question 999 not found", "details": null}}
```

| HTTP | `code` | Когда |
|---|---|---|
| 401 | `unauthorized`, `token_expired`, `invalid_credentials`, `refresh_token_reused` | нет/просрочен токен, неверный пароль |
| 403 | `forbidden`, `account_deactivated` | нет роли admin, аккаунт отключён |
| 404 | `not_found` | нет такой записи |
| 409 | `email_taken`, `conflict`, `constraint_violation` | дубликат, нарушение ограничения БД (в `details.constraint` — имя ограничения) |
| 422 | `validation_error`, `wrong_answer_type` | неверный JSON; `details` — список `{field, message}` |
| 429 | `too_many_requests` | много неудачных входов; `details.retry_after_sec` |
| 500 | `internal_error`, `database_error` | непредвиденная ошибка (подробности только в логе сервера) |

Сервисы бросают исключения-классы (`NotFound`, `Conflict`, `Forbidden`…), а обработчики превращают их в JSON. Пример: `raise NotFound(f"Question {question_id} not found")`.

## 8.5 Построчный разбор ключевых файлов

### `backend/app/core/database.py` — подключение и транзакция на запрос

```python
engine = create_engine(
    settings.database_url,              # postgresql+psycopg://sat_app:…@localhost:5432/qadam
    pool_pre_ping=True,                 # перед выдачей соединения из пула проверить, что оно живо
    pool_size=5, max_overflow=10,       # до 15 соединений одновременно
    connect_args={"options": "-c search_path=sat,public -c timezone=UTC"},
)
```

- URL содержит роль `sat_app`: backend физически не может выполнить DDL.
- `search_path=sat,public` — в SQL можно писать `questions`, а не `sat.questions`.

```python
def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db            # здесь выполняется эндпоинт
        db.commit()         # всё прошло — фиксируем транзакцию
    except Exception:
        db.rollback()       # любая ошибка — отменяем всё
        raise
    finally:
        db.close()          # соединение возвращается в пул

DbSession = Annotated[Session, Depends(get_db, scope="function")]
```

- Один HTTP-запрос = одна транзакция: «половинчатых» изменений не бывает.
- `scope="function"` — FastAPI выполняет код после `yield` **до** отправки ответа. Если `COMMIT` не удался, клиент получит ошибку, а не ложный «200 OK».

```python
def set_audit_user(db: Session, user_id: int) -> None:
    db.execute(text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(user_id)})
```

- Эквивалент `SET LOCAL app.user_id = '…'`, но с параметром. Значение читает триггер аудита; `true` — «до конца транзакции».

### `backend/app/core/security.py` — пароли и токены

```python
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode("ascii")
```

- `gensalt(12)` — случайная соль и 2¹² раундов. Одинаковые пароли дают разные хеши.

```python
def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "role": user.role, "type": "access",
               "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
```

- JWT = три части (заголовок, данные, подпись) в base64. Данные можно прочитать, но нельзя подделать без секрета.
- `exp` — PyJWT сам отклонит просроченный токен (`ExpiredSignatureError` → `401 token_expired`).

```python
def get_current_user(db: DbSession, credentials = Depends(bearer_scheme)) -> User:
    if credentials is None:
        raise Unauthorized("Not authenticated")
    payload = decode_access_token(credentials.credentials)
    user = db.scalar(select(User).where(User.id == int(payload["sub"])))
    if user is None or not user.is_active:
        raise Unauthorized("User not found or deactivated")
    return user
```

- Пользователь каждый раз загружается из базы: деактивированный админом ученик теряет доступ сразу, а не через 30 минут.

```python
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
```

- Для refresh-токена достаточно быстрого SHA-256 (не bcrypt): токен случайный и длинный, перебирать его бессмысленно.

### `backend/app/services/question_filters.py` — безопасные динамические фильтры

Фильтры банка необязательны: ученик может выбрать раздел, или навыки, или ничего. Запрос собирается из **фиксированных** кусочков SQL, а значения идут только в параметры:

```python
if filters.skills:
    parts.append("sk.code = ANY(:skills)")          # текст SQL — константа
    params["skills"] = [s.upper() for s in filters.skills]   # значение — параметр
if filters.difficulty:
    parts.append("q.difficulty = ANY(CAST(:difficulty AS sat.difficulty_level[]))")
    params["difficulty"] = list(filters.difficulty)
```

- Строку `'; DROP TABLE users; --` в фильтре база получит как значение параметра, а не как часть команды, — SQL-инъекция невозможна.
- `CAST(:difficulty AS sat.difficulty_level[])` превращает массив строк в массив ENUM, чтобы сравнение шло с типом колонки.

```python
status_sql = {
    "unattempted": "la.is_correct IS NULL",
    "correct": "la.is_correct IS TRUE",
    "incorrect": "la.is_correct IS FALSE",
    "bookmarked": "b.user_id IS NOT NULL",
}.get(filters.status)
```

- `la` — подзапрос `LEFT JOIN LATERAL`, который для каждого вопроса находит **последнюю** попытку пользователя (по индексу `ix_question_attempts_user_question`). Нет попытки → `NULL` → «не решал».

```python
parts.append("(q.search_tsv @@ websearch_to_tsquery('english', :q)"
             " OR q.external_id ILIKE :q_prefix OR q.id = :q_id)")
```

- Одно поле поиска понимает и текст (полнотекстовый поиск по generated column), и номер вопроса, и внешний ID (`QD-BOU` найдёт все вопросы Boundaries).

```python
ORDER_BY = {"id": "q.id ASC", "-id": "q.id DESC", "difficulty": "q.difficulty ASC, q.id ASC", …}
def order_by(sort: str, has_search: bool) -> str:
    return ORDER_BY.get(sort, ORDER_BY["id"])
```

- Сортировку нельзя передать параметром (`ORDER BY :x` не работает), поэтому значение выбирается из словаря-белого списка. Неизвестное значение — сортировка по id. Кроме того, Pydantic (`QuestionSort = Literal[…]`) отклонит его ещё на входе.

Этот же построитель используется для `GET /questions/{id}/neighbors` (там `lag()`/`lead()` дают соседей в той же выборке) и при создании сессии практики.

## 8.6 Запуск и примеры curl

```bash
cd backend
python -m venv .venv
```

```bash
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

```bash
uvicorn app.main:app --reload --port 8000
```

Проверены на работающем сервере:

```bash
curl -s http://localhost:8000/health
```
→ `{"status":"ok","database":"ok"}`

```bash
curl -s -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"email": "student@example.com", "password": "Student123!"}'
```
→ `{"access_token":"eyJ…","token_type":"bearer","expires_in":1800,"user":{…"full_name":"Aliya Serikova"…}}` и файл `cookies.txt` с refresh-cookie.

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" -d '{"email": "student@example.com", "password": "Student123!"}' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
```

```bash
curl -s "http://localhost:8000/api/v1/questions?section=RW&skills=BOU&difficulty=hard&page_size=2" -H "Authorization: Bearer $TOKEN"
```
→ `{"items":[{"id":26,"external_id":"QD-BOU-04",…,"status":"incorrect","bookmarked":true,"attempts":10,"accuracy_pct":30.0}],"total":1,"page":1,"page_size":2}`

```bash
curl -s -X POST http://localhost:8000/api/v1/questions/26/check -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"selected_label": "B", "time_spent_ms": 42000}'
```
→ `{"is_correct":true,"correct_label":"B","explanation_html":"<p>Two independent clauses…","choices":[…],"xp_awarded":20,…}`

```bash
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/auth/refresh
```
→ новый `access_token`.

```bash
curl -s http://localhost:8000/api/v1/auth/me
```
→ `{"error":{"code":"unauthorized","message":"Not authenticated","details":null}}`

В Windows PowerShell удобнее пользоваться Swagger (`/docs`) или заменить `curl` на `curl.exe` и экранировать кавычки в JSON.

## Проверь себя

??? question "1. Как сайт защищён от SQL-инъекций?"
    Все значения от пользователя передаются в базу параметрами (`:name` в `text()` или через ORM), а не вставляются в текст SQL. Части запроса, которые нельзя параметризовать (сортировка), выбираются из белого списка. Плюс Pydantic проверяет типы на входе, а роль `sat_app` не может выполнить DDL, даже если инъекция случится.

??? question "2. Почему access-токен живёт 30 минут, а refresh — 14 дней?"
    Access-токен нельзя отозвать (сервер его не хранит), поэтому срок короткий: украденный токен скоро перестанет работать. Refresh-токен хранится на сервере как хеш и может быть отозван, поэтому ему можно дать длинный срок, чтобы ученику не приходилось входить каждый день.

??? question "3. Зачем зависимость `get_db` делает commit сама, а не каждый эндпоинт?"
    Чтобы правило «один запрос = одна транзакция» соблюдалось везде автоматически: нельзя забыть commit или rollback. Любое исключение откатывает все изменения запроса.

??? question "4. Чем роутер отличается от сервиса?"
    Роутер работает с HTTP (путь, тело, cookie, код ответа) и ничего не вычисляет. Сервис содержит бизнес-логику и не знает про HTTP. Поэтому одну и ту же функцию сервиса можно вызвать из разных эндпоинтов и из тестов.

??? question "5. Что произойдёт, если ученик отправит в `/check` и букву, и число?"
    Pydantic-валидатор `AnswerIn.one_answer` отклонит запрос с `422 validation_error`. Если бы проверка на входе пропустила, база отклонила бы строку ограничением `ck_question_attempts_one_answer`.
