"""Playlists. AI-generated (OpenCode)."""
import pytest

STRIP = {"id": "strip", "kind": "addressable", "addressable": {"led_count": 10}}


@pytest.fixture()
def presets(client):
    client.post("/api/outputs", json=STRIP)
    ids = []
    for name, color in (("Red", [255, 0, 0]), ("Blue", [0, 0, 255])):
        client.post("/api/state", json={"color": color, "on": True})
        ids.append(client.post("/api/presets", json={"name": name}).json()["id"])
    return ids


def make(client, items, **kw):
    r = client.post("/api/playlists", json={
        "name": "Loop", "items": [{"preset": i, "duration": 60} for i in items], **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def color(client):
    return client.get("/api/state").json()["color"]


def playing(client):
    return client.get("/api/playlists").json()["playing"]


def test_play_advance_and_loop(client, app, presets):
    red, blue = presets
    pl = make(client, presets)
    client.post(f"/api/presets/{pl}/load", json={})
    assert (playing(client), color(client)) == (pl, [255, 0, 0])
    app.state.engine.player.tick()  # not yet due
    assert color(client) == [255, 0, 0]
    app.state.engine.player.tick(1e12)
    assert color(client) == [0, 0, 255]
    client.post("/api/playlists/next", json={})
    assert color(client) == [255, 0, 0]
    assert [p["name"] for p in client.get("/api/presets").json()["presets"]] == ["Red", "Blue"]


def test_repeat_then_end_preset(client, presets):
    red, blue = presets
    pl = make(client, [blue], repeat=1, end=red)
    client.post(f"/api/presets/{pl}/load", json={})
    client.post("/api/playlists/next", json={})
    assert (playing(client), color(client)) == (-1, [255, 0, 0])


@pytest.mark.parametrize("action", ["off", "preset", "delete", "stop"])
def test_stops(client, presets, action):
    pl = make(client, presets)
    client.post(f"/api/presets/{pl}/load", json={})
    if action == "off":
        client.post("/api/state", json={"on": False})
    elif action == "preset":
        client.post(f"/api/presets/{presets[1]}/load", json={})
    elif action == "delete":
        client.delete(f"/api/presets/{pl}")
    else:
        client.post("/api/playlists/stop", json={})
    assert playing(client) == -1


def test_deleted_presets_are_skipped(client, presets):
    pl = make(client, presets)
    client.delete(f"/api/presets/{presets[0]}")
    client.post(f"/api/presets/{pl}/load", json={})
    assert color(client) == [0, 0, 255]
    client.delete(f"/api/presets/{presets[1]}")
    client.post("/api/playlists/next", json={})
    assert playing(client) == -1


def test_rejects_unknown_preset(client, presets):
    r = client.post("/api/playlists", json={"name": "x", "items": [{"preset": 999}]})
    assert r.status_code == 422


def test_wled_clients_see_and_control_playlists(client, presets):
    wled = pytest.importorskip("wled")
    pl = make(client, presets)
    data = client.get("/json").json()
    data["presets"] = client.get("/presets.json").json()
    playlist = wled.Device.from_dict(data).playlists[pl]
    assert [(e.preset, e.duration) for e in playlist.entries] == [(presets[0], 600), (presets[1], 600)]

    state = client.post("/json/state", json={"ps": pl}).json()
    assert (state["pl"], state["ps"]) == (pl, presets[0])
    assert client.post("/json/state", json={"np": True}).json()["ps"] == presets[1]
    assert client.post("/json/state", json={"pl": -1}).json()["pl"] == -1


def test_backup_keeps_preset_ids(client, presets):
    client.delete(f"/api/presets/{presets[0]}")
    backup = client.get("/api/backup").json()
    client.post("/api/backup/restore", json=backup)
    assert [p["id"] for p in client.get("/api/presets").json()["presets"]] == [presets[1]]
