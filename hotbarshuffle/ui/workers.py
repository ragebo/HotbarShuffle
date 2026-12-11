"""Background jobs that need the game in front: hotbar detection and screen reads."""

from __future__ import annotations

import time

from PySide6.QtCore import QThread, Signal

from hotbarshuffle import winapi
from hotbarshuffle.config import Settings
from hotbarshuffle.engine import DEFAULT_SLOT_VKS
from hotbarshuffle.game import GameWindow
from hotbarshuffle.keys import parse_slot_keys
from hotbarshuffle.vision import DetectionError, HotbarGeometry, detect_hotbar

SETTLE_S = 0.22  # time for the game to draw the new selection


class JobFailed(Exception):
    pass


class GameJob(QThread):
    """Bring Minecraft to the front, then do one job.

    mode "detect": press slots 1, 9, 5, 1, capture each, find the hotbar.
    mode "icons":  capture the hotbar area (needs `geometry`).
    mode "frame":  capture the full client area (for manual calibration).
    """

    message = Signal(str)
    detected = Signal(object)  # {"geometry", "reader", "frame"}
    captured = Signal(object)  # Frame
    failed = Signal(str)

    def __init__(
        self,
        settings: Settings,
        mode: str,
        geometry: HotbarGeometry | None = None,
        restore_slot: int | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.mode = mode
        self.geometry = geometry
        self.restore_slot = restore_slot

    def run(self) -> None:
        try:
            self._run()
        except JobFailed as exc:
            self.failed.emit(str(exc))
        except DetectionError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # report, do not crash the app
            self.failed.emit(f"Unexpected error: {exc}")
        finally:
            self.message.emit("")

    def _sleep(self, seconds: float, game: GameWindow) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.isInterruptionRequested():
                raise JobFailed("Cancelled.")
            if not game.is_foreground():
                raise JobFailed("Minecraft stopped being the active window. Try again.")
            time.sleep(0.03)

    def _wait_for_game(self, game: GameWindow) -> None:
        if not game.refresh(force=True):
            raise JobFailed("Minecraft is not running. Start the game and load a world first.")
        if not game.is_foreground():
            winapi.focus_window(game.hwnd)
        deadline = time.monotonic() + 20.0
        while not game.is_foreground():
            if self.isInterruptionRequested():
                raise JobFailed("Cancelled.")
            if time.monotonic() > deadline:
                raise JobFailed("Minecraft did not become the active window. Click into the game and try again.")
            self.message.emit("Switch to Minecraft")
            time.sleep(0.1)

    def _run(self) -> None:
        game = GameWindow(self.settings.window_title)
        self._wait_for_game(game)

        if self.mode == "detect":
            for n in (3, 2, 1):
                self.message.emit(f"Detecting the hotbar in {n}\nClose all menus and keep the mouse still")
                self._sleep(1.0, game)
            if self.settings.pause_when_cursor_visible and winapi.cursor_visible():
                self.message.emit("Close the menu to continue")
                end = time.monotonic() + 10.0
                while winapi.cursor_visible() and time.monotonic() < end:
                    self._sleep(0.1, game)
            self.message.emit("Detecting the hotbar\nKeep still")
            keys = parse_slot_keys(self.settings.slot_keys) or DEFAULT_SLOT_VKS
            frames = []
            for slot in (0, 8, 4, 0):
                winapi.send_key(keys[slot], self.settings.key_hold_ms)
                self._sleep(SETTLE_S, game)
                frame = game.grab()
                if frame is None:
                    raise JobFailed("The screen capture failed.")
                frames.append(frame)
            restore = self.restore_slot if self.restore_slot is not None else 0
            if restore != 0:
                winapi.send_key(keys[restore], self.settings.key_hold_ms)
            geometry, reader = detect_hotbar(frames[0], frames[1], middle=frames[2], still=frames[3])
            last = frames[3]
            if restore != 0:
                time.sleep(SETTLE_S)
                last = game.grab(geometry.capture_box()) or last
            self.detected.emit({"geometry": geometry, "reader": reader, "frame": last})

        elif self.mode == "icons":
            if self.geometry is None:
                raise JobFailed("Detect the hotbar first.")
            self._sleep(0.35, game)
            rect = game.client_rect()
            if rect is None or not self.geometry.fits(rect[2], rect[3]):
                raise JobFailed("The game window size changed. Detect the hotbar again.")
            frame = game.grab(self.geometry.capture_box())
            if frame is None:
                raise JobFailed("The screen capture failed.")
            self.captured.emit(frame)

        elif self.mode == "frame":
            self._sleep(0.35, game)
            frame = game.grab()
            if frame is None:
                raise JobFailed("The screen capture failed.")
            self.captured.emit(frame)
