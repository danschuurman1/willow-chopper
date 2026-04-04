from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

from willow_chopper.config import ColorProfile


@dataclass
class DetectedLog:
    contour: np.ndarray
    centroid: Tuple[int, int]
    bounds: Tuple[int, int, int, int]
    area: int
    click_point: Tuple[int, int]


class FullScreenLogFinder:
    """Detect matching color regions anywhere inside the configured search region."""

    def __init__(self, profile: ColorProfile, min_blob_area: int = 35, click_padding: int = 4) -> None:
        self._profile = profile
        self._min_blob_area = min_blob_area
        self._click_padding = click_padding

    def find_logs(
        self,
        frame: np.ndarray,
        region_offset: Tuple[int, int] = (0, 0),
    ) -> List[DetectedLog]:
        mask = self._build_mask(frame)
        mask = self._clean_mask(mask)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        results: List[DetectedLog] = []
        for contour in contours:
            area = int(cv2.contourArea(contour))
            if area < self._min_blob_area:
                continue

            moments = cv2.moments(contour)
            if not moments["m00"]:
                continue

            cx = int(moments["m10"] / moments["m00"])
            cy = int(moments["m01"] / moments["m00"])
            x, y, w, h = cv2.boundingRect(contour)
            click_point = self._random_point_in_contour(contour, x, y, w, h)
            if click_point is None:
                continue

            results.append(
                DetectedLog(
                    contour=contour,
                    centroid=(cx + region_offset[0], cy + region_offset[1]),
                    bounds=(x + region_offset[0], y + region_offset[1], w, h),
                    area=area,
                    click_point=(click_point[0] + region_offset[0], click_point[1] + region_offset[1]),
                )
            )
        return results

    def choose_target(
        self,
        logs: Sequence[DetectedLog],
        anchor: Optional[Tuple[int, int]] = None,
    ) -> Optional[DetectedLog]:
        if not logs:
            return None
        if anchor is None:
            return random.choice(list(logs))

        def score(item: DetectedLog) -> float:
            dx = item.centroid[0] - anchor[0]
            dy = item.centroid[1] - anchor[1]
            distance = max(abs(dx), abs(dy))
            return distance + random.uniform(0.0, 18.0)

        return min(logs, key=score)

    def _build_mask(self, frame: np.ndarray) -> np.ndarray:
        arr = frame.astype(np.int32)
        b = arr[:, :, 0]
        g = arr[:, :, 1]
        r = arr[:, :, 2]
        dist = np.sqrt(
            (r - self._profile.r) ** 2 +
            (g - self._profile.g) ** 2 +
            (b - self._profile.b) ** 2
        )
        return (dist <= self._profile.tolerance).astype(np.uint8) * 255

    def _clean_mask(self, mask: np.ndarray) -> np.ndarray:
        kernel = np.ones((3, 3), dtype=np.uint8)
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        return cv2.dilate(opened, kernel, iterations=1)

    def _random_point_in_contour(
        self,
        contour: np.ndarray,
        x: int,
        y: int,
        w: int,
        h: int,
    ) -> Optional[Tuple[int, int]]:
        local_mask = np.zeros((h, w), dtype=np.uint8)
        shifted = contour.copy()
        shifted[:, 0, 0] -= x
        shifted[:, 0, 1] -= y
        cv2.drawContours(local_mask, [shifted], contourIdx=-1, color=255, thickness=-1)

        if self._click_padding > 0:
            distance = cv2.distanceTransform(local_mask, cv2.DIST_L2, 3)
            valid = np.argwhere(distance >= self._click_padding)
        else:
            valid = np.argwhere(local_mask > 0)

        if len(valid) == 0:
            valid = np.argwhere(local_mask > 0)
        if len(valid) == 0:
            return None

        if self._click_padding > 0:
            scored = sorted(
                valid.tolist(),
                key=lambda p: float(distance[p[0], p[1]]),
                reverse=True,
            )
        else:
            scored = valid.tolist()

        # Prefer the safest interior points while keeping randomness.
        safe_pool = scored[: max(1, min(24, len(scored) // 3 or 1))]
        chosen = random.choice(safe_pool)
        local_y, local_x = int(chosen[0]), int(chosen[1])
        return x + local_x, y + local_y
