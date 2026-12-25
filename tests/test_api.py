import time


def test_state_roundtrip(client):
    r = client.get("/api/state")
    assert r.status_code == 200
    body = r.json()
    assert body["on"] is True and "outputs" in body and "power" in body
    r = client.post("/api/state", json={"brightness": 100, "color": [10, 20, 30], "effect": "rainbow"})
    assert r.status_code == 200
    assert r.json()["brightness"] == 100
    assert r.json()["color"] == [10, 20, 30]
    assert r.json()["effect"] == "rainbow"


def test_output_crud(client):
    r = client.post("/api/outputs", json={
        "id": "strip1", "name": "Living Room", "kind": "addressable",
        "addressable": {"protocol": "WS2812B", "led_count": 60, "data_gpio": 18},
    })
    assert r.status_code == 200, r.text
    r = client.get("/api/outputs")
    assert any(o["id"] == "strip1" for o in r.json()["outputs"])
    assert r.json()["address_space"]["length"] == 60
    r = client.post("/api/outputs", json={
        "id": "strip2", "kind": "addressable", "start_index": 30,
        "addressable": {"led_count": 60},
    })
    assert r.status_code == 409
    r = client.post("/api/outputs/strip1/brightness", json={"brightness": 80})
    assert r.status_code == 200 and r.json()["brightness"] == 80
    # brightness is 0-100 %; larger values clamp to 100
    r = client.post("/api/outputs/strip1/brightness", json={"brightness": 250})
    assert r.status_code == 200 and r.json()["brightness"] == 100
    r = client.delete("/api/outputs/strip1")
    assert r.status_code == 200


def test_on_off_coupled_to_brightness(client):
    client.post("/api/state", json={"brightness": 42, "on": True})
    # OFF -> brightness 0 %, previous value remembered
    st = client.post("/api/state", json={"on": False}).json()
    assert st["on"] is False and st["brightness"] == 0
    # ON -> restores previous brightness
    st = client.post("/api/state", json={"on": True}).json()
    assert st["on"] is True and st["brightness"] == 42
    # slider to 0 % -> button goes OFF
    st = client.post("/api/state", json={"brightness": 0}).json()
    assert st["on"] is False and st["brightness"] == 0
    # slider above 0 % -> button goes ON
    st = client.post("/api/state", json={"brightness": 70}).json()
    assert st["on"] is True and st["brightness"] == 70
    # OFF remembers 70, ON restores it
    client.post("/api/state", json={"on": False})
    st = client.post("/api/state", json={"on": True}).json()
    assert st["on"] is True and st["brightness"] == 70
    # WLED wire: bri=0 -> off, on=true -> bri restored on the wire (0-255)
    st = client.post("/json/state", json={"bri": 0}).json()
    assert st["on"] is False and st["bri"] == 178  # WLED keeps it while off
    st = client.post("/json/state", json={"on": True}).json()
    assert st["on"] is True and st["bri"] == 178  # 70 % -> round(70*255/100)


def test_shrink_led_count_clamps_segments_and_keeps_rendering(client):
    client.post("/api/outputs", json={
        "id": "s", "kind": "addressable", "addressable": {"led_count": 10},
    })
    client.put("/api/outputs/s/segments", json={"segments": [
        {"id": 0, "start": 0, "stop": 10, "effect": "rainbow"},
    ]})
    client.post("/api/state", json={"on": True, "brightness": 100})
    time.sleep(0.2)
    r = client.put("/api/outputs/s", json={
        "id": "s", "kind": "addressable", "addressable": {"led_count": 5},
    })
    assert r.status_code == 200, r.text
    assert client.get("/api/outputs").json()["outputs"][0]["length"] == 5
    # the stored segment is clamped to the new length and persisted
    segs = client.get("/api/outputs/s/segments").json()["segments"]
    assert segs[0]["stop"] == 5
    time.sleep(0.4)
    # renderer must not crash on the shrunken output
    assert client.get("/api/info").json()["errors"] == []


