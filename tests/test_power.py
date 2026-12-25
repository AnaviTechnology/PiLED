import numpy as np

from piled.models import (
    DEFAULT_LED_COUNT,
    DEFAULT_MAX_PSU_MA,
    AddressableConfig,
    AnalogConfig,
    ChannelType,
    OutputConfig,
    OutputKind,
    PowerSettings,
)
from piled.power import PowerLimiter


def addr_output(n=100, **kw):
    return OutputConfig(
        id="o1", name="strip", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=n, **kw),
    )


def test_default_psu_budget_uses_constant():
    assert PowerSettings().max_psu_ma == DEFAULT_MAX_PSU_MA


def test_addressable_full_white_estimate():
    out = addr_output(100, ma_per_led=60, idle_ma=1)
    frame = np.full((100, 3), 255.0)
    ma = PowerLimiter.estimate_addressable(frame, out.addressable)
    assert abs(ma - (100 * 60 + 100 * 1)) < 1e-6


def test_addressable_color_aware():
    out = addr_output(100, ma_per_led=60, idle_ma=1)
    red = np.zeros((100, 3)); red[:, 0] = 255.0
    ma = PowerLimiter.estimate_addressable(red, out.addressable)
    assert abs(ma - (100 * 20 + 100 * 1)) < 1e-6
    off = np.zeros((100, 3))
    ma_off = PowerLimiter.estimate_addressable(off, out.addressable)
    assert abs(ma_off - 100 * 1) < 1e-6


def test_analog_estimate():
    out = OutputConfig(
        id="a1", kind=OutputKind.analog,
        analog=AnalogConfig(channel_type=ChannelType.RGB, led_count=60),
    )
    vals = np.array([255.0, 128.0, 0.0])
    ma = PowerLimiter.estimate_analog(vals, out.analog)
    per_channel = out.analog.led_count * out.analog.ma_per_led_channel
    assert abs(ma - per_channel * (1 + 128 / 255)) < 1e-6


def test_global_limiter_scales_down():
    lim = PowerLimiter(PowerSettings(limiter_enabled=True, max_psu_ma=3000))
    out = addr_output(100, ma_per_led=60, idle_ma=1)
    frame = np.full((100, 3), 255.0)
    res = lim.compute([(out, frame)])
    assert res.active
    assert abs(res.multiplier - 3000 / 6100) < 1e-6
    assert res.reduction_pct > 0
    assert res.outputs[0].multiplier < 1.0
    assert abs(res.total_ma - 3000) < 1.0


def test_limiter_restores_below_budget():
    lim = PowerLimiter(PowerSettings(limiter_enabled=True, max_psu_ma=10000))
    out = addr_output(10, ma_per_led=60, idle_ma=0)
    frame = np.full((10, 3), 255.0)
    res = lim.compute([(out, frame)])
    assert not res.active and res.multiplier == 1.0


def test_per_output_budget():
    lim = PowerLimiter(PowerSettings(limiter_enabled=True, max_psu_ma=100000, per_output_enabled=True))
    out = addr_output(100, ma_per_led=60, idle_ma=0)
    out.power.max_ma = 1000
    out.power.limiter_enabled = True
    frame = np.full((100, 3), 255.0)
    res = lim.compute([(out, frame)])
    assert abs(res.outputs[0].multiplier - 1000 / 6000) < 1e-6
    assert res.outputs[0].budget_ma == 1000


def test_limiter_disabled():
    lim = PowerLimiter(PowerSettings(limiter_enabled=False, max_psu_ma=1))
    out = addr_output(100)
    frame = np.full((100, 3), 255.0)
    res = lim.compute([(out, frame)])
    assert res.multiplier == 1.0 and not res.active


def test_safety_reserve():
    lim = PowerLimiter(PowerSettings(limiter_enabled=True, max_psu_ma=1000, safety_reserve_ma=200))
    out = addr_output(100, ma_per_led=60, idle_ma=0)
    frame = np.full((100, 3), 255.0)
    res = lim.compute([(out, frame)])
    assert abs(res.multiplier - 800 / 6000) < 1e-6


def test_analog_estimate_scales_with_led_count():
    full = np.full(3, 255.0)
    assert AnalogConfig().led_count == DEFAULT_LED_COUNT
    assert abs(PowerLimiter.estimate_analog(full, AnalogConfig()) - 600.0) < 1e-6
    assert abs(PowerLimiter.estimate_analog(full, AnalogConfig(led_count=150)) - 3000.0) < 1e-6
