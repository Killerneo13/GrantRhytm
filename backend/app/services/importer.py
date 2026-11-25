"""CSV import of questions and vocabulary, driven by data/import_mapping.yaml.

Two modes:
  * dry-run — parse and validate every row, write nothing (except the import_jobs log entry);
  * commit  — the same validation, then ONE transaction: upsert by external_id (questions)
              or by lower(word) (vocabulary). Invalid rows are skipped and listed in the report;
              a database error rolls back the whole file.
Row numbers in the report are the ones you see in Excel (header = row 1).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, set_audit_user
from app.core.timeutils import utcnow
from app.services import spr_check
from app.services.sanitize import clean_html, text_only

LABELS = ("A", "B", "C", "D")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
PREVIEW_ROWS = 10
MAX_ERRORS_STORED = 200


class ImportFormatError(Exception):
    """The file or mapping cannot be read at all (not a per-row problem)."""


@dataclass
class RowError:
    row: int
    field: str | None
    message: str


@dataclass
class ImportReport:
    kind: str
    filename: str
    dry_run: bool
    rows_total: int = 0
    rows_valid: int = 0
    rows_failed: int = 0
    inserted: int = 0
    updated: int = 0
    columns_found: list[str] = field(default_factory=list)
    columns_mapped: dict[str, str | None] = field(default_factory=dict)
    missing_required: list[str] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    preview: list[dict[str, Any]] = field(default_factory=list)
    status: str = "completed"
    job_id: int | None = None


# ----------------------------------------------------------------- reading
def load_mapping(source: str | bytes | Path | None = None) -> dict[str, Any]:
    if source is None:
        source = get_settings().import_mapping_path
    if isinstance(source, Path):
        source = source.read_text(encoding="utf-8")
    if isinstance(source, bytes):
        source = source.decode("utf-8")
    try:
        mapping = yaml.safe_load(source)
    except yaml.YAMLError as exc:
        raise ImportFormatError(f"Mapping is not valid YAML: {exc}") from exc
    if not isinstance(mapping, dict):
        raise ImportFormatError("Mapping must be a YAML object with 'questions' and/or 'vocab' sections")
    return mapping


def read_csv(content: bytes, fmt: dict[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    encoding = fmt.get("encoding", "utf-8-sig")
    try:
        decoded = content.decode(encoding)
    except UnicodeDecodeError as exc:
        raise ImportFormatError(f"The file is not in {encoding} encoding: {exc}") from exc
    reader = csv.DictReader(io.StringIO(decoded), delimiter=fmt.get("delimiter", ","))
    if not reader.fieldnames:
        raise ImportFormatError("The file is empty or has no header row")
    headers = [h.strip() for h in reader.fieldnames]
    rows = []
    for raw in reader:
        rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in raw.items() if k is not None})
    return headers, rows


def resolve_columns(headers: list[str], spec: dict[str, Any]) -> dict[str, str | None]:
    """field → actual header in the file (case-insensitive), trying each alias in order."""
    present = {h.lower(): h for h in headers}
    resolved: dict[str, str | None] = {}
    for fld, names in spec.items():
        options = names if isinstance(names, list) else [names]
        resolved[fld] = next((present[str(n).lower()] for n in options if str(n).lower() in present), None)
    return resolved


def _get(row: dict[str, str], header: str | None) -> str:
    return row.get(header.lower(), "") if header else ""


def _truthy(value: str, default: bool) -> bool:
    if value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "да", "active"}


# ----------------------------------------------------------------- questions
@dataclass
class ParsedQuestion:
    row: int
    external_id: str
    skill_id: int
    skill_code: str
    difficulty: str
    qtype: str
    stimulus_html: str | None
    stem_html: str
    explanation_html: str | None
    spr_answers: list[str] | None
    source: str
    is_active: bool
    choices: list[tuple[str, str]]
    correct_label: str | None


def _skills(db: Session) -> dict[str, tuple[int, str]]:
    """Lookup by code AND by name, both lower-case."""
    lookup: dict[str, tuple[int, str]] = {}
    for sid, code, name in db.execute(text("SELECT id, code, name FROM skills")).all():
        lookup[code.lower()] = (sid, code)
        lookup[name.lower()] = (sid, code)
    return lookup


def _choices(row: dict[str, str], mapping: dict[str, Any], headers: list[str], errors: list[RowError],
             n: int) -> list[tuple[str, str]]:
    spec = mapping.get("choices", {})
    column_map = resolve_columns(headers, spec.get("columns", {}))
    json_header = resolve_columns(headers, {"json": spec.get("json_column", [])})["json"]
    mode = spec.get("mode", "auto")
    if mode == "auto":
        mode = "columns" if any(column_map.values()) else "json"

    if mode == "columns":
        values = [(label, _get(row, column_map.get(label))) for label in LABELS]
        return [(label, value) for label, value in values if value]

    raw = _get(row, json_header)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        errors.append(RowError(n, "choices", f"choices column is not valid JSON: {exc.msg}"))
        return []
    if isinstance(data, dict):
        return [(str(k).upper(), str(v)) for k, v in data.items() if str(v).strip()]
    if isinstance(data, list):
        out = []
        for i, item in enumerate(data[:4]):
            if isinstance(item, dict):
                out.append((str(item.get("label", LABELS[i])).upper(), str(item.get("text") or item.get("content") or "")))
            else:
                out.append((LABELS[i], str(item)))
        return out
    errors.append(RowError(n, "choices", "choices JSON must be a list or an object"))
    return []


def _correct_label(value: str, choices: list[tuple[str, str]], fmt: str) -> str | None:
    value = value.strip()
    as_letter = value.upper().rstrip(".)")
    if fmt in ("letter", "auto") and as_letter in LABELS:
        return as_letter
    if fmt == "letter":
        return None
    wanted = text_only(value).lower()
    return next((label for label, html in choices if text_only(html).lower() == wanted), None)


def parse_question_row(row: dict[str, str], n: int, cols: dict[str, str | None], mapping: dict[str, Any],
                       headers: list[str], skills: dict[str, tuple[int, str]]) -> tuple[ParsedQuestion | None, list[RowError]]:
    errors: list[RowError] = []
    defaults = mapping.get("defaults", {})

    stem = clean_html(_get(row, cols["stem_html"]))
    if not stem:
        errors.append(RowError(n, "stem_html", "question text is empty"))

    skill_value = _get(row, cols["skill"])
    skill = skills.get(skill_value.lower())
    if not skill:
        errors.append(RowError(n, "skill", f"unknown skill '{skill_value}' (use a code like BOU or the full name)"))

    raw_difficulty = _get(row, cols["difficulty"]).lower()
    difficulty = {str(k).lower(): v for k, v in mapping.get("difficulty_map", {}).items()}.get(raw_difficulty)
    if difficulty not in ("easy", "medium", "hard"):
        errors.append(RowError(n, "difficulty", f"unknown difficulty '{raw_difficulty}'"))

    raw_source = _get(row, cols["source"]).lower() or str(defaults.get("source", "original"))
    source = {str(k).lower(): v for k, v in mapping.get("source_map", {}).items()}.get(raw_source, raw_source)
    if source not in ("collegeboard", "original", "admin"):
        errors.append(RowError(n, "source", f"unknown source '{raw_source}'"))

    choices = [(label, clean_html(html) or "") for label, html in _choices(row, mapping, headers, errors, n)]
    raw_type = _get(row, cols["qtype"]).lower()
    qtype = {"mcq": "mcq", "multiple choice": "mcq", "spr": "spr", "grid-in": "spr", "student-produced response": "spr"}.get(
        raw_type, "mcq" if choices else "spr")

    answer = _get(row, cols["correct_answer"])
    correct_label, spr_answers = None, None
    answer_spec = mapping.get("correct_answer", {})
    if not answer:
        errors.append(RowError(n, "correct_answer", "correct answer is empty"))
    elif qtype == "mcq":
        if [label for label, _ in choices] != list(LABELS) or not all(html for _, html in choices):
            errors.append(RowError(n, "choices", "a multiple-choice question needs 4 non-empty choices A–D"))
        correct_label = _correct_label(answer, choices, answer_spec.get("format", "auto"))
        if correct_label is None:
            errors.append(RowError(n, "correct_answer", f"'{answer}' is not a letter A–D or the text of a choice"))
    else:
        spr_answers = [a.strip() for a in answer.split(answer_spec.get("spr_separator", "|")) if a.strip()]
        bad = [a for a in spr_answers if spr_check.to_number(a) is None]
        if bad:
            errors.append(RowError(n, "correct_answer", f"SPR answers must be numbers or fractions: {', '.join(bad)}"))

    external_id = _get(row, cols["external_id"])
    if len(external_id) > 40:
        errors.append(RowError(n, "external_id", "external_id is longer than 40 characters"))
    if not external_id and stem:
        # Нет ID в файле — делаем стабильный ID из текста, чтобы повторный импорт обновлял, а не дублировал.
        external_id = "H-" + hashlib.sha1(text_only(stem).encode("utf-8")).hexdigest()[:12]

    if errors:
        return None, errors
    return ParsedQuestion(
        row=n, external_id=external_id, skill_id=skill[0], skill_code=skill[1], difficulty=difficulty, qtype=qtype,
        stimulus_html=clean_html(_get(row, cols["stimulus_html"])), stem_html=stem,
        explanation_html=clean_html(_get(row, cols["explanation_html"])), spr_answers=spr_answers, source=source,
        is_active=_truthy(_get(row, cols["is_active"]), bool(defaults.get("is_active", True))),
        choices=choices if qtype == "mcq" else [], correct_label=correct_label,
    ), []


QUESTION_REQUIRED = ("skill", "difficulty", "stem_html", "correct_answer")

UPSERT_QUESTION = text("""
INSERT INTO questions (external_id, skill_id, difficulty, qtype, stimulus_html, stem_html, explanation_html,
                       spr_answers, source, is_active)
