"""The main window: hotbar mixer, controls and status."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from hotbarshuffle import APP_NAME, __version__, winapi
from hotbarshuffle.config import Config, save_config
from hotbarshuffle.engine import Engine, WindowsGameEnv
from hotbarshuffle.game import GameWindow
from hotbarshuffle.gradient import CURVE_LABELS, CURVES, MAX_LAYERS, MIN_LAYERS
from hotbarshuffle.keys import parse_slot_keys
from hotbarshuffle.library import Library
from hotbarshuffle.randomizer import shares
from hotbarshuffle.ui import theme
from hotbarshuffle.ui.dialogs import CalibrateDialog, LibraryDialog, SettingsDialog
from hotbarshuffle.ui.overlay import Overlay
from hotbarshuffle.ui.widgets import GradientPreview, MixBar, SlotCard, repolish, to_pixmap
from hotbarshuffle.ui.workers import GameJob
from hotbarshuffle.vision import (
    Frame,
    HotbarGeometry,
    SelectionReader,
    dominant_color,
    fingerprint_distance,
    icon_fingerprint,
    icon_thumbnail,
    looks_empty,
)

SLOT_COUNT = 9


class EngineBridge(QObject):
    """Moves engine callbacks (engine thread) to the UI thread."""

    enabled = Signal(bool)
    switched = Signal(int)
    current = Signal(int)
    status = Signal(str)
    layer = Signal(int, bool)


def _chip(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("chip")
    return label


def _set_chip(label: QLabel, text: str, state: str) -> None:
    label.setText(text)
    if label.property("state") != state:
        label.setProperty("state", state)
        repolish(label)


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config, library: Library, start_hooks: bool = True) -> None:
        super().__init__()
        self.cfg = cfg
        self.library = library
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.setWindowIcon(theme.app_icon())

        self.game = GameWindow(cfg.settings.window_title)
        self.geometry: HotbarGeometry | None = None
        self.reader: SelectionReader | None = None
        self._load_hotbar()

        self.env = WindowsGameEnv(cfg.settings)
        self.engine = Engine(cfg.settings, self.env)
        self.bridge = EngineBridge()
        self.engine.on_enabled = self.bridge.enabled.emit
        self.engine.on_switch = self.bridge.switched.emit
        self.engine.on_current = self.bridge.current.emit
        self.engine.on_status = self.bridge.status.emit
        self.engine.on_layer = self.bridge.layer.emit
        self.bridge.enabled.connect(self._on_engine_enabled)
        self.bridge.switched.connect(self._on_engine_switched)
        self.bridge.current.connect(self._set_current_card)
        self.bridge.status.connect(self._on_engine_status)
        self.bridge.layer.connect(self._on_engine_layer)

        self.overlay = Overlay()
        self.overlay.set_show_percent(cfg.settings.overlay_show_percent)
        self.job: GameJob | None = None
        self.hook_error: str | None = None
        self.switch_count = 0

        self.slot_fp: list = [None] * SLOT_COUNT
        self.slot_empty = [False] * SLOT_COUNT
        self.slot_color: list[QColor | None] = [None] * SLOT_COUNT
        self.slot_name = [""] * SLOT_COUNT
        self._game_rect: tuple[int, int, int, int] | None = None
        self._game_fg = False

        self._build_ui()
        for i, card in enumerate(self.cards):
            card.set_state(cfg.slots[i].enabled, cfg.slots[i].weight)
        self._update_key_labels()
        self._update_layer_keys_hint()
        self._update_toggle(False)
        self._load_gradient_controls()
        self.engine.set_gradient(None, layer=cfg.gradient.layer)
        self._set_mode(cfg.mode)

        if self.geometry is not None:
            self.env.set_hotbar(self.geometry, self.reader)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self._save)
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(250)
        self._poll_timer.timeout.connect(self._poll_game)
        self._poll_timer.start()
        self._icon_timer = QTimer(self)
        self._icon_timer.setInterval(1200)
        self._icon_timer.timeout.connect(self._auto_read)
        self._icon_timer.start()

        self.hook_error = self.engine.start(hooks=start_hooks)
        self._poll_game()

    # -- layout -------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 12)
        root.setSpacing(12)

        # Header
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(44, 44))
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel("Random hotbar switching for texture building in Minecraft Bedrock")
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        self.toggle_btn = QPushButton()
        self.toggle_btn.setObjectName("toggle")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._toggle_clicked)
        modes = QHBoxLayout()
        modes.setSpacing(0)
        self.mode_mix = QPushButton("Mix")
        self.mode_grad = QPushButton("Gradient")
        self.mode_group = QButtonGroup(self)
        for b, pos, mode, tip in (
            (self.mode_mix, "left", "mix", "Mix: each block has a fixed weight."),
            (self.mode_grad, "right", "gradient", "Gradient: the weights change from layer to layer."),
        ):
            b.setObjectName("seg")
            b.setProperty("pos", pos)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.clicked.connect(lambda _checked=False, m=mode: self._set_mode(m))
            self.mode_group.addButton(b)
            modes.addWidget(b)
        header.addWidget(logo)
        header.addSpacing(6)
        header.addLayout(titles)
        header.addStretch(1)
        header.addLayout(modes)
        header.addSpacing(16)
        header.addWidget(self.toggle_btn)
        root.addLayout(header)

        # Status chips and actions
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.chip_game = _chip()
        self.chip_hotbar = _chip()
        self.chip_hand = _chip()
        for c in (self.chip_game, self.chip_hotbar, self.chip_hand):
            bar.addWidget(c)
        bar.addStretch(1)
        self.detect_btn = QPushButton("Detect hotbar")
        self.detect_btn.setObjectName("primary")
        self.detect_btn.setToolTip("Switches to Minecraft and presses 1, 9, 5 and 1 to find your hotbar")
        self.detect_btn.clicked.connect(self.start_detect)
        self.read_btn = QPushButton("Read icons")
        self.read_btn.setToolTip("Switches to Minecraft and reads the blocks in your hotbar")
        self.read_btn.clicked.connect(self.start_read_icons)
        self.settings_btn = QPushButton("Settings")
        self.settings_btn.clicked.connect(self.open_settings)
        more = QToolButton()
        more.setText("More")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setStyleSheet(
            f"QToolButton {{ background: {theme.CARD_HI}; border: 1px solid {theme.BORDER};"
            " border-radius: 8px; padding: 7px 12px; }"
            "QToolButton::menu-indicator { image: none; width: 0; }"
        )
        menu = QMenu(more)
        act_manual = QAction("Mark the hotbar by hand...", self)
        act_manual.triggered.connect(self.start_manual_calibration)
        act_library = QAction("Block library...", self)
        act_library.triggered.connect(self.open_library)
        act_about = QAction("About", self)
        act_about.triggered.connect(self.show_about)
        menu.addAction(act_manual)
        menu.addAction(act_library)
        menu.addSeparator()
        menu.addAction(act_about)
        more.setMenu(menu)
        self.more_btn = more
        for b in (self.detect_btn, self.read_btn, self.settings_btn, more):
            bar.addWidget(b)
        root.addLayout(bar)

        self.notice = QLabel()
        self.notice.setObjectName("notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        root.addWidget(self.notice)

        # Hotbar mixer
        panel = QFrame()
        panel.setObjectName("panel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 12, 14, 14)
        pl.setSpacing(10)
        ph = QHBoxLayout()
        sec = QLabel("Hotbar")
        sec.setObjectName("sectionTitle")
        self.hotbar_hint = QLabel("")
        self.hotbar_hint.setObjectName("hint")
        ph.addWidget(sec)
        ph.addSpacing(10)
        ph.addWidget(self.hotbar_hint)
        ph.addStretch(1)
        pl.addLayout(ph)
        cards_row = QHBoxLayout()
        cards_row.setSpacing(8)
        self.cards: list[SlotCard] = []
        for i in range(SLOT_COUNT):
            card = SlotCard(i)
            card.changed.connect(self._on_card_changed)
            card.name_edited.connect(self._on_name_edited)
            card.icon_clicked.connect(self._on_gradient_icon)
            self.cards.append(card)
            cards_row.addWidget(card)
        pl.addLayout(cards_row)
        root.addWidget(panel)

        # Mix summary
        mix = QFrame()
        mix.setObjectName("panel")
        ml = QVBoxLayout(mix)
        ml.setContentsMargins(14, 12, 14, 14)
        ml.setSpacing(10)
        mh = QHBoxLayout()
        mtitle = QLabel("Texture mix")
        mtitle.setObjectName("sectionTitle")
        self.stats = QLabel("")
        self.stats.setObjectName("hint")
        mh.addWidget(mtitle)
        mh.addSpacing(10)
        mh.addWidget(self.stats)
        mh.addStretch(1)
        for text, slot in (
            ("Equal weights", self._equal_weights),
            ("Add all blocks", self._add_all),
            ("Clear mix", self._clear_mix),
        ):
            b = QPushButton(text)
            b.setObjectName("flat")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            mh.addWidget(b)
        ml.addLayout(mh)
        self.mixbar = MixBar()
        ml.addWidget(self.mixbar)
        self.mix_panel = mix
        root.addWidget(mix)
        self.grad_panel = self._build_gradient_panel()
        root.addWidget(self.grad_panel)
        root.addStretch(1)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")
        self.setMinimumWidth(1010)

    def _build_gradient_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        gl = QVBoxLayout(panel)
        gl.setContentsMargins(14, 12, 14, 14)
        gl.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("Gradient")
        title.setObjectName("sectionTitle")
        self.grad_stats = QLabel("")
        self.grad_stats.setObjectName("hint")
        head.addWidget(title)
        head.addSpacing(10)
        head.addWidget(self.grad_stats)
        head.addStretch(1)
        for text, slot, tip in (
            ("Reverse", self._reverse_gradient, "Swap the start and the end (for a build from the top down)"),
            ("New preview", lambda: self.preview.reshuffle(), "Show a different random pattern in the preview"),
            ("Clear gradient", self._clear_gradient, "Remove all blocks from the gradient"),
        ):
            b = QPushButton(text)
            b.setObjectName("flat")
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            head.addWidget(b)
        gl.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)

        # Left column: current layer and gradient shape.
        left = QVBoxLayout()
        left.setSpacing(8)
        cur_title = QLabel("Current layer")
        cur_title.setObjectName("hint")
        left.addWidget(cur_title)
        stepper = QHBoxLayout()
        stepper.setSpacing(10)
        self.layer_down_btn = QPushButton("\u2212")
        self.layer_down_btn.setObjectName("step")
        self.layer_down_btn.setToolTip("One layer down")
        self.layer_down_btn.clicked.connect(lambda: self._go_layer(self.engine.layer - 1))
        self.layer_up_btn = QPushButton("+")
        self.layer_up_btn.setObjectName("step")
        self.layer_up_btn.setToolTip("One layer up")
        self.layer_up_btn.clicked.connect(lambda: self._go_layer(self.engine.layer + 1))
        self.layer_value = QLabel("1")
        self.layer_value.setObjectName("layerValue")
        self.layer_value.setMinimumWidth(44)
        self.layer_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.layer_of = QLabel("of 12")
        self.layer_of.setObjectName("layerOf")
        stepper.addWidget(self.layer_down_btn)
        stepper.addWidget(self.layer_value)
        stepper.addWidget(self.layer_of)
        stepper.addWidget(self.layer_up_btn)
        stepper.addStretch(1)
        left.addLayout(stepper)
        reset = QPushButton("Back to layer 1")
        reset.setObjectName("flat")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(lambda: self._go_layer(0))
        self.layer_keys_hint = QLabel("")
        self.layer_keys_hint.setObjectName("hint")
        self.layer_keys_hint.setWordWrap(True)
        row = QHBoxLayout()
        row.addWidget(reset)
        row.addStretch(1)
        left.addLayout(row)
        left.addWidget(self.layer_keys_hint)
        left.addSpacing(6)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(MIN_LAYERS, MAX_LAYERS)
        self.height_spin.setSuffix(" layers")
        self.height_spin.setToolTip(
            "How tall the gradient is, from the start block to the end block.\nType a number or use the mouse wheel."
        )
        self.height_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.height_spin.valueChanged.connect(self._on_height_changed)
        self.curve_combo = QComboBox()
        for key in CURVES:
            self.curve_combo.addItem(CURVE_LABELS[key], key)
        self.curve_combo.setToolTip(
            "Linear: the same change at each layer. Smooth: slow at the ends, fast in the middle. "
            "Slow start or slow end: the start block or the end block stays longer."
        )
        self.curve_combo.currentIndexChanged.connect(self._on_curve_changed)
        blend_row = QHBoxLayout()
        self.blend_slider = QSlider(Qt.Orientation.Horizontal)
        self.blend_slider.setRange(0, 100)
        self.blend_slider.setToolTip(
            "0%: the first layer is all start block and the last layer is all end block. "
            "More blend lets each block reach further into the next blocks."
        )
        self.blend_slider.valueChanged.connect(self._on_blend_changed)
        self.blend_label = QLabel("0%")
        self.blend_label.setMinimumWidth(36)
        blend_row.addWidget(self.blend_slider, 1)
        blend_row.addWidget(self.blend_label)
        form.addRow("Height", self.height_spin)
        form.addRow("Curve", self.curve_combo)
        form.addRow("Blend", blend_row)
        left.addLayout(form)
        left.addStretch(1)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(290)
        body.addWidget(left_box)

        # Right column: wall preview and the share of each block at this layer.
        right = QVBoxLayout()
        right.setSpacing(8)
        self.preview = GradientPreview()
        self.preview.layer_clicked.connect(self._go_layer)
        right.addWidget(self.preview, 1)
        this_layer = QLabel("Blocks at the current layer")
        this_layer.setObjectName("hint")
        right.addWidget(this_layer)
        self.layer_bar = MixBar()
        self.layer_bar.empty_text = "Pick two or more blocks to see the share at this layer"
        right.addWidget(self.layer_bar)
        body.addLayout(right, 1)
        gl.addLayout(body)
        return panel

    # -- saved hotbar calibration -------------------------------------------------

    def _load_hotbar(self) -> None:
        data = self.cfg.hotbar or {}
        try:
            self.geometry = HotbarGeometry.from_dict(data["geometry"])
        except (KeyError, TypeError, ValueError):
            self.geometry = None
            return
        try:
            self.reader = SelectionReader.from_dict(data["reader"]) if data.get("reader") else None
        except (KeyError, TypeError, ValueError):
            self.reader = None

    def _set_hotbar(self, geometry: HotbarGeometry, reader: SelectionReader | None, method: str) -> None:
        self.geometry = geometry
        self.reader = reader
        self.cfg.hotbar = {
            "geometry": geometry.to_dict(),
            "reader": reader.to_dict() if reader else None,
            "method": method,
        }
        self.env.set_hotbar(geometry, reader)
        self.slot_fp = [None] * SLOT_COUNT
        self._save()

    def _valid_geometry(self) -> HotbarGeometry | None:
        g = self.geometry
        rect = self._game_rect
        if g is None or rect is None or not g.fits(rect[2], rect[3]):
            return None
        return g

    # -- polling --------------------------------------------------------------------

    def _poll_game(self) -> None:
        s = self.cfg.settings
        self.game.title = s.window_title
        found = self.game.refresh()
        rect = self.game.client_rect() if found else None
        fg = bool(rect) and self.game.is_foreground()
        self._game_rect, self._game_fg = rect, fg

        if not winapi.IS_WINDOWS:
            _set_chip(self.chip_game, "Minecraft: needs Windows", "warn")
        elif rect is None:
            _set_chip(self.chip_game, "Minecraft: not running", "warn")
        else:
            _set_chip(self.chip_game, f"Minecraft: {rect[2]} x {rect[3]}", "ok")

        if self.geometry is None:
            _set_chip(self.chip_hotbar, "Hotbar: not detected", "warn")
        elif rect is not None and not self.geometry.fits(rect[2], rect[3]):
            _set_chip(self.chip_hotbar, "Hotbar: window resized", "warn")
        else:
            scale = self.geometry.pitch / 20.0
            how = "" if self.reader else ", marked by hand"
            _set_chip(self.chip_hotbar, f"Hotbar: ready (GUI x{scale:.1f}{how})", "ok")

        cur = self.engine.current
        _set_chip(self.chip_hand, f"In hand: slot {cur + 1}" if cur is not None else "In hand: unknown", "")

        self._update_notice(rect)

        g = self._valid_geometry()
        self.overlay.set_hotbar(g)
        busy = self.job is not None
        show = bool(s.show_overlay and rect and (fg or busy) and self.overlay.wants_visible())
        if show:
            self.overlay.place(rect)
            if not self.overlay.isVisible():
                self.overlay.show()
        elif self.overlay.isVisible():
            self.overlay.hide()

    def _update_notice(self, rect) -> None:
        text = ""
        if self.hook_error:
            text = f"The mouse and keyboard hooks did not start. {self.hook_error}"
        elif self.geometry is None:
            text = (
                "Step 1: Start Minecraft and load a world. Step 2: Click \"Detect hotbar\". "
                "The app switches to the game and presses 1, 9, 5 and 1 once to find your hotbar."
            )
        elif rect is not None and not self.geometry.fits(rect[2], rect[3]):
            text = "The game window has a new size. Click \"Detect hotbar\" again."
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def _auto_read(self) -> None:
        s = self.cfg.settings
        if not s.auto_read_icons or self.job is not None or not self._game_fg:
            return
        g = self._valid_geometry()
        if g is None:
            return
        if s.pause_when_cursor_visible and winapi.cursor_visible():
            return
        frame = self.game.grab(g.capture_box())
        if frame is not None:
            self.apply_frame(frame, g)

    # -- screen data -> cards --------------------------------------------------------

    def apply_frame(self, frame: Frame, g: HotbarGeometry, force: bool = False) -> None:
        changed = False
        for i, card in enumerate(self.cards):
            fp = icon_fingerprint(frame, g, i)
            if fp is None:
                continue
            prev = self.slot_fp[i]
            if not force and prev is not None and fingerprint_distance(fp, prev) < 4.0:
                continue
            changed = True
            self.slot_fp[i] = fp
            empty = looks_empty(fp)
            self.slot_empty[i] = empty
            self.slot_color[i] = None if empty else QColor(*dominant_color(fp))
            thumb = icon_thumbnail(frame, g, i)
            card.set_icon(None if empty or thumb is None else to_pixmap(thumb, 58), empty)
            match = None if empty else self.library.match(fp)
            self.slot_name[i] = match[0] if match else ""
            card.set_name(self.slot_name[i])
        if self.reader is not None:
            slot, _margin = self.reader.read(frame, g)
            if slot is not None:
                self.engine.set_current(slot)
                self._set_current_card(slot)
        if changed:
            self.engine.set_empty({i for i in range(SLOT_COUNT) if self.slot_empty[i]})
            self._refresh_mix()

    def _color(self, i: int) -> QColor:
        return self.slot_color[i] or QColor(theme.FALLBACK_COLORS[i])

    def _refresh_mix(self) -> None:
        if self.cfg.mode == "gradient":
            self._refresh_gradient()
            return
        s = self.cfg.settings
        weights = self.cfg.weights()
        self.engine.set_pool(weights)
        self.overlay.set_gradient(None, 0, [])
        usable = {i: w for i, w in weights.items() if not (s.skip_empty_slots and self.slot_empty[i])}
        sh = shares(usable, s.avoid_repeats)
        colors = {i: self._color(i) for i in sh}
        for i, card in enumerate(self.cards):
            if i in sh:
                card.set_share(sh[i])
            elif self.cfg.slots[i].enabled and self.slot_empty[i] and s.skip_empty_slots:
                card.set_share(None, "empty")
            else:
                card.set_share(None, "off")
        self.mixbar.set_segments([(i, sh[i], colors[i], self.slot_name[i]) for i in sorted(sh)])
        self.overlay.set_mix(sh, colors)
        n = len(sh)
        self.stats.setText(
            f"{n} block{'s' if n != 1 else ''} in the mix · {self.switch_count} switches this session"
        )

    # -- gradient mode ----------------------------------------------------------------

    def _set_mode(self, mode: str) -> None:
        mode = "gradient" if mode == "gradient" else "mix"
        changed = mode != self.cfg.mode
        self.cfg.mode = mode
        gradient = mode == "gradient"
        self.mode_mix.setChecked(not gradient)
        self.mode_grad.setChecked(gradient)
        self.mix_panel.setVisible(not gradient)
        self.grad_panel.setVisible(gradient)
        for i, card in enumerate(self.cards):
            card.set_mode(gradient)
            if not gradient:
                card.set_state(self.cfg.slots[i].enabled, self.cfg.slots[i].weight)
        self.hotbar_hint.setText(
            "Click the blocks from the bottom of the build to the top. The faders show the share at the current layer."
            if gradient
            else "Click an icon to put the block in the mix. Move a fader to make a block more common."
        )
        if gradient:
            self.engine.set_gradient(self.cfg.gradient.plan(), layer=self.cfg.gradient.layer)
        else:
            self.engine.set_gradient(None)
        self._refresh_mix()
        if changed:
            self._save_later()
            self.statusBar().showMessage("Gradient mode" if gradient else "Mix mode", 3000)
            if not self.isMaximized():
                QTimer.singleShot(0, lambda: self.resize(self.width(), self.sizeHint().height()))

    def _load_gradient_controls(self) -> None:
        g = self.cfg.gradient
        for w in (self.height_spin, self.curve_combo, self.blend_slider):
            w.blockSignals(True)
        self.height_spin.setValue(g.layers)
        self.curve_combo.setCurrentIndex(max(0, self.curve_combo.findData(g.curve)))
        self.blend_slider.setValue(g.blend)
        self.blend_label.setText(f"{g.blend}%")
        for w in (self.height_spin, self.curve_combo, self.blend_slider):
            w.blockSignals(False)

    def _refresh_gradient(self) -> None:
        s = self.cfg.settings
        g = self.cfg.gradient
        plan = g.plan()
        self.engine.set_gradient(plan)
        layer = self.engine.layer
        g.layer = layer
        empty = {i for i in range(SLOT_COUNT) if self.slot_empty[i]} if s.skip_empty_slots else set()
        weights = plan.weights(layer, exclude=empty)
        table = plan.table(exclude=empty)
        stops = list(dict.fromkeys(g.stops))
        colors = {i: self._color(i) for i in stops}
        for i, card in enumerate(self.cards):
            if i not in stops:
                card.set_gradient_state("", None)
                continue
            k = stops.index(i)
            if k == 0:
                role = "START"
            elif k == len(stops) - 1:
                role = "END"
            else:
                role = f"STOP {k + 1}"
            card.set_gradient_state(role, weights.get(i, 0.0))
            if i in empty:
                card.set_share(None, "empty")
        self.preview.set_data(table, colors, layer)
        self.layer_bar.set_segments([(i, weights[i], colors[i], self.slot_name[i]) for i in stops if i in weights])
        self.layer_value.setText(str(layer + 1))
        self.layer_of.setText(f"of {g.layers}")
        self.layer_down_btn.setEnabled(layer > 0)
        self.layer_up_btn.setEnabled(layer < g.layers - 1)
        self.overlay.set_mix(weights, colors)
        self.overlay.set_gradient(layer, g.layers, self._layer_colors(table, colors))
        n = len(stops)
        if n < 2:
            text = "Click at least two slot icons: the start block first, then the end block"
        else:
            text = f"{n} blocks in the gradient · {self.switch_count} switches this session"
        self.grad_stats.setText(text)

    @staticmethod
    def _layer_colors(table: list[dict[int, float]], colors: dict[int, QColor]) -> list[QColor]:
        """The average color of each layer, for the overlay meter."""
        out = []
        for weights in table:
            r = g = b = 0.0
            for slot, w in weights.items():
                c = colors.get(slot, QColor("#777777"))
                r, g, b = r + w * c.red(), g + w * c.green(), b + w * c.blue()
            out.append(QColor(int(r), int(g), int(b)) if weights else QColor(40, 40, 40))
        return out

    def _on_gradient_icon(self, i: int) -> None:
        stops = self.cfg.gradient.stops
        if i in stops:
            stops.remove(i)
        elif self.slot_empty[i]:
            self.statusBar().showMessage(f"Slot {i + 1} is empty. Put a block in it first.", 5000)
            return
        else:
            stops.append(i)
        self._refresh_mix()
        self._save_later()

    def _reverse_gradient(self) -> None:
        self.cfg.gradient.stops.reverse()
        self._refresh_mix()
        self._save_later()

    def _clear_gradient(self) -> None:
        self.cfg.gradient.stops.clear()
        self._refresh_mix()
        self._save_later()

    def _on_height_changed(self, value: int) -> None:
        self.cfg.gradient.layers = value
        self._refresh_mix()
        self._save_later()

    def _on_curve_changed(self, _index: int) -> None:
        self.cfg.gradient.curve = self.curve_combo.currentData() or "linear"
        self._refresh_mix()
        self._save_later()

    def _on_blend_changed(self, value: int) -> None:
        self.cfg.gradient.blend = value
        self.blend_label.setText(f"{value}%")
        self._refresh_mix()
        self._save_later()

    def _go_layer(self, layer: int) -> None:
        self.cfg.gradient.layer = self.engine.set_layer(layer)
        self._refresh_mix()
        self._save_later()

    def _on_engine_layer(self, layer: int, moved: bool) -> None:
        g = self.cfg.gradient
        g.layer = layer
        self._refresh_mix()
        self._save_later()
        self.overlay.note_layer(moved)
        if moved:
            msg = f"Layer {layer + 1} of {g.layers}"
        else:
            msg = "This is the top layer" if layer >= g.layers - 1 else "This is the bottom layer"
        self.statusBar().showMessage(msg, 3000)

    def _update_layer_keys_hint(self) -> None:
        s = self.cfg.settings
        self.layer_keys_hint.setText(
            f"In the game, press {s.layer_up_key} to go up one layer and {s.layer_down_key} to go down."
        )

    # -- card events -------------------------------------------------------------------

    def _on_card_changed(self, i: int) -> None:
        card = self.cards[i]
        self.cfg.slots[i].enabled = card.in_mix
        self.cfg.slots[i].weight = card.weight
        self._refresh_mix()
        self._save_later()

    def _on_name_edited(self, i: int, text: str) -> None:
        fp = self.slot_fp[i]
        if fp is None or self.slot_empty[i]:
            self.cards[i].set_name("")
            self.statusBar().showMessage("Read the hotbar icons first. Then type the block name.", 6000)
            return
        self.library.learn(text, fp)
        for j in range(SLOT_COUNT):
            fpj = self.slot_fp[j]
            if fpj is None or self.slot_empty[j]:
                continue
            m = self.library.match(fpj)
            self.slot_name[j] = m[0] if m else ""
            self.cards[j].set_name(self.slot_name[j])
        self._refresh_mix()
        msg = f"Learned the block \"{text}\"." if text else "Forgot the name of this block."
        self.statusBar().showMessage(msg, 5000)

    def _set_current_card(self, slot: int) -> None:
        for i, card in enumerate(self.cards):
            card.set_current(i == slot)

    def _equal_weights(self) -> None:
        for i, card in enumerate(self.cards):
            if card.in_mix:
                card.set_state(True, 10)
                self.cfg.slots[i].weight = 10
        self._refresh_mix()
        self._save_later()

    def _add_all(self) -> None:
        known = any(fp is not None for fp in self.slot_fp)
        for i, card in enumerate(self.cards):
            use = not self.slot_empty[i] if known else True
            card.set_state(use, card.weight)
            self.cfg.slots[i].enabled = use
        self._refresh_mix()
        self._save_later()

    def _clear_mix(self) -> None:
        for i, card in enumerate(self.cards):
            card.set_state(False, card.weight)
            self.cfg.slots[i].enabled = False
        self._refresh_mix()
        self._save_later()

    def _update_key_labels(self) -> None:
        text = self.cfg.settings.slot_keys.strip()
        tokens = [t for t in text.replace(",", " ").split() if t] if ("," in text or " " in text) else list(text)
        valid = parse_slot_keys(text) is not None
        for i, card in enumerate(self.cards):
            label = tokens[i].upper() if valid else ""
            card.set_key_label(f"key {label}" if valid and label != str(i + 1) else "")

    # -- on/off ----------------------------------------------------------------------------

    def _toggle_clicked(self, checked: bool) -> None:
        self.engine.set_enabled(checked)
        self._update_toggle(self.engine.enabled)

    def _update_toggle(self, on: bool) -> None:
        self.toggle_btn.blockSignals(True)
        self.toggle_btn.setChecked(on)
        self.toggle_btn.blockSignals(False)
        key = self.cfg.settings.toggle_hotkey
        self.toggle_btn.setText(f"{'ON' if on else 'OFF'}   ·   {key}")
        self.toggle_btn.setToolTip(f"Turn the randomizer on or off. Hotkey: {key} (works in game).")

    def _on_engine_enabled(self, on: bool) -> None:
        self._update_toggle(on)
        self.overlay.set_enabled(on)
        if on and not self.cfg.weights():
            self.overlay.flash("No blocks are in the mix", 3)
        self.statusBar().showMessage("Randomizer on" if on else "Randomizer off", 3000)
        self._poll_game()

    def _on_engine_switched(self, slot: int) -> None:
        self.switch_count += 1
        self.overlay.pulse(slot)
        self._set_current_card(slot)
        if self.switch_count % 5 == 1:
            self._refresh_mix()

    def _on_engine_status(self, text: str) -> None:
        if text:
            self.statusBar().showMessage(text, 4000)

    # -- jobs that need the game ------------------------------------------------------------

    def _start_job(self, job: GameJob) -> None:
        if self.job is not None:
            return
        self.engine.set_paused(True)
        self.job = job
        job.message.connect(self._on_job_message)
        job.failed.connect(self._on_job_failed)
        job.finished.connect(self._on_job_finished)
        for b in (self.detect_btn, self.read_btn, self.more_btn):
            b.setEnabled(False)
        job.start()
        self._poll_game()

    def start_detect(self) -> None:
        if not winapi.IS_WINDOWS:
            QMessageBox.information(self, APP_NAME, "Hotbar detection needs Windows and Minecraft Bedrock.")
            return
        job = GameJob(self.cfg.settings, "detect", restore_slot=self.engine.current)
        job.detected.connect(self._on_detected)
        self._start_job(job)

    def start_read_icons(self) -> None:
        if self.geometry is None:
            QMessageBox.information(self, APP_NAME, "Detect the hotbar first.")
            return
        job = GameJob(self.cfg.settings, "icons", geometry=self.geometry)
        job.captured.connect(self._on_icons)
        self._start_job(job)

    def start_manual_calibration(self) -> None:
        if not winapi.IS_WINDOWS:
            QMessageBox.information(self, APP_NAME, "This needs Windows and Minecraft Bedrock.")
            return
        job = GameJob(self.cfg.settings, "frame")
        job.captured.connect(self._on_manual_frame)
        self._start_job(job)

    def _on_job_message(self, text: str) -> None:
        self.overlay.set_message(text)
        if text:
            self.statusBar().showMessage(text.replace("\n", ". "))
        self._poll_game()

    def _on_job_failed(self, text: str) -> None:
        self.overlay.flash(text.replace(". ", ".\n", 1), 5)
        self.statusBar().showMessage(text, 10000)

    def _on_job_finished(self) -> None:
        self.job = None
        self.engine.set_paused(False)
        for b in (self.detect_btn, self.read_btn, self.more_btn):
            b.setEnabled(True)
        self._poll_game()

    def _on_detected(self, result: dict) -> None:
        geometry: HotbarGeometry = result["geometry"]
        self._set_hotbar(geometry, result["reader"], "auto")
        self.apply_frame(result["frame"], geometry, force=True)
        self.overlay.flash("Hotbar found", 2)
        self.statusBar().showMessage(f"Hotbar found. GUI scale about {geometry.pitch / 20:.1f}.", 8000)

    def _on_icons(self, frame: Frame) -> None:
        if self.geometry is not None:
            self.apply_frame(frame, self.geometry, force=True)
            self.statusBar().showMessage("Hotbar icons updated.", 4000)

    def _on_manual_frame(self, frame: Frame) -> None:
        self.raise_()
        self.activateWindow()
        dlg = CalibrateDialog(frame, self)
        if dlg.exec() and (geometry := dlg.geometry_result()) is not None:
            self._set_hotbar(geometry, None, "manual")
            self.apply_frame(frame, geometry, force=True)
            self.statusBar().showMessage("Hotbar marked. The app now tracks the held slot from your keys.", 8000)

    # -- dialogs -----------------------------------------------------------------------------

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.cfg.settings, self)
        if dlg.exec():
            dlg.apply_to(self.cfg.settings)
            self.engine.reload_keys()
            self.overlay.set_show_percent(self.cfg.settings.overlay_show_percent)
            self._update_key_labels()
            self._update_layer_keys_hint()
            self._update_toggle(self.engine.enabled)
            self._refresh_mix()
            self._save()

    def open_library(self) -> None:
        LibraryDialog(self.library, self).exec()
        for j in range(SLOT_COUNT):
            fp = self.slot_fp[j]
            if fp is not None and not self.slot_empty[j]:
                m = self.library.match(fp)
                self.slot_name[j] = m[0] if m else ""
                self.cards[j].set_name(self.slot_name[j])
        self._refresh_mix()

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"<b>{APP_NAME} {__version__}</b><br><br>"
            "Each time you place a block, the app selects a random hotbar slot from your mix. "
            "Builders use this to make natural textures in walls, floors and paths.<br><br>"
            "The app reads the screen and presses keys only. It does not change game files or memory. "
            "Before you use it on a server, check the server rules about macros.<br><br>"
            "Not an official Minecraft product. Mojang and Microsoft did not approve this app and have no association with it.",
        )

    # -- saving and closing ------------------------------------------------------------------

    def _save_later(self) -> None:
        self._save_timer.start()

    def _save(self) -> None:
        try:
            save_config(self.cfg)
        except OSError as exc:
            self.statusBar().showMessage(f"Could not save the settings: {exc}", 8000)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.job is not None:
            self.job.requestInterruption()
            self.job.wait(2000)
        self.engine.stop()
        self.overlay.close()
        self._save()
        super().closeEvent(event)
