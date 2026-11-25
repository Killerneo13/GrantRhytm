# 11. Импорт данных из CSV

!!! info "Зачем это нужно"
    Вопросы и слова удобно готовить в таблице (Excel, Google Sheets) и загружать файлом. Структура чужой выгрузки заранее неизвестна, поэтому импорт управляется файлом соответствия колонок `data/import_mapping.yaml`. Сначала файл проверяется без записи (dry-run), потом загружается одной транзакцией.

Важно: Qadam ничего не скачивает и не парсит с сайтов. CSV готовит сам автор проекта; демонстрационные файлы в `data/` содержат только оригинальные вопросы.

## 11.1 Где запускать

| Способ | Команда / место |
|---|---|
| Админка | `/admin/import` → выбрать файл → **Check file (dry run)** → **Import N rows** |
| API | `POST /api/v1/admin/import/questions?dry_run=true` (multipart: `file`, необязательно `mapping`) |
| Командная строка | `python -m scripts.import_questions ../data/sample_questions.csv --mapping ../data/import_mapping.yaml --dry-run` |
| Словарь | `/admin/import` → вкладка Vocabulary, `POST /api/v1/admin/import/vocab`, `python -m scripts.import_vocab ../data/vocab.csv` |

Все три способа вызывают один и тот же код: `backend/app/services/importer.py`.

## 11.2 Формат CSV вопросов

Первая строка — заголовки. Демо-файл `data/sample_questions.csv` (12 оригинальных вопросов):

| Колонка | Обязательна | Что писать |
|---|---|---|
| `question_id` | желательно | внешний ID (до 40 символов) — ключ для повторного импорта |
| `skill` | да | код навыка (`BOU`, `LIN1`) **или** полное название (`Central Ideas and Details`), регистр не важен |
| `difficulty` | да | `E/M/H`, `Easy/Medium/Hard` или `1/2/3` |
| `type` | нет | `mcq` или `spr`; если колонки нет — `mcq`, когда есть варианты |
| `passage` | нет | пассаж, таблица или SVG (HTML) |
| `question` | да | текст вопроса (HTML; формулы в `\( … \)`) |
| `choice_a` … `choice_d` | для MCQ | четыре варианта |
| `correct_answer` | да | MCQ: буква `B` **или** текст варианта; SPR: `3/10\|0.3` |
| `rationale` | нет | объяснение (HTML) |
| `source` | нет | `original`, `collegeboard`, `admin` (по умолчанию `original`) |

Варианты можно дать и **одной JSON-колонкой** (файл `data/sample_questions_json.csv`): `["12", "15", "18", "25"]`, `{"A": "…", "B": "…"}` или `[{"label": "A", "text": "…"}, …]`.

## 11.3 Файл маппинга

`data/import_mapping.yaml` говорит импорту, как называются колонки в **вашем** файле. Для каждого поля можно указать список вариантов — берётся первый найденный:

```yaml
questions:
  format:
    delimiter: ","          # для Excel в русской локали часто ";"
    encoding: utf-8-sig     # понимает файлы с BOM от Excel
  columns:
    external_id: [question_id, external_id, id, "Question ID"]
    skill: [skill, skill_code, "Skill"]
    stem_html: [question, stem, stem_html, prompt]
    correct_answer: [correct_answer, answer, correct, key]
  choices:
    mode: auto              # columns | json | auto
    columns: {A: [choice_a, a], B: [choice_b, b], C: [choice_c, c], D: [choice_d, d]}
    json_column: [choices, answer_choices, options]
  correct_answer:
    format: auto            # letter | text | auto
    spr_separator: "|"
  difficulty_map:
    e: easy
    easy: easy
    "1": easy
```

**Как подключить свою выгрузку.** Откройте CSV, посмотрите заголовки и допишите их в нужные списки `columns` (или загрузите в админке свой YAML в поле *Mapping*). Если сложность в файле записана иначе (например, `Level 2`), добавьте строку в `difficulty_map`. Затем запустите dry-run — в отчёте видно, какая колонка к какому полю привязалась (`skill ← Skill`) и какие обязательные поля не найдены.

## 11.4 Проверки каждой строки

| Поле | Ошибка |
|---|---|
| `skill` | неизвестный навык → `unknown skill 'Poetry'` |
| `difficulty` | значения нет в `difficulty_map` |
| MCQ | не 4 непустых варианта A–D; верный ответ не буква и не текст варианта |
| SPR | допустимый ответ — не число и не дробь (проверка `spr_check.to_number`) |
| `external_id` | длиннее 40 символов; повторяется внутри файла |
| `question` | пустой после очистки HTML |

Номер строки в отчёте совпадает с номером строки в Excel (заголовок — строка 1). Пример — `data/sample_questions_with_errors.csv`:

```
rows: 4 total, 1 valid, 3 with errors
row 2: skill: unknown skill 'Poetry' (use a code like BOU or the full name)
row 3: difficulty: unknown difficulty 'extreme'
row 3: choices: a multiple-choice question needs 4 non-empty choices A–D
row 4: correct_answer: SPR answers must be numbers or fractions: five
```

