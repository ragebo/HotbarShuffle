"""Weighted random choice of the next hotbar slot."""

from __future__ import annotations

import random
from collections.abc import Mapping


class WeightedPicker:
    """Pick a slot from a pool of (slot -> weight) pairs."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()

    def pick(
        self,
        weights: Mapping[int, float],
        current: int | None = None,
        avoid_repeat: bool = False,
    ) -> int | None:
        pool = {slot: float(w) for slot, w in weights.items() if w > 0}
        if not pool:
            return None
        if avoid_repeat and current in pool and len(pool) > 1:
            del pool[current]
        total = sum(pool.values())
        r = self.rng.random() * total
        upto = 0.0
        last = None
        for slot in sorted(pool):
            last = slot
            upto += pool[slot]
            if r < upto:
                return slot
        return last


def shares(weights: Mapping[int, float], avoid_repeat: bool = False) -> dict[int, float]:
    """Return the long-run share of each slot (0..1) for the given weights.

    Without "avoid repeats" the share is weight / total.
    With "avoid repeats" the choice is a Markov chain that never picks the
    current slot again. Its stationary distribution is proportional to
    w_i * (total - w_i).
    """
    pool = {slot: float(w) for slot, w in weights.items() if w > 0}
    if not pool:
        return {}
    total = sum(pool.values())
    if avoid_repeat and len(pool) > 1:
        raw = {slot: w * (total - w) for slot, w in pool.items()}
    else:
        raw = dict(pool)
    norm = sum(raw.values())
    return {slot: v / norm for slot, v in raw.items()}
