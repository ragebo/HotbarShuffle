"""Offscreen smoke test of the main window with a synthetic hotbar."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from hotbarshuffle.config import Config  # noqa: E402
from hotbarshuffle.library import Library  # noqa: E402
from hotbarshuffle.vision import Frame, detect_hotbar  # noqa: E402
from tests.synth import make_scene  # noqa: E402

ITEMS = ["Stone Bricks", "Cobblestone", None, "Andesite", "Stone Bricks", "Tuff", None, "Gravel", "Oak Planks"]


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_main_window_flow(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from hotbarshuffle.ui.main_window import MainWindow

    w, h, s = 1280, 720, 2
    frames = [Frame(make_scene(w, h, s, sel, ITEMS, world_seed=2, anim_seed=k)) for k, sel in enumerate((0, 8, 4, 0))]
    geom, reader = detect_hotbar(*frames[:2], middle=frames[2], still=frames[3])
    cfg = Config()
    cfg.hotbar = {"geometry": geom.to_dict(), "reader": reader.to_dict()}
    win = MainWindow(cfg, Library(tmp_path / "library.json"), start_hooks=False)
    try:
        frame = Frame(make_scene(w, h, s, 3, ITEMS, world_seed=7))
        win.apply_frame(frame, geom, force=True)
        assert win.slot_empty == [n is None for n in ITEMS]
        assert win.engine.current == 3

        # Click the icon of slot 1 and slot 2, then set a weight.
        win.cards[0].icon.click()
        win.cards[1].icon.click()
        win.cards[1].spin.setValue(30)
        assert cfg.slots[0].enabled and cfg.slots[1].enabled and cfg.slots[1].weight == 30
        assert win.engine.pool() == {0: 10.0, 1: 30.0}
        assert win.cards[1].share.text() == "75%"

        # Name slot 1. Slot 5 holds the same block, so it gets the name too.
        win.cards[0].name.setText("Stone Bricks")
        win.cards[0].name.editingFinished.emit()
        assert win.slot_name[0] == "Stone Bricks" and win.slot_name[4] == "Stone Bricks"
        assert win.slot_name[1] == ""

        # An empty slot in the mix is skipped.
        win.cards[2].icon.click()
        assert 2 not in win.engine.pool()
        assert win.cards[2].share.text() == "empty"

        # Engine state reaches the UI.
        win.engine.set_enabled(True)
        for _ in range(5):
            app.processEvents()
        assert win.toggle_btn.isChecked() and win.toggle_btn.text().startswith("ON")
    finally:
        win.close()
