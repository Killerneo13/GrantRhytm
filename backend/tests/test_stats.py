from __future__ import annotations


def test_dashboard_for_demo_student(client, student_headers):
    response = client.get("/api/v1/stats/dashboard", headers=student_headers)
    assert response.status_code == 200, response.text
    d = response.json()
    assert d["prediction"]["source"] == "test"
    assert 400 <= d["prediction"]["total"] <= 1600
    assert d["prediction"]["high"] - d["prediction"]["low"] == 80
    assert d["streak"] >= 7
    assert len(d["skills"]) == 29 and len(d["domains"]) == 8 and len(d["sections"]) == 2
    assert len(d["activity"]) >= 78 and sum(day["questions"] for day in d["activity"]) > 100
    assert d["words_due"] > 0
    assert d["leaderboard"]["rank"] is not None and d["leaderboard"]["players"] >= 7
    assert len(d["weak_skills"]) == 3
    assert d["recent"]


def test_dashboard_for_new_student_is_empty_but_valid(client, new_user):
    d = client.get("/api/v1/stats/dashboard", headers=new_user["headers"]).json()
    assert d["prediction"]["source"] == "none" and d["prediction"]["total"] is None
    assert d["streak"] == 0
    assert d["weak_skills"] == [] and len(d["untried_skills"]) == 3
    assert all(day["questions"] == 0 for day in d["activity"])


def test_study_plan(client, student_headers):
    plan = client.get("/api/v1/stats/study-plan", headers=student_headers).json()
    assert plan["days_left"] is not None and plan["days_left"] > 0
    assert 10 <= plan["daily_questions"] <= 60
    assert 5 <= plan["daily_words"] <= 30
    assert len(plan["focus_skills"]) == 5
    priorities = [s["priority"] for s in plan["focus_skills"]]
    assert priorities == sorted(priorities, reverse=True)
    assert plan["weeks"][-1]["mock_test"] is True


def test_activity_and_skills_endpoints(client, student_headers):
    days = client.get("/api/v1/stats/activity", headers=student_headers, params={"weeks": 4}).json()
    assert 22 <= len(days) <= 28
    skills = client.get("/api/v1/stats/skills", headers=student_headers).json()
    assert {s["code"] for s in skills["sections"]} == {"RW", "MATH"}


def test_leaderboard_highlights_me(client, student_headers):
    board = client.get("/api/v1/leaderboard", headers=student_headers).json()
    assert board["me"]["full_name"] == "Aliya Serikova" and board["me"]["is_me"] is True
    ranks = [e["rank"] for e in board["entries"]]
    assert ranks == sorted(ranks)


def test_public_overview_without_login(client):
    data = client.get("/api/v1/public/overview").json()
    assert data["questions"] >= 74 and data["words"] >= 150 and data["students"] >= 7
    assert [t["slug"] for t in data["topics"]][:2] == ["boundaries", "words-in-context"]
    assert len(data["topics"]) == 8
    dates = client.get("/api/v1/public/sat-dates").json()["dates"]
    assert len(dates) == 5 and all(d["date"] > "2000-01-01" for d in dates)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    assert client.get("/api/v1/health").status_code == 200


def test_prediction_from_weighted_accuracy(client, new_user):
    """Без пробного теста прогноз строится по взвешенной точности (≥ 5 ответов в каждом разделе)."""
    from tests.test_practice import correct_answer
    from tests.test_questions import question_id
    h = new_user["headers"]
    for ext in ["QD-BOU-01", "QD-BOU-02", "QD-WIC-01", "QD-WIC-02", "QD-TRA-01",
                "QD-LIN1-01", "QD-LIN1-02", "QD-NLF-01", "QD-PCT-01", "QD-AREA-01"]:
        qid = question_id(ext)
        client.post(f"/api/v1/questions/{qid}/check", headers=h, json=correct_answer(qid))
    p = client.get("/api/v1/stats/dashboard", headers=h).json()["prediction"]
    assert p["source"] == "accuracy" and p["rw"] == 800 and p["math"] == 800 and p["total"] == 1600
    assert p["low"] == 1560 and p["high"] == 1600
