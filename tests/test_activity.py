import numpy as np
from typing import Tuple

from willow_chopper.activity import StumpMonitor
from willow_chopper.config import ColorProfile, WillowChopperConfig


class FakeScreen:
    def __init__(self, color: Tuple[int, int, int], size: Tuple[int, int]):
        self._frame = np.full((size[1], size[0], 3), color, dtype=np.uint8)

    def grab(self, region):
        return self._frame


def test_detect_stump_returns_true_when_color_matches() -> None:
    cfg = WillowChopperConfig()
    cfg.stump_color = ColorProfile(r=10, g=20, b=30, tolerance=0, enabled=True)
    screen = FakeScreen((30, 20, 10), (10, 10))
    monitor = StumpMonitor(screen, cfg)
    snapshot = monitor.detect_stump((0, 0, 10, 10))
    assert snapshot.detected
    assert snapshot.matched_pixels == 100


def test_detect_stump_returns_false_when_color_off() -> None:
    cfg = WillowChopperConfig()
    cfg.stump_color = ColorProfile(r=200, g=200, b=200, tolerance=5, enabled=True)
    screen = FakeScreen((10, 10, 10), (10, 10))
    monitor = StumpMonitor(screen, cfg)
    snapshot = monitor.detect_stump((0, 0, 10, 10))
    assert not snapshot.detected
    assert snapshot.matched_pixels == 0
