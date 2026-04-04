from __future__ import annotations

from typing import Tuple

import cv2
import mss
import numpy as np


class ScreenCapture:
    """Screen capture wrapper for logical-coordinate regions."""

    def __init__(self) -> None:
        self._sct = mss.mss()

    def grab(self, region: Tuple[int, int, int, int]) -> np.ndarray:
        monitor = {
            "left": int(region[0]),
            "top": int(region[1]),
            "width": int(region[2]),
            "height": int(region[3]),
        }
        raw = self._sct.grab(monitor)
        frame = np.array(raw)[:, :, :3]
        physical_height, physical_width = frame.shape[:2]
        if physical_width != region[2] or physical_height != region[3]:
            frame = cv2.resize(frame, (region[2], region[3]), interpolation=cv2.INTER_AREA)
        return frame

    def primary_monitor_region(self) -> Tuple[int, int, int, int]:
        monitor = self._sct.monitors[1]
        return monitor["left"], monitor["top"], monitor["width"], monitor["height"]

    def pixel_color(self, x: int, y: int) -> Tuple[int, int, int]:
        frame = self.grab((x, y, 1, 1))
        b, g, r = int(frame[0, 0, 0]), int(frame[0, 0, 1]), int(frame[0, 0, 2])
        return r, g, b
