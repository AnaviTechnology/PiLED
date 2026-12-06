from __future__ import annotations

import hashlib
import re
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..security import hash_password, verify_password

COOKIE_NAME = "piled_session"
SESSION_DAYS = 7
MIN_PASSWORD_LEN = 8
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
ROLES = ("admin", "user")

router = APIRouter(prefix="/api/auth", tags=["auth"])

_attempts: dict[str, list[float]] = {}
_attempts_lock = threading.Lock()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_token(request: Request) -> Optional[str]:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        return token
    parts = request.headers.get("authorization", "").split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


def current_user(request: Request) -> dict:
    eng = request.app.state.engine
    if not eng.auth_settings.get("enabled", True):
        return {"username": "anonymous", "role": "admin", "authenticated": False}
    token = extract_token(request)
    if not token:
        raise HTTPException(401, "authentication required")
    sess = eng.store.get_session(token_hash(token))
    if not sess:
        raise HTTPException(401, "invalid or expired session")
    user = eng.store.get_user(sess["username"])
    if not user or not user["enabled"]:
        raise HTTPException(401, "account unknown or disabled")
    return {"username": user["username"], "role": user["role"], "authenticated": True, "theme": user.get("theme", "dark")}


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "admin role required")
    return user


def _check_throttle(ip: str) -> None:
    now = time.time()
    with _attempts_lock:
        recent = [t for t in _attempts.get(ip, []) if now - t < 60.0]
        if len(recent) >= 10:
            raise HTTPException(429, "too many login attempts; try again in a minute")
        recent.append(now)
        _attempts[ip] = recent


@router.get("/settings")
def auth_settings(request: Request, user: dict = Depends(current_user)):
    return {"enabled": request.app.state.engine.auth_settings.get("enabled", True)}


@router.put("/settings")
def set_auth_settings(body: dict, request: Request, user: dict = Depends(require_admin)):
    enabled = bool(body.get("enabled", True))
    request.app.state.engine.set_auth_enabled(enabled)
    return {"enabled": enabled}


@router.post("/login")
def login(body: dict, request: Request, response: Response):
    eng = request.app.state.engine
    _check_throttle(request.client.host if request.client else "unknown")
    if not eng.auth_settings.get("enabled", True):
        raise HTTPException(400, "authentication is disabled")
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    user = eng.store.get_user(username)
    if not user or not user["enabled"] or not verify_password(password, user["password_hash"]):
        raise HTTPException(401, "invalid username or password")
    token = eng.store.create_session(username, user["role"], SESSION_DAYS)
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax", path="/"
    )
    return {"username": username, "role": user["role"]}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        request.app.state.engine.store.delete_session(token_hash(token))
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request, user: dict = Depends(current_user)):
    return {
        "username": user["username"],
        "role": user["role"],
        "authenticated": user["authenticated"],
        "auth_enabled": request.app.state.engine.auth_settings.get("enabled", True),
        "theme": user.get("theme", "dark"),
    }


@router.put("/me/theme")
def set_theme(body: dict, request: Request, user: dict = Depends(current_user)):
    eng = request.app.state.engine
    if not user["authenticated"]:
        raise HTTPException(400, "authentication is disabled; theme is stored locally only")
    theme = str(body.get("theme", "dark"))
    if theme not in ("light", "dark"):
        raise HTTPException(422, "theme must be 'light' or 'dark'")
    eng.store.set_user_theme(user["username"], theme)
    return {"theme": theme}


@router.post("/change-password")
def change_password(body: dict, request: Request, user: dict = Depends(current_user)):
    eng = request.app.state.engine
    if not user["authenticated"]:
        raise HTTPException(400, "authentication is disabled")
    old = str(body.get("old_password", ""))
    new = str(body.get("new_password", ""))
    if len(new) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"new password must be at least {MIN_PASSWORD_LEN} characters")
    u = eng.store.get_user(user["username"])
    if not u or not verify_password(old, u["password_hash"]):
        raise HTTPException(400, "current password is incorrect")
    eng.store.upsert_user(user["username"], hash_password(new), u["role"], u["enabled"])
    eng.store.delete_sessions_for_user(user["username"])
    return {"ok": True}


@router.get("/users")
def list_users(request: Request, user: dict = Depends(require_admin)):
    return {"users": request.app.state.engine.store.list_users()}


@router.post("/users")
def add_user(body: dict, request: Request, user: dict = Depends(require_admin)):
    store = request.app.state.engine.store
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    role = str(body.get("role", "user"))
    if not USERNAME_RE.match(username):
        raise HTTPException(422, "invalid username (1-64 chars: letters, digits, _ . -)")
    if len(password) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"password must be at least {MIN_PASSWORD_LEN} characters")
    if role not in ROLES:
        raise HTTPException(422, "role must be 'admin' or 'user'")
    if store.get_user(username):
        raise HTTPException(409, f"user '{username}' already exists")
    store.upsert_user(username, hash_password(password), role, True)
    return store.get_user_public(username)


@router.put("/users/{name}")
def update_user(name: str, body: dict, request: Request, user: dict = Depends(require_admin)):
    store = request.app.state.engine.store
    u = store.get_user(name)
    if not u:
        raise HTTPException(404, f"unknown user '{name}'")
    role = str(body.get("role", u["role"]))
    enabled = bool(body.get("enabled", u["enabled"]))
    password = body.get("password")
    if role not in ROLES:
        raise HTTPException(422, "role must be 'admin' or 'user'")
    if u["role"] == "admin" and store.count_admins() <= 1 and (role != "admin" or not enabled):
        raise HTTPException(400, "cannot demote or disable the last admin")
    if password is not None and len(str(password)) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"password must be at least {MIN_PASSWORD_LEN} characters")
    store.upsert_user(
        name,
        hash_password(str(password)) if password is not None else u["password_hash"],
        role,
        enabled,
    )
    if password is not None:
        store.delete_sessions_for_user(name)
    return store.get_user_public(name)


@router.delete("/users/{name}")
def delete_user(name: str, request: Request, user: dict = Depends(require_admin)):
    store = request.app.state.engine.store
    if name == user["username"]:
        raise HTTPException(400, "cannot delete your own account")
    u = store.get_user(name)
    if not u:
        raise HTTPException(404, f"unknown user '{name}'")
    if u["role"] == "admin" and store.count_admins() <= 1:
        raise HTTPException(400, "cannot delete the last admin")
    store.delete_user(name)
    store.delete_sessions_for_user(name)
    return {"deleted": name}
