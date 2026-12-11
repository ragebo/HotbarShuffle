import pytest

from hotbarshuffle.vision import (
    DetectionError,
    Frame,
    SelectionReader,
    detect_hotbar,
    fingerprint_distance,
    geometry_from_outline,
    icon_fingerprint,
    looks_empty,
)
from tests.synth import expected_geometry, make_scene

ITEMS = [
    "Stone Bricks",
    "Cobblestone",
    None,
    "Andesite",
    "Mossy Stone Bricks",
    "Tuff",
    None,
    "Gravel",
    "Oak Planks",
]

SIZES = [
    (1920, 1080, 3),
    (1366, 768, 2),  # hotbar center is 2 px off the window center
    (1280, 720, 2),
    (1600, 900, 3),
    (2560, 1440, 4),
    (1365, 767, 3),  # odd size
]


def _detect(w, h, s, items=ITEMS, **kw):
    a = Frame(make_scene(w, h, s, 0, items, world_seed=1, anim_seed=1, **kw))
    b = Frame(make_scene(w, h, s, 8, items, world_seed=1, anim_seed=2, **kw))
    c = Frame(make_scene(w, h, s, 4, items, world_seed=1, anim_seed=3, **kw))
    a2 = Frame(make_scene(w, h, s, 0, items, world_seed=1, anim_seed=4, **kw))
    return detect_hotbar(a, b, middle=c, still=a2)


@pytest.mark.parametrize("w,h,s", SIZES)
def test_detects_geometry(w, h, s):
    geom, reader = _detect(w, h, s)
    cx1, cy, pitch = expected_geometry(w, h, s)
    assert abs(geom.pitch - pitch) < 0.35
    assert abs(geom.cx1 - cx1) < 1.5
    assert abs(geom.cy - cy) < 1.5
    assert (geom.client_w, geom.client_h) == (w, h)


def test_detects_with_empty_end_slots_and_no_popup():
    items = [None, "Tuff", "Gravel", None, None, "Andesite", None, "Cobblestone", None]
    geom, _ = _detect(1920, 1080, 3, items=items, popup=False)
    cx1, cy, pitch = expected_geometry(1920, 1080, 3)
    assert abs(geom.cx1 - cx1) < 1.5 and abs(geom.pitch - pitch) < 0.35


@pytest.mark.parametrize("w,h,s", [(1920, 1080, 3), (1366, 768, 2)])
def test_reader_finds_every_slot_in_new_scenes(w, h, s):
    geom, reader = _detect(w, h, s)
    for sel in range(9):
        frame = Frame(make_scene(w, h, s, sel, ITEMS, world_seed=50 + sel))
        slot, margin = reader.read(frame, geom)
        assert slot == sel, (sel, slot, margin)
        assert margin > 1.0


def test_reader_round_trip_and_capture_box():
    geom, reader = _detect(1920, 1080, 3)
    reader2 = SelectionReader.from_dict(reader.to_dict())
    full = make_scene(1920, 1080, 3, 6, ITEMS, world_seed=9)
    x0, y0, x1, y1 = geom.capture_box()
    part = Frame(full[y0:y1, x0:x1], origin=(x0, y0))
    assert reader2.read(part, geom)[0] == 6


def test_fingerprints_match_same_block_and_detect_empty():
    geom, _ = _detect(1920, 1080, 3)
    f1 = Frame(make_scene(1920, 1080, 3, 0, ITEMS, world_seed=3))
    shuffled = ["Oak Planks", None, "Cobblestone", "Stone Bricks", None, "Tuff", "Gravel", "Andesite", None]
    f2 = Frame(make_scene(1920, 1080, 3, 5, shuffled, world_seed=4, counts=True))
    fp1 = {name: icon_fingerprint(f1, geom, i) for i, name in enumerate(ITEMS)}
    fp2 = {name: icon_fingerprint(f2, geom, i) for i, name in enumerate(shuffled)}
    for name in ("Stone Bricks", "Cobblestone", "Tuff", "Gravel", "Andesite", "Oak Planks"):
        assert fingerprint_distance(fp1[name], fp2[name]) < 4, name
    assert fingerprint_distance(fp1["Stone Bricks"], fp1["Oak Planks"]) > 15
    assert looks_empty(fp1[None]) and looks_empty(fp2[None])
    assert not any(looks_empty(fp1[n]) for n in ITEMS if n)


def test_detection_fails_cleanly_when_nothing_moves():
    a = Frame(make_scene(1280, 720, 2, 0, ITEMS))
    with pytest.raises(DetectionError):
        detect_hotbar(a, a)


def test_manual_outline():
    cx1, cy, pitch = expected_geometry(1920, 1080, 3)
    x0 = cx1 - 11 * 3
    g = geometry_from_outline(x0, cy - 33, x0 + 182 * 3, cy + 33, 1920, 1080)
    assert abs(g.cx1 - cx1) < 0.01 and abs(g.pitch - pitch) < 0.01 and abs(g.cy - cy) < 0.01
