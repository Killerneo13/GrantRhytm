from __future__ import annotations

from sqlalchemy import text

from tests.test_practice import correct_answer


def _db():
    from app.core.database import SessionLocal
    return SessionLocal()


def diagnostic_id(client, headers) -> int:
    tests = client.get("/api/v1/mock-tests", headers=headers).json()
    test = next(t for t in tests if t["slug"] == "qadam-diagnostic")
    assert test["total_questions"] == 24 and [s["code"] for s in test["sections"]] == ["RW", "MATH"]
    return test["id"]


def answer_module(client, headers, current, n_correct):
    """Answer the first n_correct questions correctly and the rest with a wrong value."""
    module = current["module"]
    for i, item in enumerate(module["questions"]):
        q = item["question"]
        if i < n_correct:
            body = correct_answer(q["id"])
        elif q["qtype"] == "mcq":
            right = correct_answer(q["id"])["selected_label"]
            body = {"selected_label": next(l for l in "ABCD" if l != right)}
        else:
            body = {"spr_response": "99999"}
        r = client.put(f"/api/v1/test-attempts/{current['attempt_id']}/answers", headers=headers,
                       json={"question_id": q["id"], **body, "is_flagged": i == 0, "time_spent_ms": 20000})
        assert r.status_code == 200, r.text
    return client.post(f"/api/v1/test-attempts/{current['attempt_id']}/submit-module", headers=headers,
                       json={"module_attempt_id": module["module_attempt_id"]}).json()


def test_full_adaptive_flow(client, new_user):
    h = new_user["headers"]
    test_id = diagnostic_id(client, h)
    current = client.post(f"/api/v1/mock-tests/{test_id}/attempts", headers=h).json()
    attempt = current["attempt_id"]
    m = current["module"]
    assert current["stage"] == "module" and m["section_code"] == "RW" and m["module_no"] == 1 and m["index"] == 1
    assert len(m["questions"]) == 6 and 0 < m["remaining_sec"] <= 420
    assert "explanation_html" not in str(current) and "is_correct" not in str(m["questions"])

    # Перезагрузка страницы = повторный POST/GET: та же попытка, тот же модуль.
    assert client.post(f"/api/v1/mock-tests/{test_id}/attempts", headers=h).json()["attempt_id"] == attempt

    rw1 = answer_module(client, h, current, n_correct=5)          # 5/6 ≥ 0.6 → harder
    assert rw1["next"] == "module" and rw1["module2_variant"] == "harder"
    assert rw1["current"]["module"]["variant"] == "harder" and rw1["current"]["module"]["index"] == 2

    rw2 = answer_module(client, h, rw1["current"], n_correct=6)
    assert rw2["next"] == "break" and rw2["current"]["break_info"]["next_section"] == "Math"
    assert client.get(f"/api/v1/test-attempts/{attempt}/current", headers=h).json()["stage"] == "break"

    math1 = client.post(f"/api/v1/test-attempts/{attempt}/continue", headers=h).json()
    assert math1["module"]["section_code"] == "MATH" and math1["module"]["index"] == 3
    m1 = answer_module(client, h, math1, n_correct=2)              # 2/6 < 0.6 → easier
    assert m1["module2_variant"] == "easier"
    done = answer_module(client, h, m1["current"], n_correct=3)
    assert done["next"] == "finished" and done["current"]["stage"] == "finished"

    report = client.get(f"/api/v1/test-attempts/{attempt}/report", headers=h).json()
    # R&W: 11/12 = 91.7% harder → 200 + 600·0.92^0.85 = 760; Math: 5/12 = 41.7% easier → 200 + 440·0.42 = 380
    assert (report["rw_scaled"], report["math_scaled"], report["total_scaled"]) == (760, 380, 1140)
    rw = report["sections"][0]
    assert [(mod["variant"], mod["correct"], mod["total"]) for mod in rw["modules"]] == [("standard", 5, 6), ("harder", 6, 6)]
    assert sum(d["total"] for d in rw["domains"]) == 12
    assert len(report["questions"]) == 24 and report["questions"][0]["is_flagged"] is True
    assert client.get("/api/v1/auth/me", headers=h).json()["xp"] == 100    # ответы теста XP не дают, тест +100
    assert client.get("/api/v1/test-attempts", headers=h).json()[0]["total_scaled"] == 1140
    assert client.put(f"/api/v1/test-attempts/{attempt}/answers", headers=h,
                      json={"question_id": 1, "selected_label": "A"}).status_code == 409


