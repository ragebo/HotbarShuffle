"""The input engine: watches the mouse and keyboard and switches hotbar slots.

Flow:
    right-click down  ->  wait `switch_delay_ms` (the game places the block)
                      ->  pick a weighted random slot from the mix
                      ->  press that slot's hotbar key
    button still held ->  repeat every `repeat_interval_ms`

The hook callbacks only put events in a queue. A worker thread does the
work, so the system hooks never wait.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import Counter
from collections.abc import Callable
from typing import Protocol

from hotbarshuffle import winapi
from hotbarshuffle.config import Settings
from hotbarshuffle.game import GameWindow
from hotbarshuffle.gradient import GradientPlan
from hotbarshuffle.keys import parse_slot_keys, pynput_vk, vk_from_name
from hotbarshuffle.randomizer import WeightedPicker
from hotbarshuffle.vision import HotbarGeometry, SelectionReader

SLOT_COUNT = 9
DEFAULT_SLOT_VKS = [ord(c) for c in "123456789"]


class GameEnv(Protocol):
    def game_focused(self) -> bool: ...

    def ready(self) -> tuple[bool, str]: ...

    def read_selected(self) -> int | None: ...

    def press(self, vk: int, hold_ms: int) -> bool: ...


class WindowsGameEnv:
    """The real game: Windows foreground checks, screen reading and SendInput."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.game = GameWindow(settings.window_title)
        self._hotbar: tuple[HotbarGeometry, SelectionReader] | None = None
        self._lock = threading.Lock()

    def set_hotbar(self, geometry: HotbarGeometry | None, reader: SelectionReader | None) -> None:
        with self._lock:
            self._hotbar = (geometry, reader) if geometry and reader else None

    def game_focused(self) -> bool:
        self.game.title = self.settings.window_title
        return self.game.is_foreground()

    def ready(self) -> tuple[bool, str]:
        self.game.title = self.settings.window_title
        if not self.game.refresh():
            return False, "Minecraft window not found"
        if self.settings.require_game_focus and not winapi.is_foreground(self.game.hwnd):
            return False, "Minecraft is not the active window"
        if self.settings.pause_when_cursor_visible and winapi.cursor_visible():
            return False, "Paused: the mouse cursor is visible (a menu is open)"
        return True, ""

    def read_selected(self) -> int | None:
        with self._lock:
            hotbar = self._hotbar
        if hotbar is None:
            return None
        geometry, reader = hotbar
        rect = self.game.client_rect()
        if rect is None or not geometry.fits(rect[2], rect[3]):
            return None
        frame = self.game.grab(geometry.capture_box())
        if frame is None:
            return None
        slot, _margin = reader.read(frame, geometry)
        return slot

    def press(self, vk: int, hold_ms: int) -> bool:
        return winapi.send_key(vk, hold_ms)


