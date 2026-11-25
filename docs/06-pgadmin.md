# 6. Работа в pgAdmin 4

!!! info "Зачем это нужно"
    На защите базу показывают не в коде, а в pgAdmin: дерево объектов, ER-диаграмму, данные таблиц и результаты запросов. Эта глава — пошаговая инструкция, где что находится и какие скриншоты снять для презентации.

Названия пунктов меню даны для pgAdmin 4 версий 8–9. В старых версиях пункты могут называться немного иначе, но лежат в тех же местах.

## 6.1 Подключение к серверу

1. Запустите pgAdmin. В левой панели **Object Explorer** раскройте **Servers**. Если сервера там нет: правый клик по **Servers** → **Register** → **Server…**.
2. Вкладка **General** → *Name*: `Local PostgreSQL`.
3. Вкладка **Connection**: *Host* `localhost`, *Port* `5432`, *Maintenance database* `postgres`, *Username* `postgres`, *Password* — пароль, заданный при установке PostgreSQL. Поставьте галочку *Save password*.
4. **Save**. Сервер появится в дереве.

## 6.2 Создание базы и запуск SQL-файлов

1. Правый клик по **Databases** → **Create** → **Database…** → *Database*: `qadam` → **Save**.
   `CREATE DATABASE` намеренно не лежит в SQL-файлах: Query Tool выполняет скрипт внутри транзакции, а создавать базу внутри транзакции PostgreSQL запрещает.
2. Выделите базу `qadam` → меню **Tools** → **Query Tool** (или Alt+Shift+Q).
3. Кнопка **Open File** (иконка папки) → выберите `database/_all_in_one.sql` → **Execute/Refresh** (▶ или F5).
4. Внизу, на вкладке **Messages**, должно быть `Query returned successfully`. Сообщения `NOTICE: drop cascades to …` — не ошибки: это `00_reset.sql` сообщает, что удалил старую схему.
5. Правый клик по **Schemas** → **Refresh**. Появится схема `sat`.

Вместо одного файла можно запустить файлы `00_reset.sql` … `08_seed_demo.sql` по очереди (каждый открыть и выполнить F5) — удобно, если нужно показать, что делает каждый шаг.

## 6.3 Где что лежит в дереве объектов

```
Servers → Local PostgreSQL
├── Databases
│   └── qadam
│       ├── Extensions            ← pg_trgm, pgcrypto, plpgsql
│       └── Schemas
│           ├── public
│           └── sat               ← все объекты проекта
│               ├── Functions             ← fn_award_xp, fn_scaled_score, fn_user_streak, refresh_leaderboard
│               ├── Materialized Views    ← mv_leaderboard_weekly
│               ├── Procedures            ← finish_test_attempt
│               ├── Sequences             ← счётчики IDENTITY (users_id_seq, …)
│               ├── Tables (29)
│               │   └── questions
│               │       ├── Columns
│               │       ├── Constraints   ← PK, FK, UNIQUE, CHECK (ck_questions_spr_answers)
│               │       ├── Indexes       ← ix_questions_search_tsv, ix_questions_active_skill_difficulty
│               │       └── Triggers      ← trg_questions_audit, trg_questions_updated_at
│               ├── Trigger Functions     ← fn_set_updated_at, fn_award_xp_for_attempt, fn_question_audit
│               ├── Types                 ← 12 ENUM-типов
│               └── Views                 ← v_question_stats, v_user_skill_accuracy, …
└── Login/Group Roles             ← postgres, sat_app, sat_readonly
```

Полезные действия:

- **Свойства объекта.** Клик по таблице → вкладка **Properties** справа; там же **SQL** — DDL, по которому объект можно воссоздать. Комментарии из `COMMENT ON` видны в поле *Comment*.
- **Зависимости.** Вкладки **Dependencies** / **Dependents**: какие объекты использует таблица и кто использует её (например, `questions` → `v_question_stats`).
- **Права.** Таблица → **Properties** → **Security**: видно, что у `sat_app` нет права `DELETE` на `question_audit`.
- **Статистика.** Вкладка **Statistics**: число строк, размер таблицы и индексов.

## 6.4 Просмотр и редактирование данных

- Правый клик по таблице → **View/Edit Data** → **First 100 Rows** / **All Rows**.
- Кнопка **Filter rows** (воронка) — условие `WHERE` без написания запроса, например `difficulty = 'hard'`.
- Редактировать ячейки можно прямо в таблице, затем **Save Data Changes** (F6). Попробуйте записать `target_score = 1605` — CHECK-ограничение отклонит изменение. Хорошая демонстрация на защите.

## 6.5 Query Tool и запросы для защиты

1. Откройте `database/queries_demo.sql` в Query Tool базы `qadam`.
2. Выделите один запрос (от комментария `-- N.` до `;`) и нажмите F5 — выполнится только выделенное.
3. Результат — на вкладке **Data Output**; его можно скопировать или сохранить в CSV (кнопка **Save results to file**).

