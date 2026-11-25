from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

DATA = Path(__file__).resolve().parents[2] / "data"
API = "/api/v1/admin/import"


@pytest.fixture(scope="module", autouse=True)
def cleanup_imported_rows():
    """Импорт меняет общую тестовую базу — после модуля убираем всё, что он добавил."""
    yield
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        db.execute(text("DELETE FROM questions WHERE external_id LIKE 'QI-%' OR external_id LIKE 'QJ-%' "
                        "OR external_id LIKE 'QX-%'"))
        words = [line.split(",")[0] for line in (DATA / "vocab.csv").read_text(encoding="utf-8").splitlines()[1:]]
        db.execute(text("DELETE FROM vocab_words WHERE word = ANY(:w)"), {"w": words})
        db.execute(text("DELETE FROM vocab_lists WHERE slug = 'data-and-graphs'"))
        db.commit()


def upload(client, headers, kind, name, dry_run, content=None):
    body = content if content is not None else (DATA / name).read_bytes()
    return client.post(f"{API}/{kind}", headers=headers, params={"dry_run": str(dry_run).lower()},
                       files={"file": (name, body, "text/csv")})


def count(sql, **params):
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        return db.execute(text(sql), params).scalar()


def test_dry_run_reports_without_writing(client, admin_headers):
    before = count("SELECT count(*) FROM questions")
    r = upload(client, admin_headers, "questions", "sample_questions_with_errors.csv", True).json()
    assert r["dry_run"] is True and r["rows_total"] == 4 and r["rows_valid"] == 1 and r["rows_failed"] == 3
    messages = {(e["row"], e["field"]) for e in r["errors"]}
    assert {(2, "skill"), (3, "difficulty"), (3, "choices"), (4, "correct_answer")} <= messages
    assert r["columns_mapped"]["stem_html"] == "question" and r["missing_required"] == []
    assert r["preview"][0]["external_id"] == "QI-104" and r["preview"][0]["action"] == "insert"
    assert count("SELECT count(*) FROM questions") == before
    job = count("SELECT is_dry_run::int FROM import_jobs WHERE id = :id", id=r["job_id"])
    assert job == 1


def test_commit_then_reimport_updates_not_duplicates(client, admin_headers):
    first = upload(client, admin_headers, "questions", "sample_questions.csv", False).json()
    assert first["status"] == "completed" and first["inserted"] + first["updated"] == 12 and first["rows_failed"] == 0
    total = count("SELECT count(*) FROM questions")
    second = upload(client, admin_headers, "questions", "sample_questions.csv", False).json()
    assert second["inserted"] == 0 and second["updated"] == 12
    assert count("SELECT count(*) FROM questions") == total                       # повторный импорт не дублирует
    assert count("SELECT count(*) FROM answer_choices WHERE question_id = "
                 "(SELECT id FROM questions WHERE external_id = 'QI-002')") == 4
    assert count("SELECT label FROM answer_choices WHERE is_correct AND question_id = "
                 "(SELECT id FROM questions WHERE external_id = 'QI-002')") == "B"     # верный ответ задан текстом
    assert count("SELECT spr_answers::text FROM questions WHERE external_id = 'QI-010'") == "{1/4,.25,0.25}"
    admin_id = count("SELECT id FROM users WHERE email = 'admin@example.com'")
    assert count("SELECT changed_by FROM question_audit WHERE action = 'U' AND question_id = "
                 "(SELECT id FROM questions WHERE external_id = 'QI-001') ORDER BY id DESC LIMIT 1") == admin_id


def test_json_choices_mode_and_html_sanitising(client, admin_headers):
    r = upload(client, admin_headers, "questions", "sample_questions_json.csv", False).json()
    assert r["status"] == "completed" and r["rows_valid"] == 2
    assert count("SELECT label FROM answer_choices WHERE is_correct AND question_id = "
                 "(SELECT id FROM questions WHERE external_id = 'QJ-001')") == "B"     # "15" = текст варианта B
    evil = ("question_id,skill,difficulty,question,choice_a,choice_b,choice_c,choice_d,correct_answer\n"
            'QX-1,BOU,E,"<p onclick=""x()"">Safe<script>alert(1)</script></p>",a,b,c,d,A\n').encode()
    upload(client, admin_headers, "questions", "evil.csv", False, evil)
    assert count("SELECT stem_html FROM questions WHERE external_id = 'QX-1'") == "<p>Safe</p>"


def test_missing_required_columns(client, admin_headers):
    r = upload(client, admin_headers, "questions", "bad.csv", True, b"foo,bar\n1,2\n").json()
    assert r["status"] == "failed" and set(r["missing_required"]) == {"skill", "difficulty", "stem_html", "correct_answer"}


def test_vocab_import_creates_list_and_upserts(client, admin_headers, student_headers):
    first = upload(client, admin_headers, "vocab", "vocab.csv", False).json()
    assert first["status"] == "completed" and first["rows_valid"] == 15
    again = upload(client, admin_headers, "vocab", "vocab.csv", False).json()
    assert again["inserted"] == 0 and again["updated"] == 15
    lists = client.get("/api/v1/vocab/lists", headers=student_headers).json()
    imported = next(l for l in lists if l["slug"] == "data-and-graphs")
    assert imported["word_count"] == 15 and imported["title"] == "Data And Graphs"


def test_import_history(client, admin_headers):
    jobs = client.get("/api/v1/admin/import-jobs", headers=admin_headers).json()
    assert jobs and {"questions", "vocab"} >= {j["kind"] for j in jobs}
    assert jobs[0]["created_by_name"] == "Qadam Admin"