def test_autosave_is_upsert_and_cannot_return_to_submitted_module(client, new_user):
    h = new_user["headers"]
    current = client.post(f"/api/v1/mock-tests/{diagnostic_id(client, h)}/attempts", headers=h).json()
    attempt, module = current["attempt_id"], current["module"]
    q = module["questions"][0]["question"]
    url = f"/api/v1/test-attempts/{attempt}/answers"
    client.put(url, headers=h, json={"question_id": q["id"], "selected_label": "A", "time_spent_ms": 1000})
    saved = client.put(url, headers=h, json={"question_id": q["id"], "selected_label": "B", "is_flagged": True,
                                              "time_spent_ms": 500}).json()
    assert saved["answered"] == 1 and saved["flagged"] == 1
    with _db() as db:
        rows = db.execute(text("SELECT selected_label, time_spent_ms FROM question_attempts "
                               "WHERE test_module_attempt_id = :m"), {"m": module["module_attempt_id"]}).all()
    assert rows == [("B", 1500)]
    restored = client.get(f"/api/v1/test-attempts/{attempt}/current", headers=h).json()
    assert restored["module"]["answers"][0]["selected_label"] == "B"

    client.post(f"/api/v1/test-attempts/{attempt}/submit-module", headers=h, json={"module_attempt_id": module["module_attempt_id"]})
    again = client.post(f"/api/v1/test-attempts/{attempt}/submit-module", headers=h, json={"module_attempt_id": module["module_attempt_id"]})
    assert again.status_code == 409 and again.json()["error"]["code"] == "module_closed"
    other = client.put(url, headers=h, json={"question_id": q["id"], "selected_label": "C"})
    assert other.status_code == 422      # вопрос из сданного модуля


def test_expired_module_is_submitted_by_the_server(client, new_user):
    h = new_user["headers"]
    current = client.post(f"/api/v1/mock-tests/{diagnostic_id(client, h)}/attempts", headers=h).json()
    with _db() as db:
        db.execute(text("UPDATE test_module_attempts SET started_at = now() - interval '1 hour' WHERE id = :id"),
                   {"id": current["module"]["module_attempt_id"]})
        db.commit()
    late = client.put(f"/api/v1/test-attempts/{current['attempt_id']}/answers", headers=h,
                      json={"question_id": current["module"]["questions"][0]["question"]["id"], "selected_label": "A"})
    assert late.status_code == 409 and late.json()["error"]["code"] == "time_up"
    now = client.get(f"/api/v1/test-attempts/{current['attempt_id']}/current", headers=h).json()
    assert now["module"]["module_no"] == 2 and now["module"]["variant"] == "easier"    # 0 ответов → easier
    assert now["module"]["remaining_sec"] > 400                                        # модуль 2 начался сейчас


def test_finish_early_and_report_guard(client, new_user, student_headers):
    h = new_user["headers"]
    current = client.post(f"/api/v1/mock-tests/{diagnostic_id(client, h)}/attempts", headers=h).json()
    attempt = current["attempt_id"]
    assert client.get(f"/api/v1/test-attempts/{attempt}/report", headers=h).status_code == 409
    report = client.post(f"/api/v1/test-attempts/{attempt}/finish", headers=h).json()
    assert report["total_scaled"] == 400        # ничего не отвечено → 200 + 200
    assert client.get(f"/api/v1/test-attempts/{attempt}/report", headers=student_headers).status_code == 404


def test_score_estimate(client, student_headers):
    r = client.post("/api/v1/tools/score-estimate", headers=student_headers,
                    json={"rw_module1": 20, "rw_module2": 20, "math_module1": 10, "math_module2": 12}).json()
    assert r["rw"]["variant"] == "harder" and r["rw"]["percent"] == 74.1 and r["rw"]["scaled"] == 660
    assert r["math"]["variant"] == "easier" and r["math"]["scaled"] == 420
    assert r["total"] == 1080 and r["low"] == 1040
    forced = client.post("/api/v1/tools/score-estimate", headers=student_headers,
                         json={"rw_module1": 27, "rw_module2": 27, "math_module1": 22, "math_module2": 22,
                               "rw_variant": "easier"}).json()
    assert forced["rw"]["scaled"] == 640 and forced["math"]["scaled"] == 800
    bad = client.post("/api/v1/tools/score-estimate", headers=student_headers,
                      json={"rw_module1": 28, "rw_module2": 0, "math_module1": 0, "math_module2": 0})
    assert bad.status_code == 422
