import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient

from piled.api.app import create_app
from piled.config import Settings


@pytest.fixture(autouse=True)
def _reset_login_throttle():
    from piled.api import auth as auth_mod

    with auth_mod._attempts_lock:
        auth_mod._attempts.clear()
    yield


@pytest.fixture()
def settings(tmp_path):
    return Settings(
        data_dir=tmp_path / "data",
        static_dir=tmp_path / "static",
        simulate=True,
        enable_renderer=True,
        fps=60,
    )


@pytest.fixture()
def engine(settings):
    from piled.engine import Engine

    e = Engine(settings)
    e.start()
    yield e
    e.stop()


@pytest.fixture()
def app(settings):
    return create_app(settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        assert r.status_code == 200, r.text
        yield c
