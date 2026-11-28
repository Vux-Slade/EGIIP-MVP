"""Authentication and authorization API tests."""


def test_login_success(client, admin_user):
    r = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@example.com", "password": "TestAdmin123!"},
    )
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["user"]["email"] == "admin@example.com"
    assert data["user"]["role"] == "administrator"


def test_login_supports_existing_local_email(client, db):
    from app.core.security import get_password_hash
    from app.models.user import User, UserRole

    user = User(
        email="admin@egiip.local",
        full_name="Existing Local Admin",
        hashed_password=get_password_hash("LocalAdmin123!"),
        role=UserRole.ADMINISTRATOR,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    db.commit()

    response = client.post(
        "/api/v1/auth/login",
        data={"username": user.email, "password": "LocalAdmin123!"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "admin@egiip.local"


def test_login_failure(client, admin_user):
    r = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@example.com", "password": "wrong"},
    )
    assert r.status_code == 401


def test_me_requires_auth(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_with_token(client, auth_headers):
    r = client.get("/api/v1/auth/me", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["email"] == "admin@example.com"


def test_admin_sources_requires_auth(client):
    r = client.get("/api/v1/admin/sources")
    assert r.status_code in (401, 403)


def test_admin_stats_requires_auth(client):
    response = client.get("/api/v1/admin/stats")
    assert response.status_code in (401, 403)


def test_unexpected_api_errors_are_json(client):
    from app.core.database import get_db
    from app.main import app

    def broken_database():
        raise RuntimeError("database unavailable")

    app.dependency_overrides[get_db] = broken_database
    response = client.get("/api/v1/articles")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": "Internal server error"}