Если в строке нет `question_id`, импорт строит стабильный ID из текста вопроса (`H-` + 12 символов SHA-1). Так повторный импорт того же файла всё равно обновит строку, а не создаст копию.

## 11.5 Очистка HTML (nh3)

Каждое HTML-поле проходит через `nh3.clean` (`backend/app/services/sanitize.py`) с **белым списком**: абзацы, списки, таблицы, `img`, MathML (`math`, `mfrac`, `msup` …) и простые SVG (`svg`, `line`, `polygon`, `circle`, `text` …). Всё остальное удаляется:

```
<p onclick="x()">Safe<script>alert(1)</script></p>   →   <p>Safe</p>
<a href="javascript:alert(1)">x</a>                  →   <a rel="noopener noreferrer">x</a>
```

При выводе браузер ещё раз чистит HTML через DOMPurify — это «двойная защита» (глава 12).

## 11.6 Dry-run и commit

```mermaid
flowchart LR
    F[CSV] --> R[чтение csv.DictReader<br/>кодировка, разделитель]
    R --> M[колонки по маппингу]
    M --> V[проверка каждой строки<br/>+ nh3]
    V -->|dry_run=true| D[отчёт: валидно / ошибки / превью 10 строк<br/>would insert / would update]
    V -->|dry_run=false| T[ОДНА транзакция:<br/>SET LOCAL app.user_id<br/>upsert всех валидных строк<br/>COMMIT]
    D --> J[(import_jobs)]
    T --> J
```

**Upsert вопросов** — `INSERT … ON CONFLICT (external_id) DO UPDATE`:

```sql
INSERT INTO questions (external_id, skill_id, difficulty, qtype, stimulus_html, stem_html, …)
VALUES (:external_id, :skill_id, CAST(:difficulty AS sat.difficulty_level), …)
ON CONFLICT (external_id) DO UPDATE
   SET skill_id = EXCLUDED.skill_id, difficulty = EXCLUDED.difficulty, stem_html = EXCLUDED.stem_html, …
RETURNING id, (xmax = 0) AS inserted
```

- `EXCLUDED` — строка, которую пытались вставить.
- `(xmax = 0) AS inserted` — служебная колонка PostgreSQL: у только что вставленной строки `xmax = 0`, у обновлённой — номер транзакции. Так одним запросом узнаём, вставлена строка или обновлена.
- Варианты ответа заменяются целиком (`DELETE` + `INSERT`): при поочерёдном `UPDATE` на мгновение могло бы оказаться два верных варианта, и уникальный частичный индекс отклонил бы изменение.
- Перед импортом выполняется `set_config('app.user_id', …)`, поэтому триггер аудита записывает каждую вставку и обновление с автором-админом.

**Upsert слов** — `ON CONFLICT ((lower(word))) DO UPDATE`: конфликт определяется по уникальному индексу на выражении `lower(word)`. Если указан список (`list`), слово добавляется в него; несуществующий список создаётся (`data-and-graphs` → «Data And Graphs»).

**Транзакция.** Невалидные строки пропускаются и перечисляются в отчёте, а все валидные записываются вместе: ошибка базы на любой строке откатывает **весь** файл (`ROLLBACK`), отчёт получает статус `failed`.

**Журнал.** Каждый запуск (и dry-run, и commit) пишется в `import_jobs` в **отдельной** транзакции — запись остаётся даже после отката импорта. История видна в админке.

**Повторный импорт = обновление.** Второй импорт `sample_questions.csv` даёт `inserted 0, updated 12`, а число вопросов не меняется — это проверяет тест `test_commit_then_reimport_updates_not_duplicates`.

## 11.7 Строка «Source: College Board»

Если у вопроса `source = collegeboard`, плеер под вопросом выводит строку «Source: College Board SAT Suite Question Bank · ID …» (компонент `SourceLine`). Демо-вопросы оригинальные (`source = original`), поэтому у них такой строки нет.

## Проверь себя

??? question "1. Чем dry-run отличается от commit?"
    Dry-run делает всё то же самое — читает файл, привязывает колонки, проверяет и очищает каждую строку, — но ничего не записывает в таблицы вопросов. Он показывает, сколько строк будет вставлено и обновлено и какие строки с ошибками. Commit записывает валидные строки одной транзакцией.

??? question "2. Почему повторный импорт не создаёт дубликаты?"
    Потому что используется upsert по уникальному ключу: `ON CONFLICT (external_id) DO UPDATE`. Если вопрос с таким `external_id` уже есть, строка обновляется. Для слов ключ — `lower(word)`.

??? question "3. Как узнать, вставлена строка или обновлена?"
    `RETURNING (xmax = 0) AS inserted`: системная колонка `xmax` у новой версии строки после `INSERT` равна 0, а после `UPDATE` — нет.

??? question "4. Зачем журнал импорта пишется в отдельной транзакции?"
    Если импорт упадёт и откатится, запись в журнале тоже откатилась бы, и не осталось бы следа неудачной попытки. Отдельная транзакция сохраняет историю всегда.

??? question "5. Что сделать, если в моём CSV колонка называется «Answer Key»?"
    Добавить `"Answer Key"` в список `correct_answer` в `data/import_mapping.yaml` (или в свой YAML, загруженный в админке) и снова запустить dry-run.