class Engine:
    def __init__(self, settings: Settings, env: GameEnv, picker: WeightedPicker | None = None) -> None:
        self.settings = settings
        self.env = env
        self.picker = picker or WeightedPicker()
        self.counts: Counter[int] = Counter()
        self.current: int | None = None

        # Callbacks. They run on the engine thread.
        self.on_enabled: Callable[[bool], None] = lambda enabled: None
        self.on_switch: Callable[[int], None] = lambda slot: None
        self.on_current: Callable[[int], None] = lambda slot: None
        self.on_status: Callable[[str], None] = lambda text: None
        self.on_layer: Callable[[int, bool], None] = lambda layer, moved: None

        self._lock = threading.RLock()
        self._events: queue.Queue[tuple[str, object]] = queue.Queue()
        self._enabled = False
        self._paused = False
        self._weights: dict[int, float] = {}
        self._empty: set[int] = set()
        self._held = False
        self._due: float | None = None
        self._due_is_repeat = False
        self._last_status = ""
        self._keys_down: set[int] = set()
        self._thread: threading.Thread | None = None
        self._running = False
        self._listeners: list[object] = []
        self._right_button: object = None
        self._toggle_vk: int | None = None
        self._layer_up_vk: int | None = None
        self._layer_down_vk: int | None = None
        self._slot_vks: list[int] = DEFAULT_SLOT_VKS
        self._plan: GradientPlan | None = None
        self._layer = 0
        self.reload_keys()

    # -- settings and state (any thread) ---------------------------------------

    def reload_keys(self) -> None:
        with self._lock:
            self._toggle_vk = vk_from_name(self.settings.toggle_hotkey)
            self._layer_up_vk = vk_from_name(self.settings.layer_up_key)
            self._layer_down_vk = vk_from_name(self.settings.layer_down_key)
            self._slot_vks = parse_slot_keys(self.settings.slot_keys) or DEFAULT_SLOT_VKS

    @property
    def slot_vks(self) -> list[int]:
        return list(self._slot_vks)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, on: bool) -> None:
        with self._lock:
            changed = on != self._enabled
            self._enabled = on
            if not on:
                self._due = None
        if changed:
            self.on_enabled(on)

    def toggle(self) -> None:
        self.set_enabled(not self._enabled)

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
            if paused:
                self._due = None

    def set_pool(self, weights: dict[int, float]) -> None:
        with self._lock:
            self._weights = {int(k): float(v) for k, v in weights.items()}

    def set_empty(self, slots: set[int]) -> None:
        with self._lock:
            self._empty = set(slots)

    def set_current(self, slot: int | None) -> None:
        with self._lock:
            if slot is not None:
                self._set_current(slot)

    # -- gradient mode -----------------------------------------------------------

    def set_gradient(self, plan: GradientPlan | None, layer: int | None = None) -> None:
        """Turn gradient mode on (with a plan) or off (None)."""
        with self._lock:
            self._plan = plan
            if layer is not None:
                self._layer = layer
            if plan is not None:
                self._layer = plan.clamp_layer(self._layer)

    @property
    def gradient(self) -> GradientPlan | None:
        return self._plan

    @property
    def layer(self) -> int:
        return self._layer

    def set_layer(self, layer: int) -> int:
        """Set the current layer from the UI. Return the layer after the clamp."""
        with self._lock:
            self._layer = self._plan.clamp_layer(layer) if self._plan else max(0, int(layer))
            return self._layer

    def _change_layer(self, delta: int, now: float) -> None:
        plan = self._plan
        if plan is None:
            return
        new = plan.clamp_layer(self._layer + delta)
        moved = new != self._layer
        self._layer = new
        self.on_layer(new, moved)
        # Pick a block for the new layer now, so the next block already fits.
        if moved and self.settings.reroll_on_layer_change and self._active():
            self._schedule(now, repeat=False)

    # -- pool ------------------------------------------------------------------------

    def pool(self) -> dict[int, float]:
        """The weights for the next pick (gradient: the shares of the current layer)."""
        with self._lock:
            empty = self._empty if self.settings.skip_empty_slots else set()
            if self._plan is not None:
                return self._plan.weights(self._layer, exclude=empty)
            return {k: w for k, w in self._weights.items() if w > 0 and k not in empty}

    def members(self) -> set[int]:
        """Slots that belong to the mix or the gradient, also with zero weight now."""
        with self._lock:
            if self._plan is not None:
                return set(self._plan.stops)
            return {k for k, w in self._weights.items() if w > 0}

    # -- event logic (engine thread; tests call it directly) ----------------------

    def post(self, kind: str, value: object = None) -> None:
        self._events.put((kind, value))

    def _active(self) -> bool:
        return self._enabled and not self._paused

    def handle(self, kind: str, value: object, now: float) -> None:
        s = self.settings
        with self._lock:
            if kind == "key":
                if value == self._toggle_vk:
                    self.toggle()
                elif value is not None and value in (self._layer_up_vk, self._layer_down_vk):
                    # Ignore the layer keys in other programs, so typing there does not move the gradient.
                    if not s.require_game_focus or self.env.game_focused():
                        self._change_layer(1 if value == self._layer_up_vk else -1, now)
                elif value in self._slot_vks and self.env.game_focused():
                    self._set_current(self._slot_vks.index(value))
            elif kind == "scroll":
                if self.current is not None and self.env.game_focused():
                    step = 1 if value < 0 else -1  # wheel down: next slot
                    self._set_current((self.current + step) % SLOT_COUNT)
            elif kind == "rdown":
                self._held = True
                if self._active() and s.trigger != "release":
                    self._schedule(now + max(0, s.switch_delay_ms) / 1000.0, repeat=False)
            elif kind == "rup":
                self._held = False
                if s.trigger == "release":
                    if self._active():
                        self._schedule(now + 0.01, repeat=False)
                elif self._due is not None and self._due_is_repeat:
                    self._due = None

    def tick(self, now: float) -> float | None:
        """Do a switch that is due. Return the seconds to the next due time, or None."""
        s = self.settings
        with self._lock:
            if self._due is None:
                return None
            if now < self._due:
                return self._due - now
            self._due = None
            switched = self._switch()
            if switched and self._held and s.repeat_while_held and s.trigger != "release" and self._active():
                self._schedule(now + max(50, s.repeat_interval_ms) / 1000.0, repeat=True)
            return None if self._due is None else max(0.0, self._due - now)

    def _schedule(self, when: float, repeat: bool) -> None:
        self._due = when
        self._due_is_repeat = repeat

    def _set_current(self, slot: int) -> None:
        if slot != self.current:
            self.current = slot
            self.on_current(slot)

    def _status(self, text: str) -> None:
        if text != self._last_status:
            self._last_status = text
            self.on_status(text)

    def _switch(self) -> bool:
        s = self.settings
        if not self._active():
            return False
        ok, why = self.env.ready()
        if not ok:
            self._status(why)
            return False
        pool = self.pool()
        gradient = self._plan is not None
        if not pool:
            self._status("No blocks are in the gradient" if gradient else "No blocks are in the mix")
            return False
        seen = self.env.read_selected()
        if seen is not None:
            self._set_current(seen)
        current = self.current
        if s.only_when_pool_selected and current is not None and current not in self.members():
            where = "gradient" if gradient else "mix"
            self._status(f"Slot {current + 1} is not in the {where}: no switch")
            return False
        # "Avoid repeats" would flatten a gradient (two blocks would become 50/50).
        target = self.picker.pick(pool, current, s.avoid_repeats and not gradient)
        if target is None:
            return False
        if target != current and not self.env.press(self._slot_vks[target], s.key_hold_ms):
            self._status("Windows did not accept the key press")
            return False
        self._set_current(target)
        self.counts[target] += 1
        self._status("")
        self.on_switch(target)
        return True

    # -- threads and hooks -------------------------------------------------------

    def start(self, hooks: bool = True) -> str | None:
        """Start the worker and the input hooks. Return an error text, or None."""
        if self._thread is None:
            self._running = True
            self._thread = threading.Thread(target=self._run, name="hotbarshuffle-engine", daemon=True)
            self._thread.start()
        if not hooks or self._listeners:
            return None
        try:
            from pynput import keyboard, mouse
        except Exception as exc:  # no hook backend on this system
            return f"Input hooks are not available: {exc}"
        self._right_button = mouse.Button.right
        mouse_listener = mouse.Listener(on_click=self._on_click, on_scroll=self._on_scroll)
        key_listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        for listener in (mouse_listener, key_listener):
            listener.daemon = True
            listener.start()
        self._listeners = [mouse_listener, key_listener]
        return None

    def stop(self) -> None:
        for listener in self._listeners:
            try:
                listener.stop()
            except Exception:
                pass
        self._listeners = []
        self._running = False
        self._events.put(("stop", None))
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _on_click(self, x, y, button, pressed, *rest) -> None:
        if button == self._right_button:
            self.post("rdown" if pressed else "rup")

    def _on_scroll(self, x, y, dx, dy, *rest) -> None:
        if dy:
            self.post("scroll", dy)

    def _on_press(self, key, *rest) -> None:
        vk = pynput_vk(key)
        if vk is None or vk in self._keys_down:  # ignore auto-repeat
            return
        self._keys_down.add(vk)
        self.post("key", vk)

    def _on_release(self, key, *rest) -> None:
        vk = pynput_vk(key)
        if vk is not None:
            self._keys_down.discard(vk)

    def _run(self) -> None:
        timeout: float | None = None
        while self._running:
            try:
                kind, value = self._events.get(timeout=0.5 if timeout is None else timeout)
            except queue.Empty:
                kind, value = "", None
            if kind == "stop":
                break
            try:
                if kind:
                    self.handle(kind, value, time.monotonic())
                timeout = self.tick(time.monotonic())
            except Exception as exc:  # keep the engine alive
                self._status(f"Error: {exc}")
                timeout = None
