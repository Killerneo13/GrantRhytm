from __future__ import annotations

API = "/api/v1/vocab"


def test_lists_have_25_words_and_progress(client, student_headers):
    lists = client.get(f"{API}/lists", headers=student_headers).json()
    assert len(lists) == 6 and all(l["word_count"] == 25 for l in lists)
    first = lists[0]
    assert first["slug"] == "academic-verbs"
    p = first["progress"]
    assert p["new"] + p["learning"] + p["review"] + p["mastered"] == 25
    assert sum(l["due"] for l in lists) > 0


def test_list_words_with_translations_and_status_filter(client, student_headers):
    data = client.get(f"{API}/lists/tone-and-attitude/words", headers=student_headers).json()
    assert data["list"]["title"] == "Tone and Attitude" and len(data["words"]) == 25
    word = data["words"][0]
    assert word["translation_ru"] and word["translation_kk"] and word["synonyms"]
    mastered = client.get(f"{API}/lists/academic-verbs/words", headers=student_headers, params={"status": "mastered"}).json()
    assert mastered["words"] and all(w["status"] == "mastered" for w in mastered["words"])
    assert client.get(f"{API}/lists/nope/words", headers=student_headers).status_code == 404


def test_fuzzy_search_finds_typos(client, student_headers):
    results = client.get(f"{API}/search", headers=student_headers, params={"q": "ambigous"}).json()
    assert results[0]["word"] == "ambiguous" and results[0]["similarity"] > 0.3
    prefix = client.get(f"{API}/search", headers=student_headers, params={"q": "corr"}).json()
    assert "corroborate" in [r["word"] for r in prefix]


def test_review_runs_sm2_logs_and_awards_xp_once(client, new_user):
    word = client.get(f"{API}/lists/academic-verbs/words", headers=new_user["headers"]).json()["words"][0]
    assert word["status"] == "new"
    first = client.post(f"{API}/review", headers=new_user["headers"], json={"word_id": word["id"], "grade": 4}).json()
    assert first["interval_days"] == 1 and first["repetitions"] == 1 and first["status"] == "learning"
    assert first["xp_awarded"] == 2
    # Слово не «к повторению» (due завтра) — повтор не даёт XP, но SM-2 работает.
    second = client.post(f"{API}/review", headers=new_user["headers"], json={"word_id": word["id"], "grade": 5}).json()
    assert second["interval_days"] == 6 and second["xp_awarded"] == 0
    again = client.post(f"{API}/review", headers=new_user["headers"], json={"word_id": word["id"], "grade": 1}).json()
    assert again["repetitions"] == 0 and again["interval_days"] == 1
    dashboard = client.get("/api/v1/stats/dashboard", headers=new_user["headers"]).json()
    assert dashboard["daily_goal"]["words_done"] == 3 and dashboard["streak"] == 1
    assert client.post(f"{API}/review", headers=new_user["headers"], json={"word_id": word["id"], "grade": 2}).status_code == 422


def test_due_words(client, student_headers):
    due = client.get(f"{API}/review/due", headers=student_headers).json()
    assert due and all(w["is_due"] for w in due)
    in_list = client.get(f"{API}/review/due", headers=student_headers, params={"list": "academic-verbs"}).json()
    assert {w["list_slug"] for w in in_list} <= {"academic-verbs"}


def test_quiz_distractors_from_same_list(client, student_headers):
    quiz = client.get(f"{API}/quiz", headers=student_headers, params={"list": "advanced-words", "n": 5}).json()
    assert len(quiz["questions"]) == 5
    list_ids = {w["id"] for w in client.get(f"{API}/lists/advanced-words/words", headers=student_headers).json()["words"]}
    for q in quiz["questions"]:
        option_ids = [o["word_id"] for o in q["options"]]
        assert len(option_ids) == 4 and len(set(option_ids)) == 4
        assert q["word_id"] in option_ids and set(option_ids) <= list_ids
