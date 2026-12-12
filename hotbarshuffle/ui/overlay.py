"""The in-game overlay: a click-through window over the Minecraft client area.

It shows:
  * a colored tab above each slot in the mix, with the block's share,
  * a "SHUFFLE ON/OFF" badge to the left of the hotbar,
  * in gradient mode: the layer number and a meter of the whole gradient,
  * messages during hotbar detection.

The window never takes focus or mouse input, and on Windows 10 2004+ it
is hidden from screen captures, so the app never reads its own drawings.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from hotbarshuffle import winapi
from hotbarshuffle.ui import theme
from hotbarshuffle.vision import HotbarGeometry


def phys_to_logical(x: int, y: int, w: int, h: int) -> tuple[QRect, float]:
    """Convert a rectangle in physical screen pixels to Qt's logical pixels.

    Qt keeps each screen's top-left corner in native pixels and scales
    sizes by the screen's device pixel ratio.
    """
    cx, cy = x + w / 2, y + h / 2
    screens = QGuiApplication.screens()
    target = None
    for screen in screens:
        g = screen.geometry()
        dpr = screen.devicePixelRatio()
        if g.x() <= cx < g.x() + g.width() * dpr and g.y() <= cy < g.y() + g.height() * dpr:
            target = screen
            break
    if target is None:
        target = QGuiApplication.primaryScreen()
    g = target.geometry()
    dpr = target.devicePixelRatio() or 1.0
    rect = QRect(
        round(g.x() + (x - g.x()) / dpr),
        round(g.y() + (y - g.y()) / dpr),
        max(1, round(w / dpr)),
        max(1, round(h / dpr)),
    )
    return rect, dpr


class Overlay(QWidget):
    def __init__(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._dpr = 1.0
        self._geom: HotbarGeometry | None = None
        self._shares: dict[int, float] = {}
        self._colors: dict[int, QColor] = {}
        self._enabled = False
        self._show_percent = True
        self._message = ""
        self._flash = ""
        self._flash_until = 0.0
        self._badge_until = 0.0
        self._capture_hidden = False
        self._pulse_slot: int | None = None
        self._pulse_until = 0.0
        self._layer: int | None = None
        self._layers = 0
        self._layer_colors: list[QColor] = []
        self._layer_pulse_until = 0.0
        self._layer_limit = False

    # -- state ------------------------------------------------------------------

    def place(self, phys_rect: tuple[int, int, int, int]) -> None:
        rect, dpr = phys_to_logical(*phys_rect)
        if rect != self.geometry() or dpr != self._dpr:
            self._dpr = dpr
            self.setGeometry(rect)
            self.update()

    def set_hotbar(self, geom: HotbarGeometry | None) -> None:
        self._geom = geom
        self.update()

    def set_mix(self, shares: dict[int, float], colors: dict[int, QColor]) -> None:
        self._shares = dict(shares)
        self._colors = dict(colors)
        self.update()

    def set_enabled(self, on: bool) -> None:
        self._enabled = on
        self._badge_until = time.monotonic() + 2.0
        self.update()
        QTimer.singleShot(2100, self.update)

    def set_show_percent(self, on: bool) -> None:
        self._show_percent = on
        self.update()

    def set_message(self, text: str) -> None:
        self._message = text
        self.update()

    def flash(self, text: str, seconds: float = 5.0) -> None:
        self._flash = text
        self._flash_until = time.monotonic() + seconds
        self.update()
        QTimer.singleShot(int(seconds * 1000) + 50, self.update)

    def pulse(self, slot: int) -> None:
        """Briefly brighten the tab of the slot that was just picked."""
        self._pulse_slot = slot
        self._pulse_until = time.monotonic() + 0.18
        self.update()
        QTimer.singleShot(200, self.update)

    def set_gradient(self, layer: int | None, layers: int, layer_colors: list[QColor]) -> None:
        """Gradient mode: the current layer (None in mix mode) and the color of each layer."""
        self._layer = layer
        self._layers = layers
        self._layer_colors = list(layer_colors)
        self.update()

    def note_layer(self, moved: bool) -> None:
        """Show the badge and highlight it after a layer key press."""
        now = time.monotonic()
        self._badge_until = now + 2.5
        self._layer_pulse_until = now + 0.6
        self._layer_limit = not moved
        self.update()
        QTimer.singleShot(650, self.update)
        QTimer.singleShot(2600, self.update)

    def wants_visible(self) -> bool:
        now = time.monotonic()
        return bool(self._message or now < self._flash_until or self._enabled or now < self._badge_until)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._capture_hidden:
            self._capture_hidden = True
            winapi.exclude_from_capture(int(self.winId()))

    # -- drawing ----------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        now = time.monotonic()
        message = self._message or (self._flash if now < self._flash_until else "")
        show_badge = self._enabled or now < self._badge_until
        g = self._geom
        if not self._message:
            if g is not None:
                if self._enabled:
                    self._draw_tabs(p, g)
                if show_badge:
                    left = self._draw_badge(p, g)
                    if self._layer is not None and self._layer_colors:
                        self._draw_meter(p, g, left)
            elif show_badge:
                self._draw_badge(p, None)
        if message:
            self._draw_message(p, message)
        p.end()

    def _draw_tabs(self, p: QPainter, g: HotbarGeometry) -> None:
        k = 1.0 / self._dpr
        pitch = g.pitch * k
        width = 0.84 * pitch
        height = max(14.0, 0.36 * pitch) if self._show_percent else max(5.0, 0.14 * pitch)
        bottom = (g.cy - 0.9 * g.pitch) * k
        font = QFont(self.font())
        font.setPixelSize(max(9, int(height * 0.62)))
        font.setBold(True)
        p.setFont(font)
        pulse = time.monotonic() < self._pulse_until
        for slot, share in sorted(self._shares.items()):
            cx = (g.cx1 + slot * g.pitch) * k
            rect = QRectF(cx - width / 2, bottom - height, width, height)
            path = QPainterPath()
            path.addRoundedRect(rect, height * 0.3, height * 0.3)
            color = QColor(self._colors.get(slot, QColor(theme.ACCENT)))
            color.setAlpha(255 if pulse and slot == self._pulse_slot else 215)
            p.fillPath(path, color)
            p.setPen(QPen(QColor(0, 0, 0, 150), 1.0))
            p.drawPath(path)
            if pulse and slot == self._pulse_slot:
                p.setPen(QPen(QColor(255, 255, 255, 230), 2.0))
                p.drawPath(path)
            if self._show_percent:
                text = f"{share * 100:.0f}%"
                p.setPen(QColor(0, 0, 0, 200))
                p.drawText(rect.translated(1, 1), Qt.AlignmentFlag.AlignCenter, text)
                p.setPen(QColor(255, 255, 255))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_badge(self, p: QPainter, g: HotbarGeometry | None) -> float:
        """Draw the on/off badge. Return its left edge."""
        k = 1.0 / self._dpr
        on = self._enabled
        if self._layer is not None and self._layers:
            text = f"{'ON' if on else 'OFF'} · LAYER {self._layer + 1}/{self._layers}"
            if self._layer_limit and time.monotonic() < self._badge_until:
                text += " · TOP" if self._layer >= self._layers - 1 else " · BOTTOM"
        else:
            text = "SHUFFLE ON" if on else "SHUFFLE OFF"
        font = QFont(self.font())
        font.setPixelSize(max(11, int((g.pitch * k * 0.24) if g else 13)))
        font.setBold(True)
        p.setFont(font)
        fm = QFontMetricsF(font)
        pad_x, pad_y = fm.height() * 0.7, fm.height() * 0.3
        dot = fm.height() * 0.45
        w = fm.horizontalAdvance(text) + 2 * pad_x + dot + pad_x * 0.5
        h = fm.height() + 2 * pad_y
        if g is not None:
            right = (g.cx1 - 0.62 * g.pitch) * k - 0.3 * g.pitch * k
            rect = QRectF(right - w, g.cy * k - h / 2, w, h)
        else:
            rect = QRectF(14, 14, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, h / 2, h / 2)
        p.fillPath(path, QColor(108, 192, 74, 235) if on else QColor(40, 43, 50, 225))
        p.setPen(QPen(QColor(0, 0, 0, 120), 1.0))
        p.drawPath(path)
        dot_rect = QRectF(rect.left() + pad_x, rect.center().y() - dot / 2, dot, dot)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(14, 26, 9) if on else QColor(140, 146, 158))
        p.drawEllipse(dot_rect)
        p.setPen(QColor(14, 26, 9) if on else QColor(220, 222, 228))
        text_rect = QRectF(dot_rect.right() + pad_x * 0.5, rect.top(), rect.right() - dot_rect.right(), rect.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        if time.monotonic() < self._layer_pulse_until:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 230), 2.0))
            p.drawPath(path)
        return rect.left()

    def _draw_meter(self, p: QPainter, g: HotbarGeometry, right: float) -> None:
        """A vertical bar with the color of each layer and a marker at the current layer."""
        k = 1.0 / self._dpr
        pitch = g.pitch * k
        n = len(self._layer_colors)
        w = max(8.0, 0.2 * pitch)
        h = max(60.0, 2.4 * pitch)
        bottom = (g.cy + 0.45 * g.pitch) * k
        x = right - 0.3 * pitch - w
        back = QRectF(x - 4, bottom - h - 4, w + 8, h + 8)
        path = QPainterPath()
        path.addRoundedRect(back, 5, 5)
        p.fillPath(path, QColor(20, 22, 26, 225))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        row = h / n
        for i, color in enumerate(self._layer_colors):
            p.fillRect(QRectF(x, bottom - (i + 1) * row, w, row + 0.5), color)
        layer = min(max(self._layer or 0, 0), n - 1)
        top = bottom - (layer + 1) * row
        marker = QRectF(x - 2, top - 1.5, w + 4, max(3.0, row + 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 2.0))
        p.drawRect(marker)
        cy = top + row / 2
        a = max(4.0, 0.08 * pitch)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawPolygon(QPolygonF([QPointF(x - 6, cy), QPointF(x - 6 - a, cy - a), QPointF(x - 6 - a, cy + a)]))

    def _draw_message(self, p: QPainter, text: str) -> None:
        font = QFont(self.font())
        font.setPixelSize(max(16, min(26, self.height() // 36)))
        font.setBold(True)
        p.setFont(font)
        fm = QFontMetricsF(font)
        lines = text.split("\n")
        tw = max(fm.horizontalAdvance(line) for line in lines)
        th = fm.lineSpacing() * len(lines)
        w, h = tw + fm.height() * 2.2, th + fm.height() * 1.4
        rect = QRectF((self.width() - w) / 2, self.height() * 0.28 - h / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)
        p.fillPath(path, QColor(16, 17, 21, 215))
        p.setPen(QPen(QColor(theme.ACCENT), 2.0))
        p.drawPath(path)
        p.setPen(QColor(theme.TEXT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