VALUES (:external_id, :skill_id, CAST(:difficulty AS sat.difficulty_level), CAST(:qtype AS sat.question_type),
        :stimulus_html, :stem_html, :explanation_html, CAST(:spr_answers AS text[]),
        CAST(:source AS sat.question_source), :is_active)
ON CONFLICT (external_id) DO UPDATE
   SET skill_id = EXCLUDED.skill_id, difficulty = EXCLUDED.difficulty, qtype = EXCLUDED.qtype,
       stimulus_html = EXCLUDED.stimulus_html, stem_html = EXCLUDED.stem_html,
       explanation_html = EXCLUDED.explanation_html, spr_answers = EXCLUDED.spr_answers,
       source = EXCLUDED.source, is_active = EXCLUDED.is_active
RETURNING id, (xmax = 0) AS inserted
""")


def _save_question(db: Session, q: ParsedQuestion) -> bool:
    row = db.execute(UPSERT_QUESTION, {
        "external_id": q.external_id, "skill_id": q.skill_id, "difficulty": q.difficulty, "qtype": q.qtype,
        "stimulus_html": q.stimulus_html, "stem_html": q.stem_html, "explanation_html": q.explanation_html,
        "spr_answers": q.spr_answers, "source": q.source, "is_active": q.is_active,
    }).one()
    # Варианты заменяются целиком: так не нарушается индекс «один правильный вариант» в промежуточном состоянии.
    db.execute(text("DELETE FROM answer_choices WHERE question_id = :id"), {"id": row.id})
    for label, html in q.choices:
        db.execute(text("INSERT INTO answer_choices (question_id, label, content_html, is_correct) "
                        "VALUES (:q, :l, :c, :ok)"), {"q": row.id, "l": label, "c": html, "ok": label == q.correct_label})
    return bool(row.inserted)   # xmax = 0 у только что вставленной строки, у обновлённой — id транзакции


def import_questions(db: Session, content: bytes, filename: str, mapping: dict[str, Any] | None = None,
                     dry_run: bool = True, user_id: int | None = None) -> ImportReport:
    spec = (mapping or load_mapping()).get("questions")
    if not spec:
        raise ImportFormatError("The mapping has no 'questions' section")
    headers, rows = read_csv(content, spec.get("format", {}))
    cols = resolve_columns(headers, spec.get("columns", {}))
    for fld in ("external_id", "skill", "difficulty", "qtype", "stimulus_html", "stem_html", "explanation_html",
                "correct_answer", "source", "is_active"):
        cols.setdefault(fld, None)
    report = ImportReport("questions", filename, dry_run, rows_total=len(rows), columns_found=headers,
                          columns_mapped=cols, missing_required=[f for f in QUESTION_REQUIRED if not cols.get(f)])
    if report.missing_required:
        report.status = "failed"
        report.rows_failed = len(rows)
        report.errors.append(RowError(1, None, "required columns not found: " + ", ".join(report.missing_required)))
        return _log_job(report, user_id)

    skills = _skills(db)
    parsed: list[ParsedQuestion] = []
    seen: dict[str, int] = {}
    for i, row in enumerate(rows, start=2):
        if not any(row.values()):
            report.rows_total -= 1
            continue
        q, errors = parse_question_row(row, i, cols, spec, headers, skills)
        if q and q.external_id in seen:
            errors = [RowError(i, "external_id", f"duplicate external_id '{q.external_id}' (also in row {seen[q.external_id]})")]
            q = None
        report.errors.extend(errors)
        if q:
            seen[q.external_id] = i
            parsed.append(q)
    report.rows_valid, report.rows_failed = len(parsed), report.rows_total - len(parsed)
    existing = set(db.execute(text("SELECT external_id FROM questions WHERE external_id = ANY(:ids)"),
                              {"ids": [q.external_id for q in parsed]}).scalars())
    report.preview = [{
        "row": q.row, "external_id": q.external_id, "skill": q.skill_code, "difficulty": q.difficulty, "qtype": q.qtype,
        "stem": text_only(q.stimulus_html or q.stem_html)[:120], "choices": len(q.choices),
        "correct": q.correct_label or " | ".join(q.spr_answers or []), "action": "update" if q.external_id in existing else "insert",
    } for q in parsed[:PREVIEW_ROWS]]

    if dry_run:
        report.updated = sum(q.external_id in existing for q in parsed)
        report.inserted = len(parsed) - report.updated
        return _log_job(report, user_id)
    try:
        if user_id:
            set_audit_user(db, user_id)            # триггер аудита запишет автора изменений
        for q in parsed:
            if _save_question(db, q):
                report.inserted += 1
            else:
                report.updated += 1
        db.commit()                                # весь файл — одна транзакция
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        report.status = "failed"
        report.inserted = report.updated = 0
        report.errors.append(RowError(0, None, f"database error, nothing was imported: {exc}"))
    return _log_job(report, user_id)


# ----------------------------------------------------------------- vocabulary
VOCAB_REQUIRED = ("word", "part_of_speech", "definition_en")

UPSERT_WORD = text("""
INSERT INTO vocab_words (word, part_of_speech, definition_en, translation_ru, translation_kk, example_sentence, synonyms, level)
VALUES (:word, :pos, :definition, :ru, :kk, :example, CAST(:synonyms AS text[]), :level)
ON CONFLICT ((lower(word))) DO UPDATE
   SET part_of_speech = EXCLUDED.part_of_speech, definition_en = EXCLUDED.definition_en,
       translation_ru = EXCLUDED.translation_ru, translation_kk = EXCLUDED.translation_kk,
       example_sentence = EXCLUDED.example_sentence, synonyms = EXCLUDED.synonyms, level = EXCLUDED.level
