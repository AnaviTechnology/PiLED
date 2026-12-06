from piled.color import (
    hex_to_rgb,
    hsv_to_rgb,
    kelvin_to_cct_channels,
    kelvin_to_rgb,
    rgb_to_hex,
    rgb_to_hsv,
    rgb_to_kelvin,
)


def test_hsv_roundtrip():
    for rgb in [(255, 0, 0), (0, 255, 0), (0, 0, 255), (12, 200, 90), (255, 255, 255), (0, 0, 0)]:
        h, s, v = rgb_to_hsv(*rgb)
        r2, g2, b2 = hsv_to_rgb(h, s, v)
        assert abs(r2 - rgb[0]) <= 2 and abs(g2 - rgb[1]) <= 2 and abs(b2 - rgb[2]) <= 2


def test_hex():
    assert hex_to_rgb("#FF8000") == (255, 128, 0)
    assert hex_to_rgb("f80") == (255, 136, 0)
    assert rgb_to_hex(255, 128, 0) == "#FF8000"


def test_kelvin():
    warm = kelvin_to_rgb(2700)
    cool = kelvin_to_rgb(6500)
    assert warm[0] == 255 and warm[2] < cool[2]
    ww, cw = kelvin_to_cct_channels(2700)
    assert ww == 255 and cw == 0
    ww, cw = kelvin_to_cct_channels(6500)
    assert cw == 255 and ww == 0
    assert 2000 <= rgb_to_kelvin(255, 200, 150) <= 12000
