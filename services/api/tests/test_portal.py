from conftest import auth, login
from fastapi.testclient import TestClient

from app.main import app


def admin_login(client):
    credentials = {"username": "review_admin", "password": "review-only-password-4829"}
    assert client.post("/api/v1/portal/admin/setup", json=credentials).status_code == 200
    response = client.post("/api/v1/portal/admin/login", json=credentials)
    assert response.status_code == 200
    return auth(response.json()["access_token"])


def test_admin_boundary_and_secrets(client):
    token, user_id = login(client, "13900000181", "测试家人")
    assert client.get("/api/v1/portal/admin/overview", headers=auth(token)).status_code == 401
    headers = admin_login(client)
    assert (
        client.post(
            "/api/v1/portal/admin/setup", json={"username": "other", "password": "another-password"}
        ).status_code
        == 409
    )
    saved = client.post(
        "/api/v1/portal/admin/assistants",
        headers=headers,
        json={
            "name": "接口测试配置",
            "base_url": "https://example.com/v1",
            "model": "test-model",
            "api_key": "test-secret-not-real",
            "active": True,
        },
    )
    assert saved.status_code == 200
    assert "api_key" not in saved.json()
    public = client.get("/api/v1/portal/assistants")
    assert "test-secret-not-real" not in public.text
    assert public.json()[0]["key_configured"] is True
    assert (
        client.patch(
            f"/api/v1/portal/admin/users/{user_id}", headers=headers, json={"status": "disabled"}
        ).status_code
        == 200
    )
    assert client.get("/api/v1/me", headers=auth(token)).status_code == 401
    backup = client.get("/api/v1/portal/admin/backup", headers=headers)
    assert backup.status_code == 200
    assert backup.content.startswith(b"SQLite format 3")


def test_profile_and_chat_survive_new_client(client):
    token, _ = login(client, "13900000182", "持久化测试")
    headers = auth(token)
    profile = {
        "name": "已保存的称呼",
        "bio": "重开仍保存",
        "city": "肇庆",
        "avatar": "",
        "elder_mode": True,
    }
    assert client.put("/api/v1/portal/profile", headers=headers, json=profile).status_code == 200
    response = client.post("/api/v1/portal/chat", headers=headers, json={"text": "今天散步很开心"})
    assert response.status_code == 200, response.text
    cid = response.json()["conversation_id"]
    with TestClient(app) as reopened:
        assert reopened.get("/api/v1/portal/profile", headers=headers).json()["bio"] == "重开仍保存"
        rows = reopened.get("/api/v1/portal/chats", headers=headers).json()
        assert rows[0]["id"] == cid
        assert rows[0]["messages"][0]["text"] == "今天散步很开心"
        assert len(rows[0]["messages"]) == 2
    token2, _ = login(client, "13900000183", "另一位用户")
    denied = client.post(
        "/api/v1/portal/chat", headers=auth(token2), json={"text": "你好", "conversation_id": cid}
    )
    assert denied.status_code == 404


def test_home_and_avatar_validation(client):
    assert client.get("/").status_code == 200
    assert client.get("/assets/logo.svg").status_code == 200
    token, _ = login(client, "13900000184", "头像验证")
    response = client.put(
        "/api/v1/portal/profile",
        headers=auth(token),
        json={"name": "测试", "avatar": "javascript:alert(1)"},
    )
    assert response.status_code == 422
