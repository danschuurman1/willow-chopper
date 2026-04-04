import numpy as np
import cv2

from willow_chopper.config import ColorProfile
from willow_chopper.vision import FullScreenLogFinder


def test_finds_multiple_logs_across_full_frame() -> None:
    frame = np.zeros((200, 300, 3), dtype=np.uint8)
    color = (255, 255, 0)

    frame[20:60, 30:80] = color
    frame[110:150, 180:250] = color

    finder = FullScreenLogFinder(ColorProfile(r=0, g=255, b=255, tolerance=5), min_blob_area=20)
    logs = finder.find_logs(frame)

    assert len(logs) == 2
    assert all(log.area >= 20 for log in logs)


def test_random_click_point_stays_inside_detected_bounds() -> None:
    frame = np.zeros((120, 120, 3), dtype=np.uint8)
    frame[25:90, 35:95] = (255, 255, 0)

    finder = FullScreenLogFinder(ColorProfile(r=0, g=255, b=255, tolerance=5), min_blob_area=20)
    logs = finder.find_logs(frame)

    assert len(logs) == 1
    x, y, w, h = logs[0].bounds
    click_x, click_y = logs[0].click_point
    assert x <= click_x < x + w
    assert y <= click_y < y + h


def test_random_click_point_prefers_deeper_interior_pixels() -> None:
    frame = np.zeros((120, 120, 3), dtype=np.uint8)
    frame[25:90, 35:95] = (255, 255, 0)

    finder = FullScreenLogFinder(ColorProfile(r=0, g=255, b=255, tolerance=5), min_blob_area=20)
    logs = finder.find_logs(frame)

    assert len(logs) == 1
    x, y, w, h = logs[0].bounds
    contour = logs[0].contour
    local_mask = np.zeros((h, w), dtype=np.uint8)
    shifted = contour.copy()
    shifted[:, 0, 0] -= x
    shifted[:, 0, 1] -= y
    cv2.drawContours(local_mask, [shifted], contourIdx=-1, color=255, thickness=-1)
    distance = cv2.distanceTransform(local_mask, cv2.DIST_L2, 3)
    click_x, click_y = logs[0].click_point
    assert distance[click_y - y, click_x - x] >= finder._click_padding