def test_brightness_percent_scale_and_legacy_migration(client):
    # state brightness is 0-100 % (100% == 255)
    r = client.post("/api/state", json={"brightness": 42})
    assert r.json()["brightness"] == 42
    r = client.post("/api/state", json={"brightness": 255})
    assert r.json()["brightness"] == 100
    # legacy 0-255 values in stored configs are converted to percent
    r = client.post("/api/outputs", json={
        "id": "legacy", "kind": "addressable", "brightness": 255,
        "addressable": {"led_count": 10, "max_brightness": 128},
    })
    assert r.status_code == 200, r.text
    cfg = r.json()
    assert cfg["brightness"] == 100
    assert cfg["addressable"]["max_brightness"] == 50  # round(128 * 100 / 255)
    r = client.put("/api/outputs/legacy/segments", json={"segments": [
        {"id": 0, "start": 0, "stop": 10, "brightness": 255},
    ]})
    assert r.status_code == 200 and r.json()["segments"][0]["brightness"] == 100


def test_analog_output_crud(client):
    r = client.post("/api/outputs", json={
        "id": "rgb12v", "name": "Backlight", "kind": "analog",
        "analog": {
            "channel_type": "rgb", "voltage": 12,
            "channels": [
                {"gpio": 18, "chip": 2, "channel": 0},
                {"gpio": 12, "chip": 2, "channel": 2},
                {"gpio": 13, "chip": 2, "channel": 3},
            ],
        },
    })
    assert r.status_code == 200, r.text
    assert r.json()["analog"]["channel_type"] == "rgb"
    r = client.get("/api/outputs/rgb12v/segments")
    assert r.json()["segments"] == []


def test_segments_api(client):
    client.post("/api/outputs", json={
        "id": "s", "kind": "addressable", "addressable": {"led_count": 100},
    })
    r = client.put("/api/outputs/s/segments", json={"segments": [
        {"id": 0, "start": 0, "stop": 50, "name": "left"},
        {"id": 1, "start": 50, "stop": 100, "name": "right", "reverse": True, "effect": "fire"},
    ]})
    assert r.status_code == 200, r.text
    assert len(r.json()["segments"]) == 2
    r = client.put("/api/outputs/s/segments", json={"segments": [
        {"id": 0, "start": 0, "stop": 60},
        {"id": 1, "start": 50, "stop": 100},
    ]})
    assert r.status_code == 422
    r = client.delete("/api/outputs/s/segments/1")
    assert r.status_code == 200


def test_segment_ids_start_at_1(client):
    client.post("/api/outputs", json={
        "id": "s", "kind": "addressable", "addressable": {"led_count": 10},
    })
    r = client.post("/api/outputs/s/segments", json={"start": 0, "stop": 5})
    assert r.status_code == 200 and r.json()["id"] == 1
    r = client.post("/api/outputs/s/segments", json={"start": 5, "stop": 10})
    assert r.status_code == 200 and r.json()["id"] == 2


def test_effects_and_palettes(client):
    r = client.get("/api/effects")
    assert r.status_code == 200
    ids = [e["id"] for e in r.json()["effects"]]
    assert "solid" in ids and "fire" in ids
    r = client.get("/api/palettes")
    assert len(r.json()["palettes"]) >= 10
    r = client.post("/api/palettes", json={"id": "mine", "name": "Mine", "colors": [[0, 0, 0], [255, 0, 0]]})
    assert r.status_code == 200
    assert any(p["id"] == "mine" for p in client.get("/api/palettes").json()["palettes"])


def test_power_settings(client):
    r = client.put("/api/power/settings", json={"limiter_enabled": True, "max_psu_ma": 2500, "per_output_enabled": True})
    assert r.status_code == 200, r.text
    r = client.get("/api/power")
    assert r.json()["settings"]["max_psu_ma"] == 2500
    assert "current" in r.json()


