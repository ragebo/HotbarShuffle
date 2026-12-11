"""Screen reading for the Minecraft Bedrock hotbar.

This module uses only numpy and Pillow. It does not call Windows, so the
tests can run on any OS.

Coordinates are "client coordinates": pixels relative to the top-left of
the game's client area. A pixel (x, y) covers the area [x, x+1) x [y, y+1).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from PIL import Image

SLOT_COUNT = 9
ICON_GRID = 16
EMPTY_STD = 7.0

# Fingerprint weights. The stack count text is drawn in the bottom-right
# part of a slot, so that part has no weight.
_FP_WEIGHT = np.ones((ICON_GRID, ICON_GRID), np.float32)
_FP_WEIGHT[9:, 8:] = 0.0
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)


class DetectionError(RuntimeError):
    """The hotbar could not be found on screen."""


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class HotbarGeometry:
    client_w: int
    client_h: int
    cx1: float  # center x of slot 1
    cy: float  # center y of all slots
    pitch: float  # distance between two slot centers

    def slot_center(self, i: int) -> tuple[float, float]:
        return self.cx1 + i * self.pitch, self.cy

    def slot_box(self, i: int, half: float = 0.5) -> tuple[float, float, float, float]:
        cx, cy = self.slot_center(i)
        r = half * self.pitch
        return cx - r, cy - r, cx + r, cy + r

    def outline(self) -> tuple[float, float, float, float]:
        """The outside edge of the hotbar (about 182 x 22 GUI pixels)."""
        u = self.pitch / 20.0
        return self.cx1 - 11 * u, self.cy - 11 * u, self.cx1 + 8 * self.pitch + 11 * u, self.cy + 11 * u

    def capture_box(self) -> tuple[int, int, int, int]:
        """The smallest client-area box that holds everything this module reads."""
        p = self.pitch
        x0 = max(0, math.floor(self.cx1 - 0.9 * p))
        x1 = min(self.client_w, math.ceil(self.cx1 + 8.9 * p))
        y0 = max(0, math.floor(self.cy - 0.95 * p))
        y1 = min(self.client_h, math.ceil(self.cy + 0.9 * p))
        return x0, y0, x1, y1

    def fits(self, width: int, height: int) -> bool:
        return width == self.client_w and height == self.client_h

    def to_dict(self) -> dict:
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in asdict(self).items()}

    @classmethod
    def from_dict(cls, d: dict) -> HotbarGeometry:
        return cls(
            client_w=int(d["client_w"]),
            client_h=int(d["client_h"]),
            cx1=float(d["cx1"]),
            cy=float(d["cy"]),
            pitch=float(d["pitch"]),
        )


def geometry_from_outline(
    x0: float, y0: float, x1: float, y1: float, client_w: int, client_h: int
) -> HotbarGeometry:
    """Make a geometry from a box that the user drew around the whole hotbar."""
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    unit = (x1 - x0) / 182.0
    if unit <= 0:
        raise DetectionError("The box is too small.")
    return HotbarGeometry(client_w, client_h, x0 + 11 * unit, (y0 + y1) / 2.0, 20 * unit)


# --------------------------------------------------------------------------
# Frames
# --------------------------------------------------------------------------


class Frame:
    """An RGB screenshot and the client coordinates of its top-left pixel."""

    __slots__ = ("pixels", "origin", "_pil")

    def __init__(self, pixels: np.ndarray, origin: tuple[int, int] = (0, 0)) -> None:
        px = np.asarray(pixels)
        if px.ndim != 3 or px.shape[2] < 3:
            raise ValueError("Frame needs an H x W x 3 image")
        self.pixels = np.ascontiguousarray(px[:, :, :3], dtype=np.uint8)
        self.origin = (int(origin[0]), int(origin[1]))
        self._pil: Image.Image | None = None

    @property
    def width(self) -> int:
        return self.pixels.shape[1]

    @property
    def height(self) -> int:
        return self.pixels.shape[0]

    def pil(self) -> Image.Image:
        if self._pil is None:
            self._pil = Image.fromarray(self.pixels, "RGB")
        return self._pil

    def _local(self, box: tuple[float, float, float, float]) -> tuple[float, float, float, float] | None:
        ox, oy = self.origin
        x0 = max(0.0, box[0] - ox)
        y0 = max(0.0, box[1] - oy)
        x1 = min(float(self.width), box[2] - ox)
        y1 = min(float(self.height), box[3] - oy)
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return None
        return x0, y0, x1, y1

    def sample(self, box: tuple[float, float, float, float], size: tuple[int, int]) -> np.ndarray | None:
        """Area-average a client-coordinate box into an image of size (w, h)."""
        local = self._local(box)
        if local is None:
            return None
        out = self.pil().resize(size, Image.Resampling.BOX, box=local)
        return np.asarray(out, dtype=np.float32)

    def crop(self, box: tuple[float, float, float, float]) -> np.ndarray | None:
        """Cut out a client-coordinate box at native resolution."""
        local = self._local(box)
        if local is None:
            return None
        x0, y0 = int(math.floor(local[0])), int(math.floor(local[1]))
        x1, y1 = int(math.ceil(local[2])), int(math.ceil(local[3]))
        return self.pixels[y0:y1, x0:x1].copy()


# --------------------------------------------------------------------------
# Slot icons
# --------------------------------------------------------------------------


def icon_fingerprint(frame: Frame, geom: HotbarGeometry, i: int) -> np.ndarray | None:
    """A 16 x 16 RGB sample of the item icon in slot i."""
    s = frame.sample(geom.slot_box(i, 0.4), (ICON_GRID, ICON_GRID))
    if s is None:
        return None
    return np.clip(np.rint(s), 0, 255).astype(np.uint8)


def icon_thumbnail(frame: Frame, geom: HotbarGeometry, i: int) -> np.ndarray | None:
    """The icon of slot i at native resolution, for display."""
    return frame.crop(geom.slot_box(i, 0.44))


def fingerprint_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Mean color difference (0..255) of two fingerprints. Lower is more similar."""
    d = np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(axis=2)
    return float((d * _FP_WEIGHT).sum() / _FP_WEIGHT.sum())


