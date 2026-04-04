from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import numpy as np

from willow_chopper.config import ColorProfile, WillowChopperConfig
from willow_chopper.screen import ScreenCapture


@dataclass
class StumpSnapshot:
    detected: bool
    matched_pixels: int
    region: Tuple[int, int, int, int]


class StumpMonitor:
    def __init__(self, screen: ScreenCapture, cfg: WillowChopperConfig) -> None:
        self._screen = screen
        self._cfg = cfg

    def detect_stump(self, search_box: Tuple[int, int, int, int]) -> StumpSnapshot:
        frame = self._screen.grab(search_box)
        matches = 0
        if self._cfg.stump_color.enabled:
            matches += _count_matching_pixels(frame, self._cfg.stump_color)
        if self._cfg.stump_color2.enabled:
            matches += _count_matching_pixels(frame, self._cfg.stump_color2)

        if self._cfg.debug_enabled:
            print(f"[stump_debug] region={search_box} matches={matches}")

        return StumpSnapshot(
            detected=matches >= 6,
            matched_pixels=matches,
            region=search_box,
        )


def _count_matching_pixels(frame: np.ndarray, profile: ColorProfile) -> int:
    arr = frame.astype(np.int32)
    b = arr[:, :, 0]
    g = arr[:, :, 1]
    r = arr[:, :, 2]
    dist = np.sqrt(
        (r - profile.r) ** 2 +
        (g - profile.g) ** 2 +
        (b - profile.b) ** 2
    )
    return int(np.sum(dist <= profile.tolerance))