def test_presets_api(client):
    client.post("/api/outputs", json={"id": "s", "kind": "addressable", "addressable": {"led_count": 10}})
    client.post("/api/state", json={"brightness": 77})
    r = client.post("/api/presets", json={"name": "Evening", "quick": "E"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    assert r.json()["data"]["state"]["brightness"] == 77
    client.post("/api/state", json={"brightness": 10})
    r = client.post(f"/api/presets/{pid}/load")
    assert r.status_code == 200
    assert client.get("/api/state").json()["brightness"] == 77
    r = client.delete(f"/api/presets/{pid}")
    assert r.status_code == 200


def test_info_and_backup(client):
    client.post("/api/outputs", json={"id": "s", "kind": "addressable", "addressable": {"led_count": 10}})
    r = client.get("/api/info")
    assert r.status_code == 200
    assert r.json()["version"] and "uptime_s" in r.json()
    r = client.get("/api/backup")
    assert r.status_code == 200
    assert any(o["id"] == "s" for o in r.json()["outputs"])
    r = client.post("/api/backup/restore", json=r.json())
    assert r.status_code == 200
    assert r.json()["outputs"] == 1


def test_wled_compat(client):
    client.post("/api/outputs", json={"id": "s", "kind": "addressable", "addressable": {"led_count": 30}})
    r = client.get("/json/state")
    assert r.status_code == 200
    body = r.json()
    assert body["on"] is True and body["seg"][0]["len"] == 30
    assert body["seg"][0]["stop"] == 30
    r = client.post("/json/state", json={"on": True, "bri": 128, "col": [[1, 2, 3]], "fx": 1})
    assert r.status_code == 200, r.text
    assert r.json()["bri"] == 128  # WLED wire stays 0-255
    assert r.json()["seg"][0]["id"] == 0
    # internally brightness is 0-100 %: 128/255 -> 50 %
    assert client.get("/api/state").json()["brightness"] == 50
    assert client.get("/json/info").json()["leds"]["count"] == 30
    assert isinstance(client.get("/json/effects").json(), list)
    assert isinstance(client.get("/json/palettes").json(), list)


def test_websocket_state_stream(client):
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "state"
        assert "state" in msg and "preview" in msg


def test_renderer_power_limiter_end_to_end(client):
    client.post("/api/outputs", json={
        "id": "big", "kind": "addressable",
        "addressable": {"led_count": 300, "ma_per_led": 60, "idle_ma": 1},
    })
    client.put("/api/power/settings", json={"limiter_enabled": True, "max_psu_ma": 3000})
    client.post("/api/state", json={"color": [255, 255, 255]})
    time.sleep(0.4)
    power = client.get("/api/power").json()["current"]
    assert power["active"] is True
    assert power["multiplier"] < 1.0
    assert power["estimated_ma"] <= 3000 + 1
    snap = client.get("/api/state").json()
    assert snap["fps"] > 5
    prev = snap["outputs"][0]["driver"]
    assert prev["ok"] and not prev["hardware"]


def test_hardware_pwm_endpoint(client):
    r = client.get("/api/hardware/pwm")
    assert r.status_code == 200
    body = r.json()
    assert "available" in body and "chips" in body and "gpio_map" in body
    if body["available"]:
        for m in body["gpio_map"]:
            assert set(m) == {"gpio", "chip", "channel"}


def test_single_analog_rgb_output_flow(client):
    r = client.post("/api/outputs", json={
        "id": "strip", "name": "LED strip", "kind": "analog",
        "analog": {
            "channel_type": "rgb", "voltage": 12, "pwm_frequency": 1000, "channel_order": "RGB",
            "channels": [
                {"gpio": 12, "chip": 2, "channel": 0},
                {"gpio": 18, "chip": 2, "channel": 2},
                {"gpio": 19, "chip": 2, "channel": 3},
            ],
            "max_ma": {"r": 500, "g": 500, "b": 500},
        },
    })
    assert r.status_code == 200, r.text
    out = client.get("/api/outputs").json()["outputs"][0]
    assert out["kind"] == "analog" and out["channels"] == 3
    assert out["config"]["analog"]["channels"][0]["gpio"] == 12


def test_single_channel_analog_output(client):
    r = client.post("/api/outputs", json={
        "id": "strip", "kind": "analog",
        "analog": {"channel_type": "single", "channels": [{"gpio": 18, "chip": 2, "channel": 2}]},
    })
    assert r.status_code == 200, r.text
    out = client.get("/api/outputs").json()["outputs"][0]
    assert out["channels"] == 1
