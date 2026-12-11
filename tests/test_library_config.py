import json

import numpy as np

from hotbarshuffle.config import Config, load_config, save_config
from hotbarshuffle.keys import parse_slot_keys, vk_from_name
from hotbarshuffle.library import Library


def _fp(seed):
    return np.random.default_rng(seed).integers(0, 255, (16, 16, 3), dtype=np.uint8)


def test_library_learn_match_rename_and_reload(tmp_path):
    path = tmp_path / "library.json"
    lib = Library(path)
    a, b = _fp(1), _fp(2)
    lib.learn("Stone Bricks", a)
    lib.learn("Tuff", b)
    noisy = np.clip(a.astype(int) + 3, 0, 255).astype(np.uint8)
    assert lib.match(noisy)[0] == "Stone Bricks"
    assert lib.match(_fp(3)) is None
    lib.learn("Mossy Stone Bricks", noisy)  # replaces the close sample
    assert lib.names() == ["Mossy Stone Bricks", "Tuff"]
    lib.rename("Tuff", "Tuff Bricks")
    lib2 = Library.load(path)
    assert lib2.match(b)[0] == "Tuff Bricks"
    lib2.learn("", b)  # empty name forgets it
    assert Library.load(path).match(b) is None


def test_config_round_trip_and_bad_values(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    cfg.slots[3].enabled = True
    cfg.slots[3].weight = 42
    cfg.settings.switch_delay_ms = 80
    cfg.hotbar = {"geometry": {"client_w": 1, "client_h": 1, "cx1": 1, "cy": 1, "pitch": 1}, "reader": None}
    save_config(cfg, path)
    cfg2 = load_config(path)
    assert cfg2.slots[3].enabled and cfg2.slots[3].weight == 42
    assert cfg2.settings.switch_delay_ms == 80 and cfg2.hotbar["geometry"]["pitch"] == 1
    assert cfg2.weights() == {3: 42.0}

    path.write_text(json.dumps({"settings": {"switch_delay_ms": "fast", "trigger": 5, "nope": 1}, "slots": [{"weight": 999}]}))
    cfg3 = load_config(path)
    assert cfg3.settings.switch_delay_ms == 45 and cfg3.settings.trigger == "press"
    assert cfg3.slots[0].weight == 100
    path.write_text("not json")
    assert load_config(path).settings.toggle_hotkey == "F8"


def test_key_names():
    assert vk_from_name("F8") == 0x77
    assert vk_from_name("5") == 0x35
    assert vk_from_name("q") == 0x51
    assert vk_from_name("numpad3") == 0x63
    assert vk_from_name("Page Up") == 0x21
    assert vk_from_name("bogus") is None
    assert parse_slot_keys("123456789") == [0x31 + i for i in range(9)]
    assert parse_slot_keys("F1,F2,F3,F4,F5,F6,F7,F8,F9") == [0x70 + i for i in range(9)]
    assert parse_slot_keys("12345678") is None
