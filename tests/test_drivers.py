import sys
import types

import numpy as np

from piled.drivers import DriverUnavailable, SimulatedDriver, create_driver
from piled.models import (
    AddressableConfig,
    AnalogConfig,
    ChannelType,
    DriverBackend,
    OutputConfig,
    OutputKind,
)


def _fake_blinka(monkeypatch):
    """Install fake `board`/`neopixel` modules so the Blinka driver is testable off-Pi."""

    class FakeNeoPixel:
        def __init__(self, pin, n, *, bpp=3, brightness=1.0, auto_write=True, pixel_order=None):
            self.pin, self.n, self.bpp = pin, n, bpp
            self.brightness = brightness
            self.auto_write = auto_write
            self.pixel_order = pixel_order
            self.buf = [(0,) * bpp for _ in range(n)]
            self.shows = 0
            self.deinited = False

        def fill(self, color):
            self.buf = [tuple(color)] * self.n

        def show(self):
            self.shows += 1

        def deinit(self):
            self.deinited = True

        def __setitem__(self, i, value):
            if isinstance(i, slice):
                rng = range(*i.indices(self.n))
                vals = list(value)
                assert len(vals) == len(rng)
                for j, v in zip(rng, vals):
                    self.buf[j] = tuple(v)
            else:
                self.buf[i] = tuple(value)

        def __getitem__(self, i):
            return self.buf[i]

    fake_np = types.ModuleType("neopixel")
    fake_np.NeoPixel = FakeNeoPixel
    fake_np.GRB = "GRB"
    fake_np.RGB = "RGB"
    fake_board = types.ModuleType("board")
    for gpio in (10, 12, 18, 21):
        setattr(fake_board, f"D{gpio}", f"GPIO{gpio}")
    monkeypatch.setitem(sys.modules, "neopixel", fake_np)
    monkeypatch.setitem(sys.modules, "board", fake_board)
    return fake_np


def test_factory_returns_simulated_when_forced():
    out = OutputConfig(
        id="x", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=10),
    )
    d = create_driver(out, simulate=True)
    assert isinstance(d, SimulatedDriver)
    cap = d.capabilities()
    assert cap.kind == "addressable" and cap.pixels == 10 and not cap.hardware


def test_factory_analog_simulated():
    out = OutputConfig(
        id="a", kind=OutputKind.analog,
        analog=AnalogConfig(channel_type=ChannelType.RGB),
    )
    d = create_driver(out, simulate=True)
    assert d.capabilities().kind == "analog"
    assert d.capabilities().channels == 3


def test_simulated_write_and_shutdown():
    d = SimulatedDriver("addressable", pixels=5, channels=3)
    d.init()
    frame = np.full((5, 3), 200, dtype=np.uint8)
    d.write(frame)
    assert (d.last_frame() == 200).all()
    d.set_fps(40.0)
    assert d.status().fps == 40.0
    d.shutdown()
    assert (d.last_frame() == 0).all()


def test_factory_falls_back_on_this_machine():
    out = OutputConfig(
        id="y", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=8, data_gpio=18),
    )
    d = create_driver(out, simulate=False)
    assert isinstance(d, SimulatedDriver)


def test_neopixel_driver_write_and_shutdown(monkeypatch):
    _fake_blinka(monkeypatch)
    from piled.drivers.neopixel import NeoPixelDriver

    out = OutputConfig(
        id="n", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=4, data_gpio=18, driver=DriverBackend.NEOPIXEL),
    )
    d = create_driver(out, simulate=False)
    assert isinstance(d, NeoPixelDriver)
    cap = d.capabilities()
    assert cap.hardware and cap.pixels == 4 and cap.protocol == "WS2812B"
    assert "GPIO18" in d.status().detail

    frame = np.arange(12, dtype=np.uint8).reshape(4, 3)
    d.write(frame)
    px = d._pixels
    assert px.buf[0] == (0, 1, 2) and px.buf[3] == (9, 10, 11)
    assert px.shows >= 2  # init clear + write
    assert px.pixel_order == "GRB"

    d.shutdown()
    assert px.deinited and all(v == (0, 0, 0) for v in px.buf)


def test_neopixel_reverse_and_rgbw(monkeypatch):
    _fake_blinka(monkeypatch)
    out = OutputConfig(
        id="r", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=3, data_gpio=18, rgbw=True, reverse=True,
                                       driver=DriverBackend.NEOPIXEL),
    )
    d = create_driver(out, simulate=False)
    assert d.capabilities().channels == 4
    frame = np.array([[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]], dtype=np.uint8)
    d.write(frame)
    assert d._pixels.buf[0] == (9, 10, 11, 12)  # reversed: last frame row -> pixel 0
    assert d._pixels.buf[2] == (1, 2, 3, 4)
    assert d._pixels.pixel_order == "GRBW"


def test_neopixel_rejects_unsupported_gpio(monkeypatch):
    _fake_blinka(monkeypatch)
    from piled.drivers.neopixel import NeoPixelDriver

    out = OutputConfig(
        id="bad", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=4, data_gpio=7, driver=DriverBackend.NEOPIXEL),
    )
    try:
        NeoPixelDriver(out)
        raise AssertionError("expected DriverUnavailable")
    except DriverUnavailable:
        pass
    # factory falls back to simulated
    assert isinstance(create_driver(out, simulate=False), SimulatedDriver)


def test_neopixel_offset_is_clamped(monkeypatch):
    _fake_blinka(monkeypatch)
    out = OutputConfig(
        id="o", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=4, data_gpio=18, offset=10,
                                       driver=DriverBackend.NEOPIXEL),
    )
    d = create_driver(out, simulate=False)
    d.write(np.full((4, 3), 200, dtype=np.uint8))  # offset 10 must not write out of range
    assert d._pixels.buf[0] == (200, 200, 200)
    assert d._pixels.buf[3] == (200, 200, 200)


def test_neopixel_releases_pi5_pio_on_init_and_shutdown(monkeypatch):
    calls = []
    fake_pi5 = types.ModuleType("adafruit_raspberry_pi5_neopixel_write")
    fake_pi5.free_pio = lambda: calls.append("free_pio")
    monkeypatch.setitem(sys.modules, "adafruit_raspberry_pi5_neopixel_write", fake_pi5)
    _fake_blinka(monkeypatch)
    from piled.drivers.neopixel import NeoPixelDriver

    out = OutputConfig(
        id="p", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=4, data_gpio=18, driver=DriverBackend.NEOPIXEL),
    )
    d = NeoPixelDriver(out)
    d.init()
    d.write(np.zeros((4, 3), dtype=np.uint8))
    d.shutdown()
    # free_pio() must be called on init and on shutdown, so that re-creating
    # the driver on the same pin re-muxes the pad to PIO (Pi 5)
    assert calls == ["free_pio", "free_pio"]


def test_legacy_ws281x_driver_value_maps_to_auto():
    # the direct rpi_ws281x backend was removed; Blinka neopixel covers it
    out = OutputConfig(
        id="w", kind=OutputKind.addressable,
        addressable=AddressableConfig(led_count=4, data_gpio=18, driver="ws281x"),
    )
    assert out.addressable.driver == DriverBackend.AUTO
    # without Blinka installed this falls back to simulated
    assert isinstance(create_driver(out, simulate=False), SimulatedDriver)
