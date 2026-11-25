from __future__ import annotations

from tests.conftest import auth_header

API = "/api/v1/auth"


def test_register_returns_token_and_refresh_cookie(client, new_user):
    me = client.get(f"{API}/me", headers=new_user["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == new_user["email"]
    assert me.json()["role"] == "student"
    assert me.json()["target_score"] == 1400


def test_register_rejects_duplicate_email_case_insensitive(client, new_user):
    response = client.post(f"{API}/register", json={
        "email": new_user["email"].upper(), "password": "Passw0rd!", "full_name": "Copy"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_register_validates_scores_and_password(client):
    response = client.post(f"{API}/register", json={
        "email": "bad@example.com", "password": "short", "full_name": "X", "target_score": 1605})
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    fields = {d["field"] for d in body["details"]}
    assert {"password", "target_score"} <= fields


def test_seed_users_login_with_pgcrypto_hashes(client):
    for email, password in [("student@example.com", "Student123!"), ("admin@example.com", "Admin123!")]:
        response = client.post(f"{API}/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        assert response.json()["token_type"] == "bearer"


def test_wrong_password_and_rate_limit(client, new_user):
    for _ in range(5):
        response = client.post(f"{API}/login", json={"email": new_user["email"], "password": "wrong-pass1"})
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
    blocked = client.post(f"{API}/login", json={"email": new_user["email"], "password": new_user["password"]})
    assert blocked.status_code == 429


def test_refresh_rotates_token_and_detects_reuse(client, new_user):
    login = client.post(f"{API}/login", json={"email": new_user["email"], "password": new_user["password"]})
    old_cookie = login.cookies.get("qadam_refresh")
    assert old_cookie

    refreshed = client.post(f"{API}/refresh")
    assert refreshed.status_code == 200
    assert client.get(f"{API}/me", headers=auth_header(refreshed.json()["access_token"])).status_code == 200
    new_cookie = refreshed.cookies.get("qadam_refresh")
    assert new_cookie and new_cookie != old_cookie

    client.cookies.set("qadam_refresh", old_cookie, path="/api/v1/auth")
    reused = client.post(f"{API}/refresh")
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "refresh_token_reused"
    # После обнаружения повторного использования отозваны ВСЕ токены, включая новый.
    client.cookies.set("qadam_refresh", new_cookie, path="/api/v1/auth")
    assert client.post(f"{API}/refresh").status_code == 401


def test_logout_revokes_refresh_token(client, new_user):
    client.post(f"{API}/login", json={"email": new_user["email"], "password": new_user["password"]})
    assert client.post(f"{API}/logout").status_code == 200
    assert client.post(f"{API}/refresh").status_code == 401


def test_protected_endpoints_need_token(client):
    assert client.get(f"{API}/me").status_code == 401
    bad = client.get(f"{API}/me", headers=auth_header("not-a-jwt"))
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "unauthorized"


def test_update_profile_and_change_password(client, new_user):
    patched = client.patch(f"{API}/me", headers=new_user["headers"],
                           json={"target_score": 1500, "timezone": "Asia/Aqtobe", "sat_date": "2027-03-06"})
    assert patched.status_code == 200
    assert patched.json()["target_score"] == 1500
    assert patched.json()["timezone"] == "Asia/Aqtobe"
    assert client.patch(f"{API}/me", headers=new_user["headers"], json={"timezone": "Mars/Base"}).status_code == 422

    changed = client.post(f"{API}/change-password", headers=new_user["headers"],
                          json={"current_password": new_user["password"], "new_password": "N3wPassword!"})
    assert changed.status_code == 200
    assert client.post(f"{API}/login", json={"email": new_user["email"],
                                             "password": new_user["password"]}).status_code == 401
    assert client.post(f"{API}/login", json={"email": new_user["email"],
                                             "password": "N3wPassword!"}).status_code == 200
