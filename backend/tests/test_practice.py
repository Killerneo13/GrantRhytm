from __future__ import annotations

from sqlalchemy import text

from tests.test_questions import question_id

API = "/api/v1/practice-sessions"


def correct_answer(question_id_: int) -> dict:
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        row = db.execute(text(
            "SELECT q.qtype, q.spr_answers, (SELECT label FROM answer_choices WHERE question_id = q.id AND is_correct) AS label "
            "FROM questions q WHERE q.id = :id"), {"id": question_id_}).mappings().one()
    return {"spr_response": row["spr_answers"][0]} if row["qtype"] == "spr" else {"selected_label": row["label"]}


def test_create_session_balances_difficulty(client, new_user):
    response = client.post(API, headers=new_user["headers"], json={"filters": {"section": "MATH"}, "count": 9})
    assert response.status_code == 201, response.text
    session = response.json()
    assert session["question_count"] == 9 and session["mode"] == "practice" and session["time_limit_sec"] is None
    difficulties = [item["question"]["difficulty"] for item in session["items"]]
    assert {d: difficulties.count(d) for d in set(difficulties)} == {"easy": 3, "medium": 3, "hard": 3}
    assert all(item["question"]["skill"]["section_code"] == "MATH" for item in session["items"])
    assert "explanation_html" not in str(session)


def test_practice_mode_returns_feedback_and_finish_awards_xp(client, new_user):
    session = client.post(API, headers=new_user["headers"], json={"filters": {"skills": ["BOU"]}, "count": 2}).json()
    first = session["items"][0]["question"]["id"]
    result = client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                         json={"question_id": first, **correct_answer(first), "time_spent_ms": 15000}).json()
    assert result["is_correct"] is True and result["reveal"]["explanation_html"] and result["xp_awarded"] > 0

    again = client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                        json={"question_id": first, "selected_label": "A"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_answered"

    assert client.get(f"{API}/{session['id']}/results", headers=new_user["headers"]).status_code == 409
    finished = client.post(f"{API}/{session['id']}/finish", headers=new_user["headers"]).json()
    assert finished["answered"] == 1 and finished["correct"] == 1 and finished["percent"] == 50.0
    assert finished["xp_earned"] == result["xp_awarded"] + 20
    assert finished["items"][1]["answered"] is False and finished["items"][1]["reveal"]["correct_label"]
    me = client.get("/api/v1/auth/me", headers=new_user["headers"]).json()
    assert me["xp"] == result["xp_awarded"] + 20

    closed = client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                         json={"question_id": session["items"][1]["question"]["id"], "selected_label": "A"})
    assert closed.status_code == 409


def test_timed_mode_hides_results_until_finish(client, new_user):
    session = client.post(API, headers=new_user["headers"],
                          json={"filters": {"section": "RW"}, "count": 3, "mode": "timed"}).json()
    assert session["time_limit_sec"] == 270 and 0 < session["remaining_sec"] <= 270
    qid = session["items"][0]["question"]["id"]
    saved = client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                        json={"question_id": qid, "selected_label": "A"}).json()
    assert saved["saved"] is True and saved["is_correct"] is None and saved["reveal"] is None
    reloaded = client.get(f"{API}/{session['id']}", headers=new_user["headers"]).json()
    assert reloaded["items"][0]["answer"]["selected_label"] == "A"
    assert reloaded["items"][0]["answer"]["is_correct"] is None and reloaded["items"][0]["reveal"] is None
    finished = client.post(f"{API}/{session['id']}/finish", headers=new_user["headers"]).json()
    assert finished["items"][0]["reveal"]["correct_label"] in "ABCD"


def test_question_not_in_session_and_foreign_session(client, new_user, student_headers):
    session = client.post(API, headers=new_user["headers"], json={"filters": {"skills": ["WIC"]}, "count": 1}).json()
    other = question_id("QD-CIRC-02")
    bad = client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                      json={"question_id": other, "spr_response": "6"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "not_in_session"
    assert client.get(f"{API}/{session['id']}", headers=student_headers).status_code == 404


def test_retry_with_exact_question_ids(client, new_user):
    ids = [question_id("QD-TRA-01"), question_id("QD-TRA-02")]
    session = client.post(API, headers=new_user["headers"], json={"question_ids": ids}).json()
    assert [item["question"]["id"] for item in session["items"]] == ids


def test_no_questions_for_filters(client, new_user):
    response = client.post(API, headers=new_user["headers"], json={"filters": {"q": "zzzzqqqxx"}, "count": 5})
    assert response.status_code == 422 and response.json()["error"]["code"] == "no_questions"


def test_mistakes_journal_and_review_session(client, new_user):
    qid = question_id("QD-INF-01")
    client.post(f"/api/v1/questions/{qid}/check", headers=new_user["headers"], json={"selected_label": "A"})
    journal = client.get("/api/v1/mistakes", headers=new_user["headers"]).json()
    assert [m["question_id"] for m in journal["items"]] == [qid] and journal["items"][0]["wrong_attempts"] == 1
    review = client.post("/api/v1/mistakes/review-session", headers=new_user["headers"], json={"count": 5})
    assert review.status_code == 201 and review.json()["mode"] == "mistakes_review"
    session = review.json()
    client.post(f"{API}/{session['id']}/answers", headers=new_user["headers"],
                json={"question_id": qid, "selected_label": "B"})
    assert client.get("/api/v1/mistakes", headers=new_user["headers"]).json()["total"] == 0


def test_demo_student_has_mistakes(client, student_headers):
    journal = client.get("/api/v1/mistakes", headers=student_headers, params={"section": "RW"}).json()
    assert journal["total"] > 0 and all(m["skill"]["section_code"] == "RW" for m in journal["items"])
