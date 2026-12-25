import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def test_default_admin_bootstrapped_with_hash(engine):
    u = engine.store.get_user("admin")
    assert u is not None
    assert u["role"] == "admin" and u["enabled"]
    assert u["password_hash"].startswith("$2b$")
    assert "admin" not in u["password_hash"]
    from piled.security import verify_password

    assert verify_password("admin", u["password_hash"])
    assert not verify_password("wrong", u["password_hash"])


def test_login_and_me(app):
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert r.status_code == 200
        assert r.json()["role"] == "admin"
        me = c.get("/api/auth/me").json()
        assert me["username"] == "admin" and me["authenticated"] and me["auth_enabled"]
        assert c.get("/api/state").status_code == 200


def test_unauthenticated_blocked(app):
    with TestClient(app) as c:
        assert c.get("/api/state").status_code == 401
        assert c.post("/api/state", json={"brightness": 5}).status_code == 401
        assert c.post("/api/outputs", json={"id": "x"}).status_code == 401
        assert c.get("/json/state").status_code == 200  # WLED API, no login
        assert c.get("/api/auth/settings").status_code == 401


def test_ws_requires_auth(app):
    with TestClient(app) as c:
        with pytest.raises(WebSocketDisconnect) as exc:
            with c.websocket_connect("/ws?client=piled") as ws:
                ws.receive_json()
        assert exc.value.code == 4401


def test_change_password(app, settings):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c.post("/api/auth/change-password", json={"old_password": "bad", "new_password": "newpassword1"}).status_code == 400
        assert c.post("/api/auth/change-password", json={"old_password": "admin", "new_password": "short"}).status_code == 422
        assert c.post("/api/auth/change-password", json={"old_password": "admin", "new_password": "newpassword1"}).status_code == 200
        assert c.get("/api/auth/me").status_code == 401
    with TestClient(app) as c2:
        assert c2.post("/api/auth/login", json={"username": "admin", "password": "admin"}).status_code == 401
        assert c2.post("/api/auth/login", json={"username": "admin", "password": "newpassword1"}).status_code == 200


def test_admin_user_management_and_roles(app):
    with TestClient(app) as admin:
        admin.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        r = admin.post("/api/auth/users", json={"username": "bob", "password": "bobpassword1", "role": "user"})
        assert r.status_code == 200 and r.json()["role"] == "user"
        assert admin.post("/api/auth/users", json={"username": "bob", "password": "bobpassword1", "role": "user"}).status_code == 409
        assert admin.post("/api/auth/users", json={"username": "x", "password": "short", "role": "user"}).status_code == 422
        users = admin.get("/api/auth/users").json()["users"]
        assert {u["username"] for u in users} == {"admin", "bob"}
        assert admin.delete("/api/auth/users/admin").status_code == 400
        admin.post("/api/outputs", json={"id": "s", "kind": "addressable", "addressable": {"led_count": 10}})
        admin.post("/api/presets", json={"name": "p1"})

    with TestClient(app) as bob:
        assert bob.post("/api/auth/login", json={"username": "bob", "password": "bobpassword1"}).status_code == 200
        assert bob.get("/api/auth/me").json()["role"] == "user"
        assert bob.post("/api/state", json={"brightness": 42}).status_code == 200
        assert bob.get("/api/outputs").status_code == 200
        assert bob.get("/api/presets").status_code == 200
        assert bob.post("/api/presets/1/load", json={}).status_code == 200
        assert bob.post("/api/outputs", json={"id": "y"}).status_code == 403
        assert bob.delete("/api/outputs/s").status_code == 403
        assert bob.put("/api/power/settings", json={"max_psu_ma": 100}).status_code == 403
        assert bob.post("/api/presets", json={"name": "x"}).status_code == 403
        assert bob.get("/api/auth/users").status_code == 403
        assert bob.post("/api/auth/users", json={"username": "eve", "password": "evepassword1"}).status_code == 403
        assert bob.delete("/api/auth/users/bob").status_code == 403
        assert bob.post("/api/backup/restore", json={}).status_code == 403

    with TestClient(app) as admin2:
        admin2.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        r = admin2.put("/api/auth/users/bob", json={"role": "admin"})
        assert r.status_code == 200 and r.json()["role"] == "admin"
        assert admin2.delete("/api/auth/users/bob").status_code == 200
    with TestClient(app) as bob2:
        bob2.post("/api/auth/login", json={"username": "bob", "password": "bobpassword1"})
        assert bob2.get("/api/auth/me").status_code == 401


def test_logout_invalidates_session(app):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c.get("/api/state").status_code == 200
        assert c.post("/api/auth/logout").status_code == 200
        assert c.get("/api/state").status_code == 401


def test_auth_disabled_allows_open_access(app):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c.put("/api/auth/settings", json={"enabled": False}).status_code == 200
    with TestClient(app) as anon:
        assert anon.get("/api/state").status_code == 200
        me = anon.get("/api/auth/me").json()
        assert me["authenticated"] is False and me["auth_enabled"] is False
        assert anon.post("/api/outputs", json={"id": "free", "kind": "addressable", "addressable": {"led_count": 5}}).status_code == 200
    with TestClient(app) as c2:
        c2.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert c2.put("/api/auth/settings", json={"enabled": True}).status_code == 200
    with TestClient(app) as anon2:
        assert anon2.get("/api/state").status_code == 401


def test_bearer_token_works(app):
    with TestClient(app) as c:
        c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        token = c.cookies.get("piled_session")
        assert token
    with TestClient(app) as c2:
        r = c2.get("/api/state", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
