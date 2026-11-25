from __future__ import annotations

from sqlalchemy import text

API = "/api/v1/questions"


def _db():
    from app.core.database import SessionLocal
    return SessionLocal()


def question_id(external_id: str) -> int:
    with _db() as db:
        return db.execute(text("SELECT id FROM questions WHERE external_id = :e"), {"e": external_id}).scalar_one()


def test_taxonomy_has_29_skills(client, student_headers):
    sections = client.get("/api/v1/taxonomy", headers=student_headers).json()
    assert [s["code"] for s in sections] == ["RW", "MATH"]
    skills = [sk for s in sections for d in s["domains"] for sk in d["skills"]]
    assert len(skills) == 29
    assert sum(sk["question_count"] for sk in skills) >= 58


def test_list_paginates_and_filters(client, student_headers):
    page = client.get(API, headers=student_headers, params={"page_size": 5}).json()
    assert page["page"] == 1 and page["page_size"] == 5 and len(page["items"]) == 5
    assert page["total"] >= 74

    rw_hard = client.get(API, headers=student_headers,
                         params={"section": "RW", "difficulty": ["hard"], "page_size": 100}).json()
    assert rw_hard["total"] > 0
    assert all(i["skill"]["section_code"] == "RW" and i["difficulty"] == "hard" for i in rw_hard["items"])

    two_skills = client.get(API, headers=student_headers,
                            params={"skills": ["BOU", "TRA"], "page_size": 100}).json()
    assert {i["skill"]["code"] for i in two_skills["items"]} == {"BOU", "TRA"}
    assert two_skills["total"] == 8


def test_status_filters_are_consistent(client, student_headers):
    def total(status):
        return client.get(API, headers=student_headers, params={"status": status}).json()["total"]
    assert total("correct") + total("incorrect") + total("unattempted") == total("all")
    assert total("bookmarked") == 5


def test_search_by_text_and_by_id(client, student_headers):
    found = client.get(API, headers=student_headers, params={"q": "honeybees waggle", "sort": "relevance"}).json()
    assert found["items"][0]["external_id"] == "QD-TRA-01"
    by_external = client.get(API, headers=student_headers, params={"q": "QD-LIN1-0"}).json()
    assert by_external["total"] == 4
    qid = question_id("QD-CIRC-02")
    by_id = client.get(API, headers=student_headers, params={"q": str(qid)}).json()
    assert by_id["items"][0]["id"] == qid


def test_detail_hides_correct_answer(client, student_headers):
    detail = client.get(f"{API}/{question_id('QD-BOU-01')}", headers=student_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert "explanation_html" not in body and "spr_answers" not in body
    assert all(set(choice) == {"label", "content_html"} for choice in body["choices"])
    assert len(body["choices"]) == 4
    assert client.get(f"{API}/999999", headers=student_headers).status_code == 404


def test_check_answer_awards_xp_once_via_trigger(client, new_user):
    qid = question_id("QD-BOU-04")      # hard → 20 XP
    wrong = client.post(f"{API}/{qid}/check", headers=new_user["headers"],
                        json={"selected_label": "A", "time_spent_ms": 30000}).json()
    assert wrong["is_correct"] is False and wrong["correct_label"] == "B" and wrong["xp_awarded"] == 0
    assert wrong["explanation_html"]

    right = client.post(f"{API}/{qid}/check", headers=new_user["headers"],
                        json={"selected_label": "B", "time_spent_ms": 20000}).json()
    assert right["is_correct"] is True and right["xp_awarded"] == 20

    again = client.post(f"{API}/{qid}/check", headers=new_user["headers"], json={"selected_label": "B"}).json()
    assert again["is_correct"] is True and again["xp_awarded"] == 0      # только первый правильный ответ

    with _db() as db:
        events = db.execute(text("SELECT reason, points FROM xp_events WHERE user_id = :u"),
                            {"u": new_user["id"]}).all()
        xp = db.execute(text("SELECT xp FROM users WHERE id = :u"), {"u": new_user["id"]}).scalar_one()
    assert [(e.reason, e.points) for e in events] == [("correct_answer", 20)]
    assert xp == 20


def test_check_spr_answer(client, new_user):
    qid = question_id("QD-PROB-02")     # accepted: 3/10, 0.3
    result = client.post(f"{API}/{qid}/check", headers=new_user["headers"], json={"spr_response": ".3"}).json()
    assert result["is_correct"] is True and result["accepted_answers"] == ["3/10", "0.3"]
    assert result["xp_awarded"] == 10
    wrong_kind = client.post(f"{API}/{qid}/check", headers=new_user["headers"], json={"selected_label": "A"})
    assert wrong_kind.status_code == 422
    assert wrong_kind.json()["error"]["code"] == "wrong_answer_type"


def test_status_changes_after_answer(client, new_user):
    qid = question_id("QD-WIC-01")
    client.post(f"{API}/{qid}/check", headers=new_user["headers"], json={"selected_label": "B"})
    incorrect = client.get(API, headers=new_user["headers"], params={"status": "incorrect"}).json()
    assert [i["id"] for i in incorrect["items"]] == [qid]
    client.post(f"{API}/{qid}/check", headers=new_user["headers"], json={"selected_label": "A"})
    assert client.get(API, headers=new_user["headers"], params={"status": "incorrect"}).json()["total"] == 0
    assert client.get(API, headers=new_user["headers"], params={"status": "correct"}).json()["total"] == 1


def test_bookmark_and_note(client, new_user):
    qid = question_id("QD-SYS-02")
    assert client.post(f"{API}/{qid}/bookmark", headers=new_user["headers"]).json() == {"bookmarked": True}
    assert client.post(f"{API}/{qid}/bookmark", headers=new_user["headers"]).status_code == 200  # идемпотентно
    marked = client.get(API, headers=new_user["headers"], params={"status": "bookmarked"}).json()
    assert [i["id"] for i in marked["items"]] == [qid]

    note = client.put(f"{API}/{qid}/note", headers=new_user["headers"], json={"body": "Graph both lines"}).json()
    assert note["body"] == "Graph both lines"
    client.put(f"{API}/{qid}/note", headers=new_user["headers"], json={"body": "Use substitution"})
    assert client.get(f"{API}/{qid}", headers=new_user["headers"]).json()["note"] == "Use substitution"
    cleared = client.put(f"{API}/{qid}/note", headers=new_user["headers"], json={"body": "  "}).json()
    assert cleared["body"] is None

    assert client.delete(f"{API}/{qid}/bookmark", headers=new_user["headers"]).json() == {"bookmarked": False}


def test_neighbors_follow_filters(client, student_headers):
    params = {"skills": ["BOU"], "sort": "id"}
    ids = [i["id"] for i in client.get(API, headers=student_headers, params=params).json()["items"]]
    middle = client.get(f"{API}/{ids[1]}/neighbors", headers=student_headers, params=params).json()
    assert middle == {"prev_id": ids[0], "next_id": ids[2], "position": 2, "total": 4}
    first = client.get(f"{API}/{ids[0]}/neighbors", headers=student_headers, params=params).json()
    assert first["prev_id"] is None
