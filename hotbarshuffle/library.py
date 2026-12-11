"""A local library of block names, learned from the hotbar icons.

The user names a block once. After that, the app recognizes the same
icon in any slot. The library keeps only small 16 x 16 samples of the
icons from the user's own screen.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from hotbarshuffle.vision import ICON_GRID, fingerprint_distance

MATCH_DISTANCE = 12.0  # mean color difference that still counts as the same block
SAME_ENTRY_DISTANCE = 6.0  # a new sample this close replaces the old sample


@dataclass
class Entry:
    name: str
    fingerprint: np.ndarray  # (16, 16, 3) uint8


class Library:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.entries: list[Entry] = []

    # -- lookup ---------------------------------------------------------------

    def match(self, fp: np.ndarray) -> tuple[str, float] | None:
        best: tuple[str, float] | None = None
        for e in self.entries:
            d = fingerprint_distance(fp, e.fingerprint)
            if d <= MATCH_DISTANCE and (best is None or d < best[1]):
                best = (e.name, d)
        return best

    def names(self) -> list[str]:
        return sorted({e.name for e in self.entries}, key=str.lower)

    # -- changes --------------------------------------------------------------

    def learn(self, name: str, fp: np.ndarray) -> None:
        """Store `fp` under `name`. An empty name removes the matching sample."""
        name = name.strip()
        close = [e for e in self.entries if fingerprint_distance(fp, e.fingerprint) <= SAME_ENTRY_DISTANCE]
        for e in close:
            self.entries.remove(e)
        if name:
            self.entries.append(Entry(name, fp.copy()))
        self.save()

    def rename(self, old: str, new: str) -> None:
        new = new.strip()
        for e in self.entries:
            if e.name == old:
                e.name = new
        self.entries = [e for e in self.entries if e.name]
        self.save()

    def remove_name(self, name: str) -> None:
        self.entries = [e for e in self.entries if e.name != name]
        self.save()

    def samples(self, name: str) -> list[np.ndarray]:
        return [e.fingerprint for e in self.entries if e.name == name]

    # -- storage --------------------------------------------------------------

    @classmethod
    def load(cls, path: Path) -> Library:
        lib = cls(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return lib
        for item in data.get("entries", []) if isinstance(data, dict) else []:
            try:
                raw = base64.b64decode(item["fp"])
                fp = np.frombuffer(raw, np.uint8).reshape(ICON_GRID, ICON_GRID, 3).copy()
                name = str(item["name"]).strip()
            except (KeyError, ValueError, TypeError):
                continue
            if name:
                lib.entries.append(Entry(name, fp))
        return lib

    def save(self) -> None:
        if self.path is None:
            return
        data = {
            "version": 1,
            "entries": [
                {"name": e.name, "fp": base64.b64encode(e.fingerprint.tobytes()).decode("ascii")}
                for e in self.entries
            ],
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, self.path)
