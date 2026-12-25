"""Analog (software PWM) strips. AI-generated (OpenCode)."""
import numpy as np
import pytest

from piled.models import DEFAULT_ANALOG_GPIOS, AnalogConfig

STRIP = {"id": "strip", "kind": "analog", "analog": {}}


def test_default_gpios_are_anavi_light_phat():
    assert [c.gpio for c in AnalogConfig().channels] == list(DEFAULT_ANALOG_GPIOS) == [9, 11, 10]


def test_soft_pwm_driver():
    gpiozero = pytest.importorskip("gpiozero")
    from gpiozero.pins.mock import MockFactory, MockPWMPin

    from piled.drivers.softpwm import SoftPwmDriver

    factory = MockFactory(pin_class=MockPWMPin)
    driver = SoftPwmDriver(AnalogConfig(), pin_factory=factory)
    driver.init()
    driver.write(np.array([255, 0, 51], dtype=np.uint8))
    assert [factory.pin(g).state for g in (9, 11, 10)] == [1.0, 0.0, 0.2]
    driver.shutdown()
    assert [factory.pin(g).pull for g in (9, 11, 10)] == ["down"] * 3


def test_only_analog_effects(client):
    client.post("/api/state", json={"effect": "fire"})
    assert client.post("/api/outputs", json=STRIP).status_code == 200
    ids = [e["id"] for e in client.get("/api/effects").json()["effects"]]
    assert ids == ["solid", "rainbow", "rainbow_cycle", "breathing", "fade", "blink",
                   "strobe", "running_lights", "gradient"]
    assert client.get("/api/state").json()["effect"] == "solid"
    assert client.post("/api/state", json={"effect": "chase"}).json()["effect"] == "solid"
    r = client.put("/api/outputs/strip/segments", json={"segments": [{"start": 0, "stop": 1}]})
    assert r.status_code == 422


def test_home_assistant_sees_an_analog_strip(client):
    wled = pytest.importorskip("wled")
    client.post("/api/outputs", json=STRIP)
    device = wled.Device.from_dict(client.get("/json").json())
    assert device.info.leds.count == 1
    assert device.info.effect_count == len(device.effects) == 9
    assert [(s.start, s.stop) for s in device.state.segments.values()] == [(0, 1)]

    fx = next(e.effect_id for e in device.effects.values() if e.name == "Breathing")
    state = client.post("/json/state", json={"seg": [{"id": 0, "fx": fx, "col": [[255, 0, 0]]}]}).json()
    assert (state["seg"][0]["fx"], state["seg"][0]["col"][0]) == (fx, [255, 0, 0])
    assert client.post("/json/state", json={"seg": [{"id": 0, "on": False}]}).json()["on"] is False
