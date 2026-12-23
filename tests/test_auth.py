import asyncio

import httpx
import psycopg

from app.main import CITY_CENTRES
from app.security import hash_password, hash_token, verify_password


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def signup(client, email, **extra):
    response = client.post("/api/auth/signup", json={"email": email, "password": "test-password-123", **extra})
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def test_password_hashing():
    first = hash_password("test-password-123")
    second = hash_password("test-password-123")
    assert first != second
    assert verify_password("test-password-123", first)
    assert not verify_password("wrong", first)


def test_signup_commits_before_sending_success(database):
    client, url = database
    visible = []

    async def observe(scope, receive, send):
        async def check_commit(message):
            if message["type"] == "http.response.start" and message["status"] == 201:
                with psycopg.connect(url) as reader:
                    visible.append(reader.execute("SELECT count(*) FROM auth_tokens").fetchone()[0])
            await send(message)

        await client.app(scope, receive, check_commit)

    async def signup_once():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=observe), base_url="http://test") as api:
            response = await api.post("/api/auth/signup", json={
                "email": "commit@example.com", "password": "test-password-123",
            })
            assert response.status_code == 201

    asyncio.run(signup_once())
    assert visible == [1]


def test_signup_login_and_profile(database):
    client, url = database
    token = signup(client, "Alice@example.com", city="Mumbai")
    profile = client.get("/api/profile", headers=auth(token)).json()
    assert (profile["lat"], profile["lng"]) == CITY_CENTRES["Mumbai"]
    assert profile["location_source"] == "city_center"
    assert profile["diet"] == "unspecified"
    response = client.patch("/api/profile", headers=auth(token), json={
        "address": "12 Park Road", "diet": "eggetarian", "allergens": ["Peanut"],
        "budget": 350, "lat": 19.1, "lng": 72.9,
    })
    assert response.status_code == 200
    assert response.json()["diet"] == "eggetarian"
    assert response.json()["allergens"] == ["peanut"]
    assert response.json()["location_source"] == "custom"
    response = client.put("/api/profile", headers=auth(token), json={"city": "Pune"})
    assert (response.json()["lat"], response.json()["lng"]) == CITY_CENTRES["Pune"]
    assert response.json()["location_source"] == "city_center"
    assert response.json()["address"] is None
    assert client.patch("/api/profile", headers=auth(token), json={"lat": 10}).status_code == 422
    assert client.patch("/api/profile", headers=auth(token), json={"diet": "invalid"}).status_code == 422
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong"}).status_code == 401
    login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "test-password-123"})
    assert login.status_code == 200
    assert login.json()["access_token"] != token
    assert client.post("/api/auth/signup", json={"email": "alice@example.com", "password": "test-password-123"}).status_code == 409
    with psycopg.connect(url) as conn:
        password_hash = conn.execute("SELECT password_hash FROM users").fetchone()[0]
        hashes = [r[0] for r in conn.execute("SELECT token_hash FROM auth_tokens")]
    assert password_hash.startswith("scrypt$") and "test-password-123" not in password_hash
    assert hash_token(token) in hashes and token not in hashes


def test_invalid_credentials_do_not_echo_password(database):
    client, _ = database
    response = client.post("/api/auth/signup", json={"email": "invalid", "password": "secret"})
    assert response.status_code == 422
    assert "secret" not in response.text
    assert client.post("/api/auth/signup", json={"email": "a@example.com", "password": "short"}).status_code == 422


def test_user_isolation_and_eval_scope(database):
    client, url = database
    alice = signup(client, "alice@example.com")
    bob = signup(client, "bob@example.com")
    alice_profile = client.get("/api/profile", headers=auth(alice)).json()
    bob_profile = client.get("/api/profile", headers=auth(bob)).json()
    assert alice_profile["user_id"] != bob_profile["user_id"]
    assert client.patch("/api/profile", headers=auth(alice), json={"address": "Alice's address"}).status_code == 200
    assert client.get("/api/profile", headers=auth(bob), params={"user_id": alice_profile["user_id"]}).json()["address"] is None
    assert client.patch("/api/profile", headers=auth(bob), json={"user_id": alice_profile["user_id"], "address": "changed"}).status_code == 422
    assert client.get("/api/profile", headers=auth(alice)).json()["address"] == "Alice's address"
    assert client.get("/api/profile").status_code == 401
    assert client.post("/api/eval/token").status_code == 401
    result = client.post("/api/eval/token", headers=auth(bob))
    assert result.status_code == 200
    evaluation = result.json()["access_token"]
    assert client.get("/api/profile", headers=auth(evaluation)).json()["user_id"] == bob_profile["user_id"]
    assert client.patch("/api/profile", headers=auth(evaluation), json={"address": "changed"}).status_code == 403
    assert client.post("/api/eval/token", headers=auth(evaluation)).status_code == 403
    with psycopg.connect(url) as conn:
        conn.execute("UPDATE auth_tokens SET expires_at=now() - interval '1 second' WHERE token_hash=%s", (hash_token(evaluation),))
    assert client.get("/api/profile", headers=auth(evaluation)).status_code == 401