def looks_empty(fp: np.ndarray) -> bool:
    """True if the slot icon is almost one flat color (no item)."""
    luma = fp.astype(np.float32) @ _LUMA
    return float(luma[_FP_WEIGHT > 0].std()) < EMPTY_STD


def dominant_color(fp: np.ndarray) -> tuple[int, int, int]:
    """An average color of the middle of the icon, for charts and the overlay."""
    core = fp[3:13, 3:13].reshape(-1, 3).astype(np.float32)
    r, g, b = core.mean(axis=0)
    return int(r), int(g), int(b)


# --------------------------------------------------------------------------
# Selected-slot reader
# --------------------------------------------------------------------------

_STRIP_SIZE = (8, 5)  # (width, height) of each resampled strip


def selection_features(frame: Frame, geom: HotbarGeometry, i: int) -> np.ndarray | None:
    """Sample the strips above and below the icon of slot i.

    The selector frame covers these strips only when slot i is selected.
    The strips do not include the left and right edges, because those
    edges touch the next slots.
    """
    cx, cy = geom.slot_center(i)
    p = geom.pitch
    top = frame.sample((cx - 0.3 * p, cy - 0.8 * p, cx + 0.3 * p, cy - 0.35 * p), _STRIP_SIZE)
    bottom = frame.sample((cx - 0.3 * p, cy + 0.35 * p, cx + 0.3 * p, cy + 0.8 * p), _STRIP_SIZE)
    parts = [s.ravel() for s in (top, bottom) if s is not None]
    if not parts:
        return None
    return np.concatenate(parts)


