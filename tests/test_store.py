import pytest

from piled.models import AddressableConfig, OutputConfig, OutputKind, Segment
from piled.store import Store


def out(oid="o1"):
    return OutputConfig(id=oid, kind=OutputKind.addressable, addressable=AddressableConfig(led_count=10))


def test_output_crud(tmp_path):
    s = Store(tmp_path / "d" / "piled.db")
    s.upsert_output(out().model_dump(mode="json"))
    assert s.get_output("o1")["id"] == "o1"
    assert len(s.list_outputs()) == 1
    s.delete_output("o1")
    assert s.list_outputs() == []
    s.close()


def test_segments_persist(tmp_path):
    s = Store(tmp_path / "piled.db")
    s.set_segments("o1", [Segment(id=0, start=0, stop=5).model_dump(mode="json")])
    assert len(s.get_segments("o1")) == 1
    s.close()


def test_presets(tmp_path):
    s = Store(tmp_path / "piled.db")
    pid = s.save_preset("Evening", "E", {"state": {"brightness": 100}})
    assert s.get_preset(pid)["name"] == "Evening"
    s.save_preset("Updated", "", {"state": {}}, preset_id=pid)
    assert s.get_preset(pid)["name"] == "Updated"
    assert len(s.list_presets()) == 1
    for i in range(300):
        s.save_preset(f"p{i}", "", {})
    assert len(s.list_presets()) == 301
    s.delete_preset(pid)
    assert len(s.list_presets()) == 300
    s.close()


def test_backup_roundtrip(tmp_path):
    s = Store(tmp_path / "piled.db")
    s.upsert_output(out("o1").model_dump(mode="json"))
    s.set_segments("o1", [Segment(id=0, start=0, stop=10).model_dump(mode="json")])
    s.save_preset("p", "", {"a": 1})
    s.set_setting("power", {"max_psu_ma": 5000})
    data = s.export_all()
    s.close()
    s2 = Store(tmp_path / "piled2.db")
    s2.import_all(data)
    assert s2.get_output("o1") is not None
    assert len(s2.get_segments("o1")) == 1
    assert len(s2.list_presets()) == 1
    assert s2.get_setting("power")["max_psu_ma"] == 5000
    s2.close()


def test_migration_idempotent(tmp_path):
    db = tmp_path / "piled.db"
    s1 = Store(db)
    s1.close()
    s2 = Store(db)
    s2.close()


def test_import_rejects_garbage(tmp_path):
    s = Store(tmp_path / "piled.db")
    with pytest.raises(ValueError):
        s.import_all({"nope": 1})
    s.close()
