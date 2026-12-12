"""Custom widgets: the slot card and the mix bar."""

from __future__ import annotations

import math
import random

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hotbarshuffle.ui import theme


def array_pixmap(arr: np.ndarray) -> QPixmap:
    """Convert an RGB numpy image to a QPixmap of the same size."""
    arr = np.ascontiguousarray(arr[:, :, :3], dtype=np.uint8)
    h, w = arr.shape[:2]
    img = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(img)


def to_pixmap(arr: np.ndarray, size: int, smooth: bool = True) -> QPixmap:
    """Convert an RGB numpy image to a QPixmap that fits in `size` x `size`."""
    mode = Qt.TransformationMode.SmoothTransformation if smooth else Qt.TransformationMode.FastTransformation
    return array_pixmap(arr).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, mode)


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    for child in widget.findChildren(QWidget):
        child.style().unpolish(child)
        child.style().polish(child)


class SlotCard(QFrame):
    """One hotbar slot: icon, name, "in mix" switch and a weight fader."""

    changed = Signal(int)
    name_edited = Signal(int, str)
    icon_clicked = Signal(int)  # gradient mode: add or remove this slot as a stop

    _MIX_TIP = "Click to add this block to the mix, or to take it out"
    _GRADIENT_TIP = "Click to add this block to the gradient (bottom to top), or to take it out"
    _NAME_TIP = "Type the block name once. The app then knows this block in any slot."

    def __init__(self, index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.index = index
        self.setObjectName("slotCard")
        self.setProperty("active", False)
        self.setProperty("current", False)
        self.setFixedWidth(98)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(4)
        self.num = QLabel(str(index + 1))
        self.num.setObjectName("slotNum")
        self.key = QLabel("")
        self.key.setObjectName("slotKey")
        head.addWidget(self.num)
        head.addStretch(1)
        head.addWidget(self.key)
        lay.addLayout(head)

        self.icon = QToolButton()
        self.icon.setObjectName("slotIcon")
        self.icon.setFixedSize(66, 66)
        self.icon.setIconSize(QSize(58, 58))
        self.icon.setCursor(Qt.CursorShape.PointingHandCursor)
        self.icon.setToolTip(self._MIX_TIP)
        self.icon.setText("?")
        self.icon.clicked.connect(self._icon_clicked)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)

        self.name = QLineEdit()
        self.name.setObjectName("slotName")
        self.name.setPlaceholderText("Name it")
        self.name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name.setToolTip(self._NAME_TIP)
        self.name.editingFinished.connect(self._name_done)
        lay.addWidget(self.name)

        self.use = QCheckBox("In mix")
        self.use.toggled.connect(self._use_toggled)
        lay.addWidget(self.use, 0, Qt.AlignmentFlag.AlignHCenter)

        self.role = QLabel("")
        self.role.setObjectName("slotRole")
        self.role.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.role.setFixedHeight(20)
        self.role.hide()
        lay.addWidget(self.role, 0, Qt.AlignmentFlag.AlignHCenter)

        self.slider = QSlider(Qt.Orientation.Vertical)
        self.slider.setRange(1, 100)
        self.slider.setFixedHeight(112)
        self.slider.setToolTip("Weight: a higher value makes this block more common")
        self.slider.valueChanged.connect(self._slider_moved)
        lay.addWidget(self.slider, 0, Qt.AlignmentFlag.AlignHCenter)

        self.spin = QSpinBox()
        self.spin.setRange(1, 100)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setFixedWidth(58)
        self.spin.valueChanged.connect(self._spin_changed)
        lay.addWidget(self.spin, 0, Qt.AlignmentFlag.AlignHCenter)

        self.share = QLabel("off")
        self.share.setObjectName("slotShare")
        self.share.setProperty("off", True)
        self.share.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.share)

        self._last_name = ""
        self._gradient = False
        self._update_enabled_look()

    # -- state ------------------------------------------------------------------

    @property
    def in_mix(self) -> bool:
        return self.use.isChecked()

    @property
    def weight(self) -> int:
        return self.spin.value()

    def set_state(self, in_mix: bool, weight: int) -> None:
        for w in (self.use, self.slider, self.spin):
            w.blockSignals(True)
        self.use.setChecked(in_mix)
        self.slider.setValue(weight)
        self.spin.setValue(weight)
        for w in (self.use, self.slider, self.spin):
            w.blockSignals(False)
        self._update_enabled_look()

    def set_share(self, share: float | None, note: str = "off") -> None:
        if share is None:
            self.share.setText(note)
            self.share.setProperty("off", True)
        else:
            pct = share * 100
            self.share.setText(f"{pct:.0f}%" if pct >= 1 or pct == 0 else "<1%")
            self.share.setProperty("off", False)
        repolish(self.share)

    def set_icon(self, pixmap: QPixmap | None, empty: bool) -> None:
        if empty or pixmap is None:
            self.icon.setIcon(QPixmap())
            self.icon.setText("empty" if empty else "?")
        else:
            self.icon.setText("")
            self.icon.setIcon(pixmap)

    def set_name(self, text: str) -> None:
        self._last_name = text
        if not self.name.hasFocus():
            self.name.setText(text)
            self.name.setCursorPosition(0)  # show the start of a long name
        self.name.setToolTip(text or self._NAME_TIP)

    def set_current(self, current: bool) -> None:
        if self.property("current") != current:
            self.setProperty("current", current)
            repolish(self)

    def set_key_label(self, text: str) -> None:
        self.key.setText(text)

    def set_mode(self, gradient: bool) -> None:
        """Mix mode: the user sets the weight. Gradient mode: the fader shows the layer share."""
        self._gradient = gradient
        self.use.setVisible(not gradient)
        self.role.setVisible(gradient)
        self.spin.setVisible(not gradient)
        self.slider.blockSignals(True)
        self.slider.setRange(0 if gradient else 1, 100)
        self.slider.blockSignals(False)
        self.icon.setToolTip(self._GRADIENT_TIP if gradient else self._MIX_TIP)
        self.slider.setToolTip(
            "Share of this block at the current layer. The gradient sets it."
            if gradient
            else "Weight: a higher value makes this block more common"
        )
        if not gradient:
            self.slider.setProperty("auto", False)
            repolish(self.slider)
            self._update_enabled_look()

    def set_gradient_state(self, role: str, share: float | None) -> None:
        """role: "START", "END", "STOP 2"... or "" if the slot is not in the gradient."""
        stop = bool(role)
        self.role.setText(role if stop else "not used")
        if self.role.property("stop") != stop:
            self.role.setProperty("stop", stop)
            repolish(self.role)
        self.slider.blockSignals(True)
        self.slider.setValue(round((share or 0.0) * 100))
        self.slider.blockSignals(False)
        self.slider.setEnabled(False)
        if self.slider.property("auto") != stop:
            self.slider.setProperty("auto", stop)
            repolish(self.slider)
        if self.property("active") != stop:
            self.setProperty("active", stop)
            repolish(self)
        self.set_share(share if stop else None, "off")

    # -- events -----------------------------------------------------------------

    def _icon_clicked(self) -> None:
        if self._gradient:
            self.icon_clicked.emit(self.index)
        else:
            self.use.toggle()

    def _use_toggled(self, _checked: bool) -> None:
        self._update_enabled_look()
        self.changed.emit(self.index)

    def _slider_moved(self, value: int) -> None:
        self.spin.blockSignals(True)
        self.spin.setValue(value)
        self.spin.blockSignals(False)
        self.changed.emit(self.index)

    def _spin_changed(self, value: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(value)
        self.slider.blockSignals(False)
        self.changed.emit(self.index)

    def _name_done(self) -> None:
        text = self.name.text().strip()
        self.name.setCursorPosition(0)
        if text != self._last_name:
            self._last_name = text
            self.name_edited.emit(self.index, text)

    def _update_enabled_look(self) -> None:
        on = self.use.isChecked()
        self.slider.setEnabled(on)
        self.spin.setEnabled(on)
        if self.property("active") != on:
            self.setProperty("active", on)
            repolish(self)


class MixBar(QWidget):
    """A bar that shows the long-run share of each block in the mix."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(36)
        self._segments: list[tuple[int, float, QColor, str]] = []
        self.empty_text = "Put blocks in the mix to see the texture ratio"

    def set_segments(self, segments: list[tuple[int, float, QColor, str]]) -> None:
        """segments: (slot index, share 0..1, color, name)."""
        self._segments = segments
        tips = [f"Slot {s + 1}{' · ' + n if n else ''}: {sh * 100:.1f}%" for s, sh, _c, n in segments]
        self.setToolTip("\n".join(tips))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)
        p.fillPath(path, QColor(theme.FIELD))
        if not self._segments:
            p.setPen(QColor(theme.MUTED))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.empty_text)
            p.end()
            return
        p.setClipPath(path)
        font = QFont(p.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        x = r.left()
        for k, (slot, share, color, _name) in enumerate(self._segments):
            w = r.right() - x if k == len(self._segments) - 1 else share * r.width()
            seg = QRectF(x, r.top(), w, r.height())
            p.fillRect(seg, color)
            if k:
                p.fillRect(QRectF(x - 1, r.top(), 2, r.height()), QColor(0, 0, 0, 120))
            luma = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
            p.setPen(QColor("#111111") if luma > 150 else QColor("#ffffff"))
            if w >= 58:
                p.drawText(seg, Qt.AlignmentFlag.AlignCenter, f"{slot + 1} · {share * 100:.0f}%")
            elif w >= 16:
                p.drawText(seg, Qt.AlignmentFlag.AlignCenter, str(slot + 1))
            x += w
        p.end()


class GradientPreview(QWidget):
    """A wall preview: one row of random tiles for each layer, bottom to top.

    Each tile takes a block by the weights of its layer. Each row has its
    own fixed random numbers, so a small weight change moves only a few
    tiles. Click or scroll to select a layer.
    """

    layer_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(340, 210)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Preview of the wall. Click a row, or scroll, to go to that layer.")
        self._table: list[dict[int, float]] = []
        self._colors: dict[int, QColor] = {}
        self._layer = 0
        self._seed = 7
        self._bottom = 0.0
        self._row_h = 0.0

    def set_data(self, table: list[dict[int, float]], colors: dict[int, QColor], layer: int) -> None:
        self._table = table
        self._colors = colors
        self._layer = layer
        self.update()

    def reshuffle(self) -> None:
        self._seed += 1
        self.update()

    def _layer_at(self, y: float) -> int | None:
        if not self._table or self._row_h <= 0:
            return None
        i = int((self._bottom - y) // self._row_h)
        return max(0, min(len(self._table) - 1, i))

    def mousePressEvent(self, e) -> None:
        layer = self._layer_at(e.position().y())
        if layer is not None:
            self.layer_clicked.emit(layer)

    def mouseMoveEvent(self, e) -> None:
        if e.buttons() & Qt.MouseButton.LeftButton:
            layer = self._layer_at(e.position().y())
            if layer is not None and layer != self._layer:
                self.layer_clicked.emit(layer)

    def wheelEvent(self, e) -> None:
        if self._table:
            step = 1 if e.angleDelta().y() > 0 else -1
            self.layer_clicked.emit(max(0, min(len(self._table) - 1, self._layer + step)))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QPainterPath()
        bg.addRoundedRect(outer, 10, 10)
        p.fillPath(bg, QColor(theme.FIELD))
        n = len(self._table)
        if n == 0 or not any(self._table):
            p.setPen(QColor(theme.MUTED))
            p.drawText(
                outer.adjusted(16, 0, -16, 0),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Click two or more slot icons to make a gradient. "
                "Click the bottom block first and the top block last.",
            )
            p.end()
            return

        area = outer.adjusted(46, 10, -12, -10)
        row_h = min(24.0, area.height() / n)
        tile_w = max(row_h, 7.0)
        cols = max(1, int(area.width() // tile_w))
        x0 = area.left() + (area.width() - cols * tile_w) / 2
        bottom = area.bottom()
        self._bottom, self._row_h = bottom, row_h
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, weights in enumerate(self._table):
            y = bottom - (i + 1) * row_h
            items = list(weights.items())
            rng = random.Random(self._seed * 7919 + i)
            for c in range(cols):
                u, jitter = rng.random(), rng.random()
                if not items:
                    continue
                acc, slot = 0.0, items[-1][0]
                for sl, w in items:
                    acc += w
                    if u < acc:
                        slot = sl
                        break
                color = self._colors.get(slot, QColor("#777777")).lighter(int(88 + 24 * jitter))
                p.fillRect(QRectF(x0 + c * tile_w, y, tile_w + 0.6, row_h + 0.6), color)
        if row_h >= 8:  # block edges
            p.setPen(QPen(QColor(0, 0, 0, 55), 1))
            for i in range(n + 1):
                yy = bottom - i * row_h
                p.drawLine(QPointF(x0, yy), QPointF(x0 + cols * tile_w, yy))
            for c in range(cols + 1):
                xx = x0 + c * tile_w
                p.drawLine(QPointF(xx, bottom - n * row_h), QPointF(xx, bottom))

        # Current layer: outline and arrow.
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cy = bottom - (self._layer + 0.5) * row_h
        cur = QRectF(x0 - 1, bottom - (self._layer + 1) * row_h - 1, cols * tile_w + 2, row_h + 2)
        p.setPen(QPen(QColor(255, 255, 255), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(cur)
        a = 6.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawPolygon(QPolygonF([QPointF(x0 - 5, cy), QPointF(x0 - 5 - a, cy - a), QPointF(x0 - 5 - a, cy + a)]))

        # Layer numbers on the left.
        font = QFont(p.font())
        font.setPixelSize(11)
        p.setFont(font)
        every = max(1, math.ceil(15 / row_h))
        wanted = [self._layer, n - 1, 0] + [i for i in range(0, n, every)]
        placed: list[int] = []
        for i in wanted:
            if i in placed or any(abs(i - j) * row_h < 13 for j in placed):
                continue
            placed.append(i)
        for i in placed:
            yy = bottom - (i + 0.5) * row_h
            p.setPen(QColor(theme.TEXT) if i == self._layer else QColor(theme.MUTED))
            p.drawText(QRectF(outer.left() + 4, yy - 8, 26, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(i + 1))
        p.end()
