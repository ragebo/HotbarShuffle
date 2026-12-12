"""Settings, manual calibration and block-library dialogs."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from hotbarshuffle.config import Settings
from hotbarshuffle.keys import HOTKEY_CHOICES, parse_slot_keys, vk_from_name
from hotbarshuffle.library import Library
from hotbarshuffle.ui import theme
from hotbarshuffle.ui.widgets import array_pixmap, to_pixmap
from hotbarshuffle.vision import Frame, HotbarGeometry, geometry_from_outline


def _spin(lo: int, hi: int, value: int, suffix: str = " ms", step: int = 5) -> QSpinBox:
    s = QSpinBox()
    s.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    s.setToolTip("Type a value, or use the mouse wheel")
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setValue(value)
    s.setSuffix(suffix)
    return s


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("hint")
    label.setWordWrap(True)
    return label


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(880)
        s = settings

        # Switching
        self.trigger = QComboBox()
        self.trigger.addItem("Right-click press (recommended)", "press")
        self.trigger.addItem("Right-click release", "release")
        self.trigger.setCurrentIndex(0 if s.trigger != "release" else 1)
        self.delay = _spin(0, 500, s.switch_delay_ms)
        self.repeat = QCheckBox("Switch again while you hold the button")
        self.repeat.setChecked(s.repeat_while_held)
        self.interval = _spin(50, 2000, s.repeat_interval_ms, step=10)
        self.avoid = QCheckBox("Never pick the same block twice in a row (mix mode)")
        self.avoid.setChecked(s.avoid_repeats)
        self.only_pool = QCheckBox("Switch only when the held block is in the mix")
        self.only_pool.setChecked(s.only_when_pool_selected)
        self.skip_empty = QCheckBox("Skip slots that look empty")
        self.skip_empty.setChecked(s.skip_empty_slots)

        g1 = QGroupBox("Switching")
        f1 = QFormLayout(g1)
        f1.addRow("Trigger", self.trigger)
        f1.addRow("Delay after click", self.delay)
        f1.addRow(self.repeat)
        f1.addRow("Repeat interval", self.interval)
        f1.addRow(self.avoid)
        f1.addRow(self.only_pool)
        f1.addRow(self.skip_empty)
        f1.addRow(_hint("The delay lets the game place the current block before the switch."))

        # Keys
        self.hotkey = QComboBox()
        self.hotkey.setEditable(True)
        self.hotkey.addItems(HOTKEY_CHOICES)
        self.hotkey.setCurrentText(s.toggle_hotkey)
        self.slot_keys = QLineEdit(s.slot_keys)
        self.slot_keys.setPlaceholderText("123456789")
        self.hold = _spin(5, 200, s.key_hold_ms)
        self.layer_up = QComboBox()
        self.layer_up.setEditable(True)
        self.layer_up.addItems(HOTKEY_CHOICES)
        self.layer_up.setCurrentText(s.layer_up_key)
        self.layer_down = QComboBox()
        self.layer_down.setEditable(True)
        self.layer_down.addItems(HOTKEY_CHOICES)
        self.layer_down.setCurrentText(s.layer_down_key)
        self.reroll = QCheckBox("Pick a new block at once when the layer changes")
        self.reroll.setChecked(s.reroll_on_layer_change)

        g2 = QGroupBox("Keys")
        f2 = QFormLayout(g2)
        f2.addRow("On/off hotkey", self.hotkey)
        f2.addRow("Hotbar keys", self.slot_keys)
        f2.addRow("Key hold time", self.hold)
        f2.addRow("Next layer (gradient)", self.layer_up)
        f2.addRow("Previous layer (gradient)", self.layer_down)
        f2.addRow(self.reroll)
        f2.addRow(_hint("Hotbar keys must match your Minecraft key bindings: 9 characters, or 9 names separated by commas."))

        # Safety and overlay
        self.focus = QCheckBox("Only when Minecraft is the active window")
        self.focus.setChecked(s.require_game_focus)
        self.cursor = QCheckBox("Pause while the mouse cursor is visible (menus)")
        self.cursor.setChecked(s.pause_when_cursor_visible)
        self.overlay = QCheckBox("Show the in-game overlay")
        self.overlay.setChecked(s.show_overlay)
        self.percent = QCheckBox("Show percentages on the overlay")
        self.percent.setChecked(s.overlay_show_percent)
        self.auto_read = QCheckBox("Read the hotbar icons automatically while you play")
        self.auto_read.setChecked(s.auto_read_icons)
        self.title = QLineEdit(s.window_title)

        g3 = QGroupBox("Safety and overlay")
        f3 = QFormLayout(g3)
        f3.addRow(self.focus)
        f3.addRow(self.cursor)
        f3.addRow(self.overlay)
        f3.addRow(self.percent)
        f3.addRow(self.auto_read)
        f3.addRow("Game window title", self.title)
        f3.addRow(_hint("If the app stays paused in game, clear the cursor option."))

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.addWidget(g1, 0, 0, 2, 1)
        grid.addWidget(g2, 0, 1)
        grid.addWidget(g3, 1, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(grid)
        lay.addWidget(buttons)

    def _accept(self) -> None:
        hotkeys = {
            "on/off hotkey": vk_from_name(self.hotkey.currentText()),
            "next layer key": vk_from_name(self.layer_up.currentText()),
            "previous layer key": vk_from_name(self.layer_down.currentText()),
        }
        for label, vk in hotkeys.items():
            if vk is None:
                QMessageBox.warning(self, "Settings", f"The {label} is not a known key.")
                return
        if len(set(hotkeys.values())) != len(hotkeys):
            QMessageBox.warning(self, "Settings", "The on/off key and the two layer keys must be different keys.")
            return
        slot_vks = parse_slot_keys(self.slot_keys.text())
        if slot_vks is None:
            QMessageBox.warning(self, "Settings", "Give exactly 9 hotbar keys, for example 123456789.")
            return
        if set(slot_vks) & set(hotkeys.values()):
            QMessageBox.warning(self, "Settings", "A hotbar key cannot also be the on/off key or a layer key.")
            return
        self.accept()

    def apply_to(self, s: Settings) -> None:
        s.trigger = self.trigger.currentData()
        s.switch_delay_ms = self.delay.value()
        s.repeat_while_held = self.repeat.isChecked()
        s.repeat_interval_ms = self.interval.value()
        s.avoid_repeats = self.avoid.isChecked()
        s.only_when_pool_selected = self.only_pool.isChecked()
        s.skip_empty_slots = self.skip_empty.isChecked()
        s.toggle_hotkey = self.hotkey.currentText().strip().upper()
        s.slot_keys = self.slot_keys.text().strip()
        s.key_hold_ms = self.hold.value()
        s.layer_up_key = self.layer_up.currentText().strip().upper()
        s.layer_down_key = self.layer_down.currentText().strip().upper()
        s.reroll_on_layer_change = self.reroll.isChecked()
        s.require_game_focus = self.focus.isChecked()
        s.pause_when_cursor_visible = self.cursor.isChecked()
        s.show_overlay = self.overlay.isChecked()
        s.overlay_show_percent = self.percent.isChecked()
        s.auto_read_icons = self.auto_read.isChecked()
        s.window_title = self.title.text().strip() or "Minecraft"


class _DragView(QWidget):
    """Shows a screenshot. The user drags a box around the hotbar."""

    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pixmap = pixmap
        self.setFixedSize(pixmap.size())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.start: QPointF | None = None
        self.end: QPointF | None = None
        self.on_change = lambda: None

    def box(self) -> QRectF | None:
        if self.start is None or self.end is None:
            return None
        r = QRectF(self.start, self.end).normalized()
        return r if r.width() > 20 and r.height() > 4 else None

    def mousePressEvent(self, e) -> None:
        self.start = self.end = e.position()
        self.update()

    def mouseMoveEvent(self, e) -> None:
        if self.start is not None:
            self.end = e.position()
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        self.end = e.position()
        self.update()
        self.on_change()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pixmap)
        r = self.box()
        if r is not None:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.drawRect(r)
            unit = r.width() / 182.0
            p.setPen(QPen(QColor(255, 255, 255, 200), 1, Qt.PenStyle.DashLine))
            cy = r.center().y()
            for i in range(9):
                cx = r.left() + 11 * unit + i * 20 * unit
                p.drawRect(QRectF(cx - 10 * unit, cy - 10 * unit, 20 * unit, 20 * unit))
        p.end()


class CalibrateDialog(QDialog):
    """Manual fallback: the user draws a box around the hotbar."""

    def __init__(self, frame: Frame, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Mark the hotbar")
        self.frame = frame
        h, w = frame.height, frame.width
        self.top = int(h * 0.6)
        crop = frame.pixels[self.top :]
        self.scale = min(1.0, 1100.0 / w)
        pix = array_pixmap(crop).scaled(
            round(w * self.scale),
            round((h - self.top) * self.scale),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.view = _DragView(pix)
        self.view.on_change = self._changed

        info = QLabel(
            "Drag a box around the whole hotbar: from the outer left edge of slot 1 "
            "to the outer right edge of slot 9. The dashed squares must sit on the slots."
        )
        info.setWordWrap(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addWidget(info)
        lay.addWidget(self.view, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.buttons)

    def _changed(self) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.view.box() is not None)

    def geometry_result(self) -> HotbarGeometry | None:
        r = self.view.box()
        if r is None:
            return None
        s = self.scale
        return geometry_from_outline(
            r.left() / s,
            r.top() / s + self.top,
            r.right() / s,
            r.bottom() / s + self.top,
            self.frame.width,
            self.frame.height,
        )


class LibraryDialog(QDialog):
    """List, rename and delete the learned block names."""

    def __init__(self, library: Library, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.library = library
        self.setWindowTitle("Block library")
        self.setMinimumSize(420, 460)
        self.list = QListWidget()
        self.list.setIconSize(QSize(32, 32))
        self.list.itemDoubleClicked.connect(lambda _i: self._rename())

        rename = QPushButton("Rename")
        rename.clicked.connect(self._rename)
        delete = QPushButton("Delete")
        delete.clicked.connect(self._delete)
        close = QPushButton("Close")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addWidget(rename)
        row.addWidget(delete)
        row.addStretch(1)
        row.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addWidget(_hint("The app learns a block when you type its name under a slot icon."))
        lay.addWidget(self.list, 1)
        lay.addLayout(row)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        for name in self.library.names():
            samples = self.library.samples(name)
            item = QListWidgetItem(f"{name}   ({len(samples)} sample{'s' if len(samples) != 1 else ''})")
            item.setData(Qt.ItemDataRole.UserRole, name)
            if samples:
                item.setIcon(QIcon(to_pixmap(samples[0], 32, smooth=False)))
            self.list.addItem(item)
        if not self.library.names():
            item = QListWidgetItem("No blocks yet")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def _selected(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _rename(self) -> None:
        name = self._selected()
        if not name:
            return
        new, ok = QInputDialog.getText(self, "Rename block", "New name:", text=name)
        if ok and new.strip():
            self.library.rename(name, new.strip())
            self._fill()

    def _delete(self) -> None:
        name = self._selected()
        if name:
            self.library.remove_name(name)
            self._fill()
