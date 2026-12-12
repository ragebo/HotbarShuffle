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


def test_gradient_mode_flow(app, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from hotbarshuffle.config import load_config
    from hotbarshuffle.ui.main_window import MainWindow

    w, h, s = 1280, 720, 2
    frames = [Frame(make_scene(w, h, s, sel, ITEMS, world_seed=2, anim_seed=k)) for k, sel in enumerate((0, 8, 4, 0))]
    geom, reader = detect_hotbar(*frames[:2], middle=frames[2], still=frames[3])
    cfg = Config()
    cfg.hotbar = {"geometry": geom.to_dict(), "reader": reader.to_dict()}
    win = MainWindow(cfg, Library(tmp_path / "library.json"), start_hooks=False)
    try:
        win.apply_frame(Frame(make_scene(w, h, s, 0, ITEMS, world_seed=7)), geom, force=True)
        win.mode_grad.click()
        assert cfg.mode == "gradient" and win.grad_panel.isVisibleTo(win) and not win.mix_panel.isVisibleTo(win)
        assert not win.cards[0].use.isVisibleTo(win) and win.cards[0].role.isVisibleTo(win)

        # Start: slot 6 (Tuff). End: slot 9. Slot 3 is empty and cannot be a stop.
        win.cards[5].icon.click()
        win.cards[8].icon.click()
        win.cards[2].icon.click()
        assert cfg.gradient.stops == [5, 8]
        assert win.cards[5].role.text() == "START" and win.cards[8].role.text() == "END"
        assert win.cards[0].role.text() == "not used"

        win.height_spin.setValue(5)
        assert win.engine.pool() == {5: 1.0}
        assert win.cards[5].slider.value() == 100 and win.cards[8].share.text() == "0%"

        win.layer_up_btn.click()
        win.layer_up_btn.click()
        assert win.engine.layer == 2 and win.layer_value.text() == "3"
        assert win.engine.pool() == {5: 0.5, 8: 0.5}

        # The in-game layer key goes through the engine thread callback.
        win.engine.env.game_focused = lambda: True
        win.engine.handle("key", 0x78, 0.0)  # F9
        for _ in range(5):
            app.processEvents()
        assert win.layer_value.text() == "4" and cfg.gradient.layer == 3
        assert win.cards[8].share.text() == "75%"

        win.preview.layer_clicked.emit(4)
        assert win.engine.pool() == {8: 1.0} and not win.layer_up_btn.isEnabled()

        # A middle stop and a reverse.
        win.cards[1].icon.click()
        assert cfg.gradient.stops == [5, 8, 1] and win.cards[8].role.text() == "STOP 2"
        win._reverse_gradient()
        assert cfg.gradient.stops == [1, 8, 5] and win.engine.pool() == {5: 1.0}

        # Back to mix mode: the old weights return and gradient mode is off in the engine.
        win.mode_mix.click()
        assert win.engine.gradient is None and win.cards[0].use.isVisibleTo(win)
        win._save()
        saved = load_config()
        assert saved.mode == "mix" and saved.gradient.stops == [1, 8, 5] and saved.gradient.layer == 4
    finally:
        win.close()
