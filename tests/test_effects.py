import numpy as np

from piled.effects import all_effects, effect_metadata, get_effect_or_default


def test_unique_ids():
    ids = [e.meta.id for e in all_effects()]
    assert len(ids) == len(set(ids))


def test_metadata_shape():
    for m in effect_metadata():
        assert m["id"] and m["name"]
        assert isinstance(m["analog"], bool)


def test_render_all_effects():
    colors = [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
    for eff in all_effects():
        buf = np.zeros((64, 3), dtype=np.float32)
        eff.render(buf, 2.5, 200, 200, colors, None)
        assert buf.shape == (64, 3)
        assert np.isfinite(buf).all()
        assert buf.min() >= 0 and buf.max() <= 255.0001


def test_render_rgbw():
    buf = np.zeros((10, 4), dtype=np.float32)
    get_effect_or_default("solid").render(buf, 0, 128, 128, [[200, 100, 50], [0, 0, 0], [0, 0, 0]], None)
    assert buf[0, 3] == 50


def test_solid_color():
    buf = np.zeros((5, 3), dtype=np.float32)
    get_effect_or_default("solid").render(buf, 0, 128, 128, [[10, 20, 30], [0, 0, 0], [0, 0, 0]], None)
    assert (buf == [10, 20, 30]).all()


def test_blink_toggles():
    eff = get_effect_or_default("blink")
    colors = [[255, 255, 255], [0, 0, 0], [0, 0, 0]]
    b1 = np.zeros((4, 3), dtype=np.float32)
    b2 = np.zeros((4, 3), dtype=np.float32)
    eff.render(b1, 0.0, 255, 128, colors, None)
    eff.render(b2, 0.15, 255, 128, colors, None)
    assert b1.max() == 255 and b2.max() == 0


def test_analog_flags():
    analog_ids = {e.meta.id for e in all_effects() if e.meta.analog}
    for required in ("solid", "breathing", "blink", "strobe", "fade", "rainbow", "rainbow_cycle", "gradient"):
        assert required in analog_ids
    assert "fire" not in analog_ids
