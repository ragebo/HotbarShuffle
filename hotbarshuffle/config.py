"""Settings and saved state, stored as JSON in the user's app-data folder."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from hotbarshuffle import APP_NAME
from hotbarshuffle.gradient import CURVES, MAX_LAYERS, MIN_LAYERS, GradientPlan

SLOT_COUNT = 9


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class Settings:
    # Input
    toggle_hotkey: str = "F8"
    slot_keys: str = "123456789"
    trigger: str = "press"  # "press": switch shortly after right-click down. "release": on button up.
    switch_delay_ms: int = 45
    repeat_while_held: bool = True
    repeat_interval_ms: int = 200
    key_hold_ms: int = 25
    layer_up_key: str = "F9"
    layer_down_key: str = "F7"
    reroll_on_layer_change: bool = True
    # Randomizer
    avoid_repeats: bool = False
    only_when_pool_selected: bool = True
    skip_empty_slots: bool = True
    # Safety checks
    require_game_focus: bool = True
    pause_when_cursor_visible: bool = True
    # Overlay and screen reading
    show_overlay: bool = True
    overlay_show_percent: bool = True
    auto_read_icons: bool = True
    window_title: str = "Minecraft"


@dataclass
class SlotSetting:
    enabled: bool = False
    weight: int = 10


@dataclass
class GradientConfig:
    stops: list[int] = field(default_factory=list)  # slot indices, bottom to top
    layers: int = 12
    curve: str = "linear"
    blend: int = 0  # percent, 0..100
    layer: int = 0  # current layer, 0 = bottom

    def plan(self) -> GradientPlan:
        return GradientPlan(tuple(self.stops), self.layers, self.curve, self.blend / 100.0)


@dataclass
class Config:
    settings: Settings = field(default_factory=Settings)
    slots: list[SlotSetting] = field(default_factory=lambda: [SlotSetting() for _ in range(SLOT_COUNT)])
    mode: str = "mix"  # "mix" or "gradient"
    gradient: GradientConfig = field(default_factory=GradientConfig)
    # {"geometry": {...}, "reader": {...} | None}. None if not calibrated.
    hotbar: dict[str, Any] | None = None
    start_enabled: bool = False

    def weights(self) -> dict[int, float]:
        return {i: float(s.weight) for i, s in enumerate(self.slots) if s.enabled and s.weight > 0}


def _coerce(cls: type, data: Any) -> Any:
    """Build a dataclass from a dict. Ignore unknown keys and keep defaults for bad values."""
    obj = cls()
    if not isinstance(data, dict):
        return obj
    for f in fields(cls):
        if f.name not in data:
            continue
        default = getattr(obj, f.name)
        value = data[f.name]
        if isinstance(default, bool):
            if isinstance(value, bool):
                setattr(obj, f.name, value)
        elif isinstance(default, int):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                setattr(obj, f.name, int(value))
        elif isinstance(default, str):
            if isinstance(value, str):
                setattr(obj, f.name, value)
    return obj


def _load_gradient(data: Any) -> GradientConfig:
    g = _coerce(GradientConfig, data)
    stops = data.get("stops") if isinstance(data, dict) else None
    if isinstance(stops, list):
        clean = [v for v in stops if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < SLOT_COUNT]
        g.stops = list(dict.fromkeys(clean))
    g.layers = max(MIN_LAYERS, min(MAX_LAYERS, g.layers))
    g.blend = max(0, min(100, g.blend))
    g.layer = max(0, min(g.layers - 1, g.layer))
    if g.curve not in CURVES:
        g.curve = "linear"
    return g


def load_config(path: Path | None = None) -> Config:
    path = path or config_dir() / "config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Config()
    cfg = Config()
    cfg.settings = _coerce(Settings, data.get("settings"))
    slots = data.get("slots")
    if isinstance(slots, list):
        for i in range(min(SLOT_COUNT, len(slots))):
            s = _coerce(SlotSetting, slots[i])
            s.weight = max(1, min(100, s.weight))
            cfg.slots[i] = s
    hotbar = data.get("hotbar")
    cfg.hotbar = hotbar if isinstance(hotbar, dict) else None
    cfg.start_enabled = bool(data.get("start_enabled", False))
    cfg.mode = "gradient" if data.get("mode") == "gradient" else "mix"
    cfg.gradient = _load_gradient(data.get("gradient"))
    return cfg


def save_config(cfg: Config, path: Path | None = None) -> None:
    path = path or config_dir() / "config.json"
    data = {
        "settings": asdict(cfg.settings),
        "slots": [asdict(s) for s in cfg.slots],
        "hotbar": cfg.hotbar,
        "start_enabled": cfg.start_enabled,
        "mode": cfg.mode,
        "gradient": asdict(cfg.gradient),
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)
