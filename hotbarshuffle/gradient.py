"""Gradient mode: block weights that change from layer to layer.

The user picks an ordered list of blocks (stops), from the bottom of the
build to the top. The stops sit at equal distances along the height. At
each layer, the weights blend linearly between the two nearest stops:

    layers = 12, stops = [tuff, deepslate]
    layer 1:  100% tuff
    layer 6:   55% tuff, 45% deepslate
    layer 12: 100% deepslate

"curve" changes how fast the blend moves along the height. "blend" lets
each block reach further into the layers of its neighbors.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

CURVES = ("linear", "smooth", "slow_start", "slow_end")
CURVE_LABELS = {
    "linear": "Linear",
    "smooth": "Smooth (S-curve)",
    "slow_start": "Slow start",
    "slow_end": "Slow end",
}
MIN_LAYERS = 2
MAX_LAYERS = 256


def apply_curve(t: float, curve: str) -> float:
    """Map a height 0..1 to a gradient position 0..1."""
    t = min(1.0, max(0.0, t))
    if curve == "smooth":
        return t * t * (3.0 - 2.0 * t)
    if curve == "slow_start":
        return t * t
    if curve == "slow_end":
        return 1.0 - (1.0 - t) ** 2
    return t


@dataclass(frozen=True)
class GradientPlan:
    stops: tuple[int, ...]  # slot indices, bottom to top
    layers: int = 12
    curve: str = "linear"
    blend: float = 0.0  # 0..1

    def clamp_layer(self, layer: int) -> int:
        return max(0, min(self.layers - 1, int(layer)))

    def position(self, layer: int) -> float:
        """Gradient position (0 = start block, 1 = end block) of a layer."""
        if self.layers < 2:
            return 0.0
        return apply_curve(self.clamp_layer(layer) / (self.layers - 1), self.curve)

    def weights(self, layer: int, exclude: Collection[int] = ()) -> dict[int, float]:
        """Shares (sum 1) of each stop at a layer, in stop order.

        Slots in `exclude` (for example empty slots) get no share. The
        other shares are scaled up so the sum stays 1.
        """
        stops = list(dict.fromkeys(self.stops))
        if not stops:
            return {}
        if len(stops) == 1:
            raw = {stops[0]: 1.0}
        else:
            t = self.position(layer)
            spacing = 1.0 / (len(stops) - 1)
            reach = spacing * (1.0 + min(1.0, max(0.0, self.blend)))
            raw = {}
            for j, slot in enumerate(stops):
                v = 1.0 - abs(t - j * spacing) / reach
                if v > 1e-9:
                    raw[slot] = v
        raw = {slot: v for slot, v in raw.items() if slot not in exclude}
        total = sum(raw.values())
        if total <= 0:
            return {}
        return {slot: v / total for slot, v in raw.items()}

    def table(self, exclude: Collection[int] = ()) -> list[dict[int, float]]:
        """The weights of every layer, from the bottom layer to the top layer."""
        return [self.weights(i, exclude) for i in range(self.layers)]
