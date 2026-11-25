from __future__ import annotations

import pytest
from sqlalchemy import text

ADMIN = "/api/v1/admin"

QUESTION = {
    "external_id": "QA-TEST-1", "skill_code": "LIN1", "difficulty": "easy", "qtype": "mcq",
    "stem_html": "<p>If \\(x + 2 = 5\\), what is \\(x\\)?</p><script>bad()</script>",
    "explanation_html": "<p>x = 3</p>",
    "choices": [{"label": "A", "content_html": "1"}, {"label": "B", "content_html": "2"},
                {"label": "C", "content_html": "3", "is_correct": True}, {"label": "D", "content_html": "4"}],
}


@pytest.fixture(scope="module", autouse=True)
def cleanup_admin_questions():
    yield
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        # QA-TEST-1 уже имеет попытку (FK RESTRICT) — он остаётся скрытым; остальные удаляем.
        db.execute(text("DELETE FROM questions WHERE external_id LIKE 'QA-%' "
                        "AND NOT EXISTS (SELECT 1 FROM question_attempts a WHERE a.question_id = questions.id)"))
        db.commit()


def test_student_cannot_use_admin_endpoints(client, student_headers):
    for method, path in [("get", "/overview"), ("get", "/questions"), ("post", "/questions"), ("get", "/users"),
                         ("get", "/import-jobs"), ("post", "/leaderboard/refresh"), ("post", "/import/questions")]:
        response = getattr(client, method)(f"{ADMIN}{path}", headers=student_headers)
        assert response.status_code == 403, (method, path, response.status_code)
        assert response.json()["error"]["code"] == "forbidden"
    assert client.get(f"{ADMIN}/overview").status_code == 401


def test_question_crud_with_audit(client, admin_headers, student_headers):
    created = client.post(f"{ADMIN}/questions", headers=admin_headers, json=QUESTION)
    assert created.status_code == 201, created.text
    q = created.json()
    assert "<script>" not in q["stem_html"] and [c["is_correct"] for c in q["choices"]] == [False, False, True, False]
    assert q["audit"][0]["action"] == "I" and q["audit"][0]["changed_by_name"] == "Qadam Admin"

    updated = client.put(f"{ADMIN}/questions/{q['id']}", headers=admin_headers,
                         json={**QUESTION, "difficulty": "medium"}).json()
    assert updated["difficulty"] == "medium"
    assert updated["audit"][0]["action"] == "U" and updated["audit"][0]["changes"]["difficulty"] == {"old": "easy", "new": "medium"}

    # Студент ответил → удаление превращается в скрытие (история защищена FK RESTRICT).
    client.post(f"/api/v1/questions/{q['id']}/check", headers=student_headers, json={"selected_label": "C"})
    hidden = client.delete(f"{ADMIN}/questions/{q['id']}", headers=admin_headers).json()
    assert hidden == {"deleted": False, "deactivated": True, "reason": "The question has history, so it was hidden instead"}
    assert client.get(f"/api/v1/questions/{q['id']}", headers=student_headers).status_code == 404

    fresh = client.post(f"{ADMIN}/questions", headers=admin_headers, json={**QUESTION, "external_id": "QA-TEST-2"}).json()
    assert client.delete(f"{ADMIN}/questions/{fresh['id']}", headers=admin_headers).json()["deleted"] is True
    assert client.get(f"{ADMIN}/questions/{fresh['id']}", headers=admin_headers).status_code == 404


def test_question_validation(client, admin_headers):
    two_correct = {**QUESTION, "external_id": "QA-BAD", "choices": [{**c, "is_correct": True} for c in QUESTION["choices"]]}
    assert client.post(f"{ADMIN}/questions", headers=admin_headers, json=two_correct).status_code == 422
    spr = {**QUESTION, "external_id": "QA-SPR", "qtype": "spr", "spr_answers": ["3"], "choices": []}
    created = client.post(f"{ADMIN}/questions", headers=admin_headers, json=spr).json()
    assert created["spr_answers"] == ["3"] and created["choices"] == []
    duplicate = client.post(f"{ADMIN}/questions", headers=admin_headers, json=spr)
    assert duplicate.status_code == 409 and duplicate.json()["error"]["details"]["constraint"] == "questions_external_id_key"


def test_users_role_and_deactivation(client, admin_headers, new_user):
    users = client.get(f"{ADMIN}/users", headers=admin_headers, params={"q": new_user["email"]}).json()
    target = users["items"][0]
    assert target["email"] == new_user["email"]
    off = client.patch(f"{ADMIN}/users/{target['id']}", headers=admin_headers, json={"is_active": False}).json()
    assert off["is_active"] is False
    assert client.get("/api/v1/auth/me", headers=new_user["headers"]).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": new_user["email"], "password": new_user["password"]})
    assert login.status_code == 403
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    assert client.patch(f"{ADMIN}/users/{me['id']}", headers=admin_headers, json={"role": "student"}).status_code == 409


def test_overview_and_leaderboard_refresh(client, admin_headers):
    o = client.get(f"{ADMIN}/overview", headers=admin_headers).json()
    assert o["students"] >= 7 and o["questions_active"] >= 74 and len(o["by_day"]) == 7
    assert o["hardest"] and all(isinstance(h["accuracy_pct"], float) for h in o["hardest"])
    assert client.post(f"{ADMIN}/leaderboard/refresh", headers=admin_headers).json()["refreshed_at"]


def test_lessons(client, student_headers):
    lessons = client.get("/api/v1/lessons", headers=student_headers).json()
    assert [l["slug"] for l in lessons][:3] == ["boundaries", "words-in-context", "transitions"]
    assert all(3 <= l["question_count"] <= 5 for l in lessons)
    desmos = next(l for l in lessons if l["slug"] == "desmos-practice")
    assert desmos["skill_code"] is None and desmos["section_code"] == "MATH"
    lesson = client.get("/api/v1/lessons/boundaries", headers=student_headers).json()
    assert "Independent vs. dependent" in lesson["content_md"] and lesson["why_md"]
    assert len(lesson["questions"]) == 4 and lesson["prev_slug"] is None and lesson["next_slug"] == "words-in-context"
    assert "explanation_html" not in str(lesson["questions"])
    assert client.get("/api/v1/lessons/nope", headers=student_headers).status_code == 404
