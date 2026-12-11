"""Access to the Minecraft window: find it, read its size and capture it."""

from __future__ import annotations

import threading
import time

import numpy as np

from hotbarshuffle import winapi
from hotbarshuffle.vision import Frame

_local = threading.local()


def _grab_screen(left: int, top: int, width: int, height: int) -> np.ndarray:
    """Capture a screen area as an RGB array. Each thread gets its own mss object."""
    sct = getattr(_local, "sct", None)
    if sct is None:
        import mss

        sct = mss.mss()
        _local.sct = sct
    shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
    bgra = np.frombuffer(shot.bgra, np.uint8).reshape(shot.height, shot.width, 4)
    return bgra[:, :, 2::-1].copy()


class GameWindow:
    """Finds the game window and keeps its handle. Use one object per thread."""

    def __init__(self, title: str = "Minecraft") -> None:
        self.title = title
        self.hwnd: int | None = None
        self._last_search = 0.0

    def refresh(self, force: bool = False) -> bool:
        if self.hwnd and winapi.is_window(self.hwnd):
            return True
        self.hwnd = None
        now = time.monotonic()
        if force or now - self._last_search > 1.0:
            self._last_search = now
            self.hwnd = winapi.find_game_window(self.title)
        return self.hwnd is not None

    def client_rect(self) -> tuple[int, int, int, int] | None:
        if not self.refresh():
            return None
        return winapi.client_rect(self.hwnd)

    def is_foreground(self) -> bool:
        return self.refresh() and winapi.is_foreground(self.hwnd)

    def grab(self, box: tuple[int, int, int, int] | None = None) -> Frame | None:
        """Capture the client area, or a client-coordinate box (x0, y0, x1, y1) of it."""
        rect = self.client_rect()
        if rect is None:
            return None
        left, top, width, height = rect
        x0, y0, x1, y1 = box if box is not None else (0, 0, width, height)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(width, x1), min(height, y1)
        if x1 <= x0 or y1 <= y0:
            return None
        try:
            pixels = _grab_screen(left + x0, top + y0, x1 - x0, y1 - y0)
        except Exception:
            return None
        return Frame(pixels, origin=(x0, y0))
