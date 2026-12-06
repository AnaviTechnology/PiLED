import pytest

from piled.models import AddressableConfig, OutputConfig, OutputKind, Segment


def make_addr(oid="s1", start=0, leds=30):
    return OutputConfig(
        id=oid, name=oid, kind=OutputKind.addressable,
        start_index=start,
        addressable=AddressableConfig(led_count=leds),
    )


def test_add_and_list(engine):
    rt = engine.outputs.add(make_addr())
    assert rt.config.id == "s1"
    assert len(engine.outputs.list()) == 1
    assert engine.outputs.address_space()["length"] == 30


def test_overlap_prevented(engine):
    engine.outputs.add(make_addr("s1", start=0, leds=30))
    with pytest.raises(ValueError):
        engine.outputs.add(make_addr("s2", start=10, leds=30))
    engine.outputs.add(make_addr("s2", start=30, leds=10))
    assert engine.outputs.address_space()["length"] == 40


def test_duplicate_id_rejected(engine):
    engine.outputs.add(make_addr("s1"))
    with pytest.raises(ValueError):
        engine.outputs.add(make_addr("s1"))


def test_remove(engine):
    engine.outputs.add(make_addr("s1"))
    engine.outputs.remove("s1")
    assert engine.outputs.list() == []


def test_segments_validation(engine):
    engine.outputs.add(make_addr("s1", leds=100))
    segs = [Segment(id=0, start=0, stop=50), Segment(id=1, start=50, stop=100)]
    engine.outputs.set_segments("s1", segs)
    assert len(engine.outputs.get_segments("s1")) == 2
    with pytest.raises(ValueError):
        engine.outputs.set_segments("s1", [Segment(id=0, start=0, stop=60), Segment(id=1, start=50, stop=100)])
    with pytest.raises(ValueError):
        engine.outputs.set_segments("s1", [Segment(id=0, start=90, stop=200)])


def test_persistence_roundtrip(engine, settings):
    from piled.engine import Engine

    engine.outputs.add(make_addr("s1", leds=40))
    engine.outputs.set_segments("s1", [Segment(id=0, start=0, stop=20), Segment(id=1, start=20, stop=40)])
    engine.stop()
    e2 = Engine(settings)
    e2.start()
    try:
        assert len(e2.outputs.list()) == 1
        assert len(e2.outputs.get_segments("s1")) == 2
    finally:
        e2.stop()
