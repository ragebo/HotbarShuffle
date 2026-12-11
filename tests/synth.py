"""Synthetic Bedrock-like screenshots for tests and UI previews.

The scene has a blocky "world", a hotbar that is centered in GUI units,
isometric block icons, a selector frame, an item-name popup and a large
held item in the bottom-right corner.
"""

from __future__ import annotations

import zlib

import numpy as np

BLOCK_COLORS = {
    "Stone Bricks": (122, 121, 122),
    "Cobblestone": (110, 108, 106),
    "Andesite": (136, 136, 137),
    "Mossy Stone Bricks": (100, 120, 80),
    "Tuff": (108, 109, 102),
    "Gravel": (130, 124, 122),
    "Oak Planks": (162, 130, 78),
    "Deepslate Tiles": (55, 55, 58),
}


def _block_icon(name: str, s: int) -> np.ndarray:
    """An RGBA isometric cube icon, 16*s pixels wide."""
    base = np.array(BLOCK_COLORS.get(name, (180, 60, 60)), np.float32)
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    tex = rng.normal(0, 14, (16, 16, 1)).astype(np.float32)
    icon = np.zeros((16, 16, 4), np.float32)
    for y in range(16):
        for x in range(16):
            dx = abs(x - 7.5)
            if y < 8:  # top face (a diamond)
                if dx <= 2 * y + 1 and dx <= 2 * (7 - y) + 9:
                    icon[y, x, :3] = base * 1.0 + tex[y, x]
                    icon[y, x, 3] = 255
            else:  # side faces
                if dx <= 8 - max(0, (y - 12)) * 2:
                    shade = 0.78 if x < 8 else 0.6
                    icon[y, x, :3] = base * shade + tex[y, x]
                    icon[y, x, 3] = 255
    icon = np.clip(icon, 0, 255).astype(np.uint8)
    return np.kron(icon, np.ones((s, s, 1), np.uint8))


def _rect(img, x0, y0, x1, y1, color):
    h, w = img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    if x1 > x0 and y1 > y0:
        img[y0:y1, x0:x1] = color


def make_scene(
    width: int,
    height: int,
    scale: int,
    selected: int,
    items: list[str | None],
    world_seed: int = 0,
    anim_seed: int | None = None,
    hand: bool = True,
    popup: bool = True,
    counts: bool = False,
) -> np.ndarray:
    rng = np.random.default_rng(world_seed)
    tile = 8
    world = rng.integers(40, 210, (height // tile + 2, width // tile + 2, 3), dtype=np.uint8)
    img = np.kron(world, np.ones((tile, tile, 1), np.uint8))[:height, :width].copy()

    # "Water": a small animated area that changes from frame to frame.
    if anim_seed is not None:
        arng = np.random.default_rng(anim_seed)
        img[height - 160 : height - 120, 40:200] = arng.integers(20, 120, (40, 160, 3), dtype=np.uint8)

    held = items[selected]
    # Held item in first person: drawn before the HUD.
    if hand and held:
        color = np.array(BLOCK_COLORS.get(held, (180, 60, 60)), np.uint8)
        hx0, hx1 = int(width * 0.60), int(width * 0.86)
        hy0 = int(height * 0.62)
        for y in range(hy0, height):
            shift = int((y - hy0) * 0.35)
            img[y, hx0 + shift : hx1 + shift] = color

    s = scale
    gui_w = width // s
    x0 = s * ((gui_w - 182) // 2)
    y0 = height - 22 * s

    # Hotbar: dark outline, slot rings, grey slot interiors.
    _rect(img, x0, y0, x0 + 182 * s, y0 + 22 * s, (24, 24, 24))
    for i in range(9):
        sx, sy = x0 + s + 20 * i * s, y0 + s
        _rect(img, sx, sy, sx + 20 * s, sy + 20 * s, (70, 70, 70))
        _rect(img, sx + s, sy + s, sx + 19 * s, sy + 19 * s, (139, 139, 139))
        name = items[i]
        if name:
            icon = _block_icon(name, s)
            ix, iy = sx + 2 * s, sy + 2 * s
            region = img[iy : iy + 16 * s, ix : ix + 16 * s]
            alpha = icon[:, :, 3:4] > 0
            region[:] = np.where(alpha, icon[:, :, :3], region)
            if counts:
                _rect(img, ix + 11 * s, iy + 10 * s, ix + 16 * s, iy + 16 * s, (252, 252, 252))

    # Selector: 24 x 24 GUI px, black outer ring and white inner ring.
    fx, fy = x0 - s + 20 * selected * s, y0 - s
    _rect(img, fx, fy, fx + 24 * s, fy + s, (10, 10, 10))
    _rect(img, fx, fy + 23 * s, fx + 24 * s, fy + 24 * s, (10, 10, 10))
    _rect(img, fx, fy, fx + s, fy + 24 * s, (10, 10, 10))
    _rect(img, fx + 23 * s, fy, fx + 24 * s, fy + 24 * s, (10, 10, 10))
    _rect(img, fx + s, fy + s, fx + 23 * s, fy + 2 * s, (235, 235, 235))
    _rect(img, fx + s, fy + 22 * s, fx + 23 * s, fy + 23 * s, (235, 235, 235))
    _rect(img, fx + s, fy + s, fx + 2 * s, fy + 23 * s, (235, 235, 235))
    _rect(img, fx + 22 * s, fy + s, fx + 23 * s, fy + 23 * s, (235, 235, 235))

    # Item name popup above the hotbar.
    if popup and held:
        prng = np.random.default_rng(sum(map(ord, held)))
        text_w = len(held) * 6 * s
        tx = width // 2 - text_w // 2
        ty = y0 - 34 * s
        for k in range(len(held)):
            if held[k] == " ":
                continue
            gx = tx + k * 6 * s
            glyph = prng.random((7, 5)) > 0.45
            for gy in range(7):
                for gxx in range(5):
                    if glyph[gy, gxx]:
                        _rect(img, gx + gxx * s, ty + gy * s, gx + (gxx + 1) * s, ty + (gy + 1) * s, (255, 255, 255))
    return img


def expected_geometry(width: int, height: int, scale: int) -> tuple[float, float, float]:
    """(cx1, cy, pitch) of the synthetic hotbar."""
    s = scale
    x0 = s * ((width // s - 182) // 2)
    y0 = height - 22 * s
    return x0 + 11 * s, y0 + 11 * s, 20.0 * s
