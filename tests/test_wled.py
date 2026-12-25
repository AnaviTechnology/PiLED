"""WLED API emulation, checked with the library Home Assistant uses.

AI-generated (OpenCode).
"""
import pytest
from fastapi.testclient import TestClient

from piled import wled as core
from piled.effects import all_effects

STRIP = {"id": "strip", "name": "LED strip", "kind": "addressable",
         "addressable": {"led_count": 10}}


@pytest.fixture()
def ha(app, client):
    """A client that never logged in, like Home Assistant."""
    assert client.post("/api/outputs", json=STRIP).status_code == 200
    return TestClient(app)


def post(ha, body):
    r = ha.post("/json/state", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_every_effect_has_a_fixed_id():
    assert {e.meta.id for e in all_effects()} == set(core.EFFECT_ORDER)


def test_python_wled_accepts_the_documents(ha, client):
    wled = pytest.importorskip("wled")
    client.post("/api/presets", json={"name": "Evening"})
    data = ha.get("/json").json()
    data["presets"] = ha.get("/presets.json").json()
    device = wled.Device.from_dict(data)
    assert device.info.mac_address
    assert device.info.repo is None
    assert device.info.websocket == 0
    assert device.state.segments[0].stop == 10
    assert [p.name for p in device.presets.values()] == ["Evening"]
    assert device.effects[0].name == "Solid"


def test_off_keeps_brightness(ha):
    post(ha, {"on": True, "bri": 128})
    state = post(ha, {"on": False})
    assert (state["on"], state["bri"]) == (False, 128)
    assert post(ha, {"on": "t"})["on"] is True
    assert post(ha, {"bri": 1})["on"] is True


def test_single_segment_updates_the_global_state(ha, client):
    fx = [e["id"] for e in core.effects()].index("fire")
    state = post(ha, {"seg": [{"id": 0, "fx": fx, "col": [[255, 0, 0]], "pal": 1, "sx": 10}]})
    seg = state["seg"][0]
    assert (seg["fx"], seg["col"][0], seg["pal"], seg["sx"]) == (fx, [255, 0, 0], 1, 10)
    web = client.get("/api/state").json()
    assert (web["effect"], web["color"], web["palette"]) == ("fire", [255, 0, 0], "rainbow")


def test_segments_are_addressed_by_id(ha, client):
    client.put("/api/outputs/strip/segments", json={"segments": [
        {"id": 1, "start": 0, "stop": 5}, {"id": 2, "start": 5, "stop": 10}]})
    state = post(ha, {"seg": [{"id": 1, "on": False, "col": [[1, 2, 3]]}]})
    assert [s["on"] for s in state["seg"]] == [True, False]
    assert state["seg"][1]["col"][0] == [1, 2, 3]
    assert state["seg"][0]["col"][0] != [1, 2, 3]
    assert len(post(ha, {"seg": [{"id": 1, "stop": 0}]})["seg"]) == 1


def test_loading_a_preset_is_reported(ha, client):
    pid = client.post("/api/presets", json={"name": "A"}).json()["id"]
    assert post(ha, {"ps": pid})["ps"] == pid
    assert post(ha, {"bri": 10})["ps"] == -1


def test_websocket_pushes_wled_messages(ha):
    with ha.websocket_connect("/ws") as ws:
        assert set(ws.receive_json()) == {"state", "info"}
        ws.send_json({"on": False})
        assert ws.receive_json()["state"]["on"] is False


def test_disabled_or_restricted_needs_login(ha, client):
    client.put("/api/wled/settings", json={"enabled": False})
    assert ha.get("/json").status_code == 401
    assert client.get("/json").status_code == 200
    client.put("/api/wled/settings", json={"enabled": True, "allowed_ips": ["192.0.2.1"]})
    assert ha.get("/json").status_code == 401
    r = client.put("/api/wled/settings", json={"allowed_ips": ["nonsense"]})
    assert r.status_code == 422


def test_allowed_ips():
    from piled.models import WledSettings

    s = WledSettings(allowed_ips=["192.168.5.0/24"])
    assert core.client_allowed(s, "192.168.5.180")
    assert core.client_allowed(s, "::ffff:192.168.5.180")
    assert not core.client_allowed(s, "192.168.6.1")


def test_mdns_announcement():
    from piled.discovery import service_info

    info = service_info("aabbccddeeff", ["192.168.5.10"], 80)
    assert info.type == "_wled._tcp.local."
    assert info.name == "PiLED-ddeeff._wled._tcp.local."
    assert info.decoded_properties["mac"] == "aabbccddeeff"
