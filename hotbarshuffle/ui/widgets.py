"""Custom widgets: the slot card and the mix bar."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPixmap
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
        self.icon.setToolTip("Click to add this block to the mix, or to take it out")
        self.icon.setText("?")
        self.icon.clicked.connect(lambda: self.use.toggle())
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

    # -- events -----------------------------------------------------------------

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
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Put blocks in the mix to see the texture ratio")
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
