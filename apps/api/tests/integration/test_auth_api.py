from fastapi.testclient import TestClient

REGISTER_PAYLOAD = {
    "organization_name": "Acme Co",
    "full_name": "Sam Khan",
    "email": "sam@example.com",
    "password": "longenough1",
}


def _register(client: TestClient) -> str:
    response = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert response.status_code == 201
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_token(client: TestClient) -> None:
    token = _register(client)
    assert token


def test_register_duplicate_email_conflicts(client: TestClient) -> None:
    _register(client)
    response = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert response.status_code == 409


def test_login_and_me(client: TestClient) -> None:
    _register(client)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "SAM@example.com", "password": "longenough1"},
    )
    assert login.status_code == 200

    me = client.get("/api/v1/auth/me", headers=_auth(login.json()["access_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "sam@example.com"
    assert body["role"] == "owner"


def test_login_wrong_password_is_rejected(client: TestClient) -> None:
    _register(client)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "sam@example.com", "password": "not-the-password"},
    )
    assert response.status_code == 401


def test_me_requires_a_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_rejects_a_garbage_token(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me", headers=_auth("not-a-real-token"))
    assert response.status_code == 401