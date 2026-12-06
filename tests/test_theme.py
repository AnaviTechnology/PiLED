from fastapi.testclient import TestClient

from piled.store import Store


def test_theme_column_exists(tmp_path):
    s = Store(tmp_path / "t.db")
    cols = [r["name"] for r in s._db.execute("PRAGMA table_info(users)").fetchall()]
    assert "theme" in cols
    s.close()


def test_theme_default_and_update(app):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c.get("/api/auth/me").json()["theme"] == "dark"
        assert c.put("/api/auth/me/theme", json={"theme": "light"}).status_code == 200
        assert c.get("/api/auth/me").json()["theme"] == "light"
        assert c.put("/api/auth/me/theme", json={"theme": "blue"}).status_code == 422


def test_theme_persists_across_sessions(app):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        c.put("/api/auth/me/theme", json={"theme": "light"})
    with TestClient(app) as c2:
        c2.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c2.get("/api/auth/me").json()["theme"] == "light"


def test_theme_survives_password_change(app, settings):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        c.put("/api/auth/me/theme", json={"theme": "light"})
        c.post("/api/auth/change-password", json={"old_password": "admin", "new_password": "newpassword1"})
    from piled.engine import Engine

    e = Engine(settings)
    assert e.store.get_user("admin")["theme"] == "light"
    e.store.close()


def test_theme_requires_auth_when_enabled(app):
    with TestClient(app) as c:
        assert c.put("/api/auth/me/theme", json={"theme": "light"}).status_code == 401


def test_theme_per_user(app):
    with TestClient(app) as admin:
        admin.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        admin.post("/api/auth/users", json={"username": "bob", "password": "bobpassword1", "role": "user"})
        admin.put("/api/auth/me/theme", json={"theme": "light"})
    with TestClient(app) as bob:
        bob.post("/api/auth/login", json={"username": "bob", "password": "bobpassword1"})
        assert bob.get("/api/auth/me").json()["theme"] == "dark"
        bob.put("/api/auth/me/theme", json={"theme": "light"})
    with TestClient(app) as admin2:
        admin2.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert admin2.get("/api/auth/me").json()["theme"] == "light"
    with TestClient(app) as bob2:
        bob2.post("/api/auth/login", json={"username": "bob", "password": "bobpassword1"})
        assert bob2.get("/api/auth/me").json()["theme"] == "light"
