from __future__ import annotations

from typing import List, Tuple

import cv2
import numpy as np

from willow_chopper.config import ColorProfile, SearchRegion
from willow_chopper.screen import ScreenCapture


# Inventory panel offset from the RuneLite client origin — matches BankerHelper
INVENTORY_REGION_CLIENT = (548, 205, 186, 253)  # x, y, w, h


class InventoryAuditor:
    """Count willow log items visible in the RuneLite inventory panel."""

    def __init__(
        self,
        screen: ScreenCapture,
        profile: ColorProfile,
        search_region: SearchRegion,
    ) -> None:
        self._screen = screen
        self._profile = profile
        self._search_region = search_region

    def audit(self) -> int:
        """Return the number of log-colored blobs detected in the inventory grid."""
        ox, oy = self._client_origin()
        ix, iy, iw, ih = INVENTORY_REGION_CLIENT
        frame = self._screen.grab((ox + ix, oy + iy, iw, ih))

        raw_mask = self._log_mask(frame)
        merged = self._merge_mask(raw_mask, iw, ih)

        x_counts = merged.sum(axis=0)
        y_counts = merged.sum(axis=1)

        col_bands = self._top_bands(
            self._find_bands(
                x_counts,
                gap=max(2, iw // 70),
                min_span=max(6, iw // 28),
                min_mass=max(12, ih // 4),
            ),
            x_counts,
            limit=4,
        )
        row_bands = self._top_bands(
            self._find_bands(
                y_counts,
                gap=max(2, ih // 90),
                min_span=max(6, ih // 40),
                min_mass=max(12, iw // 5),
            ),
            y_counts,
            limit=7,
        )

        count = 0
        for y0, y1 in row_bands:
            for x0, x1 in col_bands:
                if int(np.sum(raw_mask[y0 : y1 + 1, x0 : x1 + 1])) > 0:
                    count += 1
        return count

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _client_origin(self) -> Tuple[int, int]:
        sr = self._search_region
        if sr.width > 0 and sr.height > 0:
            return sr.left, sr.top
        return 0, 0

    def _log_mask(self, img: np.ndarray) -> np.ndarray:
        arr = img.astype(np.int32)
        b = arr[:, :, 0]
        g = arr[:, :, 1]
        r = arr[:, :, 2]
        dist = np.sqrt(
            (r - self._profile.r) ** 2
            + (g - self._profile.g) ** 2
            + (b - self._profile.b) ** 2
        )
        return dist <= self._profile.tolerance

    def _merge_mask(self, mask: np.ndarray, iw: int, ih: int) -> np.ndarray:
        kx = _odd(max(5, int(round(iw / 12))))
        ky = _odd(max(5, int(round(ih / 18))))
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))
        return cv2.dilate(mask.astype(np.uint8), kernel, iterations=1) > 0

    def _find_bands(
        self, counts: np.ndarray, gap: int, min_span: int, min_mass: int
    ) -> List[Tuple[int, int]]:
        idx = np.where(counts > 0)[0]
        if len(idx) == 0:
            return []
        bands: List[Tuple[int, int]] = []
        start = end = int(idx[0])
        for v in idx[1:]:
            v = int(v)
            if v <= end + gap + 1:
                end = v
            else:
                if (end - start + 1) >= min_span and int(np.sum(counts[start : end + 1])) >= min_mass:
                    bands.append((start, end))
                start = end = v
        if (end - start + 1) >= min_span and int(np.sum(counts[start : end + 1])) >= min_mass:
            bands.append((start, end))
        return bands

    def _top_bands(
        self,
        bands: List[Tuple[int, int]],
        counts: np.ndarray,
        limit: int,
    ) -> List[Tuple[int, int]]:
        if len(bands) <= limit:
            return bands
        ranked = sorted(
            bands,
            key=lambda b: int(np.sum(counts[b[0] : b[1] + 1])),
            reverse=True,
        )
        return sorted(ranked[:limit])


def _odd(value: int) -> int:
    return value if value % 2 == 1 else value + 1