class SelectionReader:
    """Find the selected slot by comparison with learned templates.

    `selected` is the strip appearance of a selected slot and `unselected`
    the appearance of a slot without the selector. Each feature gets the
    weight |selected - unselected|. Features that do not change with the
    selection (for example the world behind the hotbar) thus get almost no
    weight.
    """

    def __init__(self, selected: np.ndarray, unselected: np.ndarray) -> None:
        self.selected = np.asarray(selected, np.float32)
        self.unselected = np.asarray(unselected, np.float32)
        self._w = np.abs(self.selected - self.unselected)
        self._norm = float((self._w * self._w).sum()) or 1.0

    @property
    def quality(self) -> float:
        return float(self._w.mean())

    def scores(self, frame: Frame, geom: HotbarGeometry) -> list[float] | None:
        """One score for each slot: about +1 if selected, about -1 if not."""
        out = []
        for i in range(SLOT_COUNT):
            f = selection_features(frame, geom, i)
            if f is None or f.shape != self.selected.shape:
                return None
            diff = np.abs(f - self.unselected) - np.abs(f - self.selected)
            out.append(float((self._w * diff).sum() / self._norm))
        return out

    def read(self, frame: Frame, geom: HotbarGeometry, min_margin: float = 0.5) -> tuple[int | None, float]:
        """Return (slot index or None, margin). A margin near 2 means a clear result."""
        s = self.scores(frame, geom)
        if s is None:
            return None, 0.0
        order = np.argsort(s)
        best, second = int(order[-1]), int(order[-2])
        margin = s[best] - s[second]
        if s[best] < 0.2 or margin < min_margin:
            return None, margin
        return best, margin

    @classmethod
    def from_frames(cls, first: Frame, last: Frame, geom: HotbarGeometry) -> SelectionReader:
        """Learn templates from a frame with slot 1 selected and one with slot 9 selected."""
        a0 = selection_features(first, geom, 0)
        a8 = selection_features(first, geom, SLOT_COUNT - 1)
        b0 = selection_features(last, geom, 0)
        b8 = selection_features(last, geom, SLOT_COUNT - 1)
        if any(v is None for v in (a0, a8, b0, b8)) or len({v.shape for v in (a0, a8, b0, b8)}) != 1:
            raise DetectionError("The hotbar is partly outside the window.")
        reader = cls((a0 + b8) / 2.0, (b0 + a8) / 2.0)
        if reader.quality < 3.0:
            raise DetectionError("The selected-slot frame is not visible enough.")
        return reader

    def to_dict(self) -> dict:
        return {
            "selected": [round(float(v), 1) for v in self.selected],
            "unselected": [round(float(v), 1) for v in self.unselected],
        }

    @classmethod
    def from_dict(cls, d: dict) -> SelectionReader:
        return cls(np.array(d["selected"], np.float32), np.array(d["unselected"], np.float32))


# --------------------------------------------------------------------------
# Automatic detection
# --------------------------------------------------------------------------


@dataclass
class _Blob:
    x0: int
    y0: int
    x1: int
    y1: int
    n: int

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2.0


def _diff_mask(a: np.ndarray, b: np.ndarray, threshold: int = 40) -> np.ndarray:
    return np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > threshold


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    """Binary dilation with a (2r+1) x (2r+1) square."""
    if r <= 0:
        return mask.copy()
    rows = mask.copy()
    for d in range(1, r + 1):
        rows[:, d:] |= mask[:, :-d]
        rows[:, :-d] |= mask[:, d:]
    out = rows.copy()
    for d in range(1, r + 1):
        out[d:, :] |= rows[:-d, :]
        out[:-d, :] |= rows[d:, :]
    return out