RETURNING id, (xmax = 0) AS inserted
""")


def import_vocab(db: Session, content: bytes, filename: str, mapping: dict[str, Any] | None = None,
                 dry_run: bool = True, user_id: int | None = None) -> ImportReport:
    spec = (mapping or load_mapping()).get("vocab")
    if not spec:
        raise ImportFormatError("The mapping has no 'vocab' section")
    headers, rows = read_csv(content, spec.get("format", {}))
    cols = resolve_columns(headers, spec.get("columns", {}))
    report = ImportReport("vocab", filename, dry_run, rows_total=len(rows), columns_found=headers, columns_mapped=cols,
                          missing_required=[f for f in VOCAB_REQUIRED if not cols.get(f)])
    if report.missing_required:
        report.status = "failed"
        report.rows_failed = len(rows)
        report.errors.append(RowError(1, None, "required columns not found: " + ", ".join(report.missing_required)))
        return _log_job(report, user_id)

    pos_map = {str(k).lower(): v for k, v in spec.get("pos_map", {}).items()}
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, row in enumerate(rows, start=2):
        if not any(row.values()):
            report.rows_total -= 1
            continue
        errors: list[RowError] = []
        word = _get(row, cols["word"])
        pos = pos_map.get(_get(row, cols["part_of_speech"]).lower())
        definition = _get(row, cols["definition_en"])
        level_raw = _get(row, cols.get("level")) or str(spec.get("defaults", {}).get("level", 3))
        slug = _get(row, cols.get("list")).lower()
        if not word or len(word) > 60:
            errors.append(RowError(i, "word", "word is empty or longer than 60 characters"))
        elif word.lower() in seen:
            errors.append(RowError(i, "word", f"duplicate word '{word}' in the file"))
        if not pos:
            errors.append(RowError(i, "part_of_speech", f"unknown part of speech '{_get(row, cols['part_of_speech'])}'"))
        if not definition:
            errors.append(RowError(i, "definition_en", "definition is empty"))
        if not level_raw.isdigit() or not 1 <= int(level_raw) <= 5:
            errors.append(RowError(i, "level", "level must be 1–5"))
        if slug and not SLUG_RE.match(slug):
            errors.append(RowError(i, "list", f"'{slug}' is not a valid list slug (lowercase-words-with-dashes)"))
        if errors:
            report.errors.extend(errors)
            continue
        seen.add(word.lower())
        sep = spec.get("synonyms_separator", ";")
        parsed.append({
            "row": i, "word": word, "pos": pos, "definition": definition,
            "ru": _get(row, cols.get("translation_ru")) or None, "kk": _get(row, cols.get("translation_kk")) or None,
            "example": _get(row, cols.get("example_sentence")) or None,
            "synonyms": [s.strip() for s in _get(row, cols.get("synonyms")).split(sep) if s.strip()],
            "level": int(level_raw), "list": slug or None,
        })
    report.rows_valid, report.rows_failed = len(parsed), report.rows_total - len(parsed)
    existing = set(db.execute(text("SELECT lower(word) FROM vocab_words WHERE lower(word) = ANY(:w)"),
                              {"w": [p["word"].lower() for p in parsed]}).scalars())
    report.preview = [{"row": p["row"], "word": p["word"], "part_of_speech": p["pos"], "definition": p["definition"][:100],
                       "ru": p["ru"], "kk": p["kk"], "list": p["list"],
                       "action": "update" if p["word"].lower() in existing else "insert"} for p in parsed[:PREVIEW_ROWS]]
    if dry_run:
        report.updated = sum(p["word"].lower() in existing for p in parsed)
        report.inserted = len(parsed) - report.updated
        return _log_job(report, user_id)
    try:
        for p in parsed:
            saved = db.execute(UPSERT_WORD, {k: p[k] for k in ("word", "pos", "definition", "ru", "kk", "example",
                                                               "synonyms", "level")}).one()
            report.inserted += int(bool(saved.inserted))
            report.updated += int(not saved.inserted)
            if p["list"]:
                _attach_to_list(db, p["list"], saved.id)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        report.status = "failed"
        report.inserted = report.updated = 0
        report.errors.append(RowError(0, None, f"database error, nothing was imported: {exc}"))
    return _log_job(report, user_id)


def _attach_to_list(db: Session, slug: str, word_id: int) -> None:
    list_id = db.execute(text("SELECT id FROM vocab_lists WHERE slug = :s"), {"s": slug}).scalar()
    if list_id is None:
        list_id = db.execute(text(
            "INSERT INTO vocab_lists (title, slug, description, sort_order) "
            "VALUES (:t, :s, 'Imported list', (SELECT coalesce(max(sort_order), 0) + 1 FROM vocab_lists)) RETURNING id"),
            {"t": slug.replace("-", " ").title(), "s": slug}).scalar_one()
    db.execute(text(
        "INSERT INTO vocab_list_words (list_id, word_id, position) "
        "VALUES (:l, :w, (SELECT coalesce(max(position), 0) + 1 FROM vocab_list_words WHERE list_id = :l)) "
        "ON CONFLICT (list_id, word_id) DO NOTHING"), {"l": list_id, "w": word_id})


# ----------------------------------------------------------------- journal
def _log_job(report: ImportReport, user_id: int | None) -> ImportReport:
    """import_jobs is written in its OWN transaction: the log survives even if the import was rolled back."""
    with SessionLocal() as log:
        report.job_id = log.execute(text("""
            INSERT INTO import_jobs (kind, filename, is_dry_run, status, rows_total, rows_inserted, rows_updated,
                                     rows_failed, errors, created_by, started_at, finished_at)
            VALUES (CAST(:kind AS sat.import_kind), :filename, :dry, CAST(:status AS sat.import_status), :total,
                    :ins, :upd, :failed, CAST(:errors AS jsonb), :user_id, :now, :now)
            RETURNING id
        """), {
            "kind": report.kind, "filename": report.filename[:255], "dry": report.dry_run, "status": report.status,
            "total": report.rows_total, "ins": report.inserted, "upd": report.updated, "failed": report.rows_failed,
            "errors": json.dumps([e.__dict__ for e in report.errors[:MAX_ERRORS_STORED]], ensure_ascii=False),
            "user_id": user_id, "now": utcnow(),
        }).scalar_one()
        log.commit()
    return report