| № | Что показывает | Что сказать |
|---|---|---|
| 1 | число строк в каждой таблице | база заполнена, 29 таблиц |
| 2 | JOIN четырёх таблиц | связь вопрос → навык → домен → раздел |
| 3 | GROUP BY / HAVING / FILTER | распределение вопросов по сложности |
| 4 | представление `v_question_stats` | самые трудные вопросы |
| 5 | RANK / DENSE_RANK / PERCENT_RANK | рейтинг учеников |
| 6 | LAG | изменение активности день ко дню |
| 7 | скользящее среднее | тренд точности за 7 дней |
| 8 | CTE | три самых слабых навыка |
| 9 | рекурсивный CTE | расписание SM-2 |
| 10 | NOT EXISTS | нерешённые вопросы |
| 11 | подзапросы | ученики без пробного теста |
| 12 | полнотекстовый поиск | ранжирование и подсветка |
| 13 | trigram | поиск с опечаткой |
| 14 | функции | серия дней и перевод баллов |
| 15 | GROUPING SETS | точность по разделу и домену |
| 16 | DISTINCT ON | журнал ошибок |
| 17 | jsonb | аудит и фильтры сессий |
| 18 | MATERIALIZED VIEW | обновление рейтинга |
| 19 | транзакция + процедура + аудит | `ROLLBACK` отменяет всё |
| 20 | EXPLAIN ANALYZE до/после | эффект индекса |

### Графический план запроса

В Query Tool есть кнопки **Explain** (F7) и **Explain Analyze** (Shift+F7). Результат — вкладка **Explain** с графической схемой плана: прямоугольники `Seq Scan`, `Index Scan`, `Sort`, а при наведении — время и число строк. Для запроса 20 скриншот «до» и «после» индекса — наглядная иллюстрация на слайд.

## 6.6 ERD Tool: ER-диаграмма для презентации

1. Правый клик по базе `qadam` → **ERD For Database** (в некоторых версиях есть и **ERD For Schema** на схеме `sat`).
2. pgAdmin построит диаграмму по внешним ключам — то есть по реальной структуре базы, а не по рисунку.
3. Кнопка **Auto align** раскладывает таблицы; **Show details** / **Hide details** переключает, видны ли колонки и типы.
4. Для слайда удобно скрыть детали (видны только таблицы и связи) и сделать отдельный кадр с деталями для модуля «Пробные тесты» или «Словарь».
5. **Download image** сохраняет PNG или SVG.

Если диаграмма слишком плотная, удалите с холста лишние таблицы (выделить → Delete — из базы они не удаляются) и сделайте несколько диаграмм по модулям, как в главе 4.

## 6.7 Проверка ролей в pgAdmin

1. Зарегистрируйте второй сервер (6.1) с тем же хостом, но *Username* `sat_app`, пароль `sat_app_dev_password`.
2. В Query Tool под `sat_app` выполните `DROP TABLE sat.users;` → ошибка `must be owner of table users`.
3. `UPDATE sat.question_audit SET action = 'U';` → `permission denied for table question_audit`.
4. Под `sat_readonly` (`sat_readonly_dev_password`): `SELECT password_hash FROM sat.users;` → `permission denied`, а `SELECT full_name FROM sat.users;` работает (права на отдельные колонки).

## 6.8 Какие скриншоты снять

| № | Что снять | Где использовать |
|---|---|---|
| 1 | дерево `sat` с раскрытыми Tables, Views, Functions | слайд «Структура БД» |
| 2 | ERD Tool без деталей (все таблицы и связи) | слайд 5 «ER-диаграмма» |
| 3 | ERD Tool с деталями модуля «Пробные тесты» | слайд 6 «Основные таблицы» |
| 4 | таблица `questions` → Constraints и Indexes | слайд 7 «Сложные объекты» |
| 5 | результат запроса 1 (число строк) | слайд «Демо-данные» |
| 6 | результат запроса 15 (GROUPING SETS) | слайд 7 |
| 7 | графический Explain Analyze запроса 20 до и после индекса | слайд 7 |
| 8 | ошибка `must be owner of table users` под `sat_app` | слайд 9 «Почему PostgreSQL» / безопасность |
| 9 | результат запроса 19 (процедура в транзакции) | слайд 7 |

## Проверь себя

??? question "1. Почему `CREATE DATABASE qadam` не входит в SQL-файлы?"
    Query Tool выполняет скрипт как одну транзакцию, а `CREATE DATABASE` нельзя выполнять внутри транзакции — будет ошибка. Поэтому базу создают через интерфейс pgAdmin (Databases → Create → Database), а скрипты работают уже внутри неё.

??? question "2. Где в pgAdmin посмотреть триггеры таблицы `questions`?"
    Schemas → sat → Tables → questions → Triggers. Там `trg_questions_audit` и `trg_questions_updated_at`; сами функции триггеров — в Schemas → sat → Trigger Functions.

??? question "3. Как ERD Tool узнаёт, какие таблицы связаны?"
    Он читает внешние ключи из системного каталога PostgreSQL. Поэтому диаграмма точно отражает реальную схему: если бы FK не было, линии на диаграмме тоже не появилось бы.

??? question "4. Почему на демо-данных Explain часто показывает Seq Scan, хотя индекс есть?"
    Таблицы маленькие: прочитать несколько страниц подряд дешевле, чем обращаться к индексу. Планировщик выбирает самый дешёвый план. На большой таблице (запрос 20) он сразу переключается на Index Scan.