def _blobs(mask: np.ndarray, cell: int = 2, max_cells: int = 80_000) -> list[_Blob]:
    """Connected areas of a mask. Pixels closer than about one cell join one area."""
    h, w = mask.shape
    gh, gw = -(-h // cell), -(-w // cell)
    padded = np.zeros((gh * cell, gw * cell), dtype=bool)
    padded[:h, :w] = mask
    grid = padded.reshape(gh, cell, gw, cell).any(axis=(1, 3))
    ys, xs = np.nonzero(grid)
    if len(ys) > max_cells:
        raise DetectionError("Too much of the screen changed during detection. Keep still and try again.")
    cells = set(zip(ys.tolist(), xs.tolist()))
    seen: set[tuple[int, int]] = set()
    blobs: list[_Blob] = []
    for start in sorted(cells):
        if start in seen:
            continue
        seen.add(start)
        stack = [start]
        comp = []
        while stack:
            y, x = stack.pop()
            comp.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    n = (y + dy, x + dx)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        arr = np.array(comp)
        gy0, gx0 = arr.min(axis=0)
        gy1, gx1 = arr.max(axis=0)
        lab = np.zeros((gy1 - gy0 + 1, gx1 - gx0 + 1), dtype=bool)
        lab[arr[:, 0] - gy0, arr[:, 1] - gx0] = True
        region = padded[gy0 * cell : (gy1 + 1) * cell, gx0 * cell : (gx1 + 1) * cell]
        region = region & np.kron(lab, np.ones((cell, cell), dtype=bool))
        yy, xx = np.nonzero(region)
        blobs.append(
            _Blob(
                int(gx0 * cell + xx.min()),
                int(gy0 * cell + yy.min()),
                int(gx0 * cell + xx.max() + 1),
                int(gy0 * cell + yy.max() + 1),
                int(len(yy)),
            )
        )
    return blobs


def detect_hotbar(
    first: Frame,
    last: Frame,
    middle: Frame | None = None,
    still: Frame | None = None,
) -> tuple[HotbarGeometry, SelectionReader]:
    """Find the hotbar from screenshots of the full client area.

    first:  slot 1 selected.
    last:   slot 9 selected.
    middle: slot 5 selected (optional, used to verify the result).
    still:  slot 1 selected again (optional). Pixels that change between
            `first` and `still` are world animation and are ignored.

    The selector frame is the only part of the HUD that moves from slot 1
    to slot 9. The hotbar is centered, so the two frame positions are
    mirror images about the window center. The item in the player's hand
    also changes, but it is not mirrored, so the mirror test removes it.
    """
    a, b = first.pixels, last.pixels
    if a.shape != b.shape:
        raise DetectionError("The window size changed during detection.")
    height, width = a.shape[:2]
    if height < 120 or width < 240:
        raise DetectionError("The game window is too small.")

    top = height // 2
    diff = _diff_mask(a[top:], b[top:])
    if still is not None and still.pixels.shape == a.shape:
        diff &= ~_dilate(_diff_mask(a[top:], still.pixels[top:]), 2)

    # The hotbar is centered in GUI units, so its center can be a few
    # pixels off the window center. The dilation radius allows for that.
    radius = 2 + height // 180
    sym = diff & _dilate(diff[:, ::-1], radius)
    band_h = sym.shape[0]

    def frame_like(bl: _Blob) -> bool:
        if bl.cx >= width / 2 or bl.w < 6 or bl.h < 3:
            return False
        if 0.6 <= bl.w / bl.h <= 1.6:
            return True
        # A frame cut off by the bottom edge of the screen.
        return bl.y1 >= band_h - 1 and bl.h >= 0.5 * bl.w

    lefts = [bl for bl in _blobs(sym) if frame_like(bl)]
    # The slot 1 frame is the outermost moving square on the left.
    lefts.sort(key=lambda bl: bl.cx)

    candidates = []
    for left in lefts[:12]:
        right_cx = _mirror_match(diff, left, width, max_shift=3 + height // 120)
        if right_cx is None:
            continue
        pitch = (right_cx - left.cx) / 8.0
        if pitch < 5 or not (0.75 * pitch <= left.w <= 1.7 * pitch):
            continue
        # The frame is square. If the screen edge cuts off its bottom, use its width.
        if left.y1 >= band_h - 1:
            cy = left.y0 + left.w / 2.0
        else:
            cy = left.cy
        candidates.append((pitch, left.cx, top + cy))
    if not candidates:
        raise DetectionError(
            "The hotbar selector was not found. Close all menus, keep the mouse still, and try again."
        )

    error: DetectionError | None = None
    for pitch, cx1, cy in candidates[:6]:
        geom = HotbarGeometry(width, height, cx1, cy, pitch)
        try:
            reader = SelectionReader.from_frames(first, last, geom)
            _verify(reader, geom, first, last, middle, still)
        except DetectionError as exc:
            error = exc
            continue
        return geom, reader
    raise error or DetectionError("The hotbar was not found.")


def _mirror_match(diff: np.ndarray, left: _Blob, width: int, max_shift: int) -> float | None:
    """Find the slot 9 frame: the mirror image of the slot 1 frame shape.

    The held item can change pixels next to the slot 9 frame, so its
    bounding box is not reliable. A shape match finds the ring itself.
    Returns the center x of the match, or None if no good match exists.
    """
    patch = diff[left.y0 : left.y1, left.x0 : left.x1][:, ::-1]
    ph, pw = patch.shape
    n_on = int(np.count_nonzero(patch))
    if n_on == 0:
        return None
    h, w = diff.shape
    base_x = width - left.x1
    best: tuple[float, int, int] | None = None
    for dy in range(-2, 3):
        y0 = left.y0 + dy
        if y0 < 0 or y0 + ph > h:
            continue
        for dx in range(-max_shift, max_shift + 1):
            x0 = base_x + dx
            if x0 < 0 or x0 + pw > w:
                continue
            win = diff[y0 : y0 + ph, x0 : x0 + pw]
            hit = int(np.count_nonzero(win & patch))
            extra = int(np.count_nonzero(win & ~patch))
            score = hit - 0.5 * extra
            if best is None or score > best[0]:
                best = (score, x0, hit)
    if best is None or best[2] < 0.6 * n_on:
        return None
    return best[1] + pw / 2.0


def _verify(
    reader: SelectionReader,
    geom: HotbarGeometry,
    first: Frame,
    last: Frame,
    middle: Frame | None,
    still: Frame | None,
) -> None:
    checks = [(first, 0), (last, SLOT_COUNT - 1)]
    if middle is not None:
        checks.append((middle, 4))
    if still is not None:
        checks.append((still, 0))
    for frame, expected in checks:
        slot, _ = reader.read(frame, geom)
        if slot != expected:
            raise DetectionError("The slot check failed. Keep still during detection and try again.")
