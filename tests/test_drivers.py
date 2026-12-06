import numpy as np

from piled.drivers import SimulatedDriver, create_driver
from piled.models import AddressableConfig, AnalogConfig, ChannelType, OutputConfig, OutputKind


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
