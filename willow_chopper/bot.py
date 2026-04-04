from __future__ import annotations

import random
import subprocess
import time
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, Tuple

from willow_chopper.activity import StumpMonitor
from willow_chopper.config import ConfigManager
from willow_chopper.debug import DebugLogger
from willow_chopper.mouse import MouseController
from willow_chopper.screen import ScreenCapture
from willow_chopper.vision import DetectedLog, FullScreenLogFinder
from willow_chopper.willow_banker_bridge import WillowBankerBridge


# Approximate pixels per RuneLite tile at default zoom (fixed or standard resizable).
_TILE_PX = 32
# Search radius: scan this many tiles in each direction around the player (screen center).
_SEARCH_TILES = 4
_STUMP_REGION_PADDING = 24
_STUMP_REGION_MIN_SIZE = 64


@dataclass
class ScanResult:
    log_count: int
    target: Optional[DetectedLog]


class BotState(Enum):
    FIND_TREE = auto()
    WAITING_FOR_STUMP = auto()


_INVENTORY_FULL_THRESHOLD = 27


class WillowChopper:
    """Standalone tree chopper driven by tree and stump color detection."""

    def __init__(self) -> None:
        self._cfg = ConfigManager().config
        self._screen = ScreenCapture()
        self._mouse = MouseController()
        self._debug = DebugLogger(
            enabled=self._cfg.debug_enabled,
            save_frames=self._cfg.debug_save_frames,
        )
        self._activity = StumpMonitor(self._screen, self._cfg)
        self._banker_bridge = WillowBankerBridge(self._cfg)
        self._finder = FullScreenLogFinder(
            profile=self._cfg.tree_color,
            min_blob_area=self._cfg.min_blob_area,
            click_padding=self._cfg.click_padding,
        )
        self._state = BotState.FIND_TREE
        self._active_target: Optional[DetectedLog] = None
        self._current_search_box: Optional[Tuple[int, int, int, int]] = None
        self._last_click_point: Optional[Tuple[int, int]] = None
        self._stump_detected_previous_cycle = False
        self._stump_present_on_target_click = False
        self._stump_click_consumed_for_target = False
        self._last_stump_click_timestamp = 0.0
        self._next_stump_retry_due = 0.0
        self._next_no_stump_click_due = 0.0
        self._consecutive_find_tree_failures: int = 0
        self._next_inv_pulse_due: float = 0.0
        self._debug.log(
            "startup",
            dry_run=self._cfg.dry_run,
            debug_session=str(self._debug.session_dir),
            stump_enabled=self._cfg.stump_color.enabled or self._cfg.stump_color2.enabled,
            tree_enabled=self._cfg.tree_color.enabled,
            search_region=self._cfg.search_region.__dict__,
        )

    def run(self) -> None:
        self._debug.log("run_started")
        try:
            while True:
                self.run_once()
                time.sleep(self._loop_delay())
        except KeyboardInterrupt:
            self._debug.log("run_stopped")

    def run_once(self) -> None:
        self._current_search_box = self._resolve_search_box()
        now = time.monotonic()

        # Inventory pulse fires in all states using WillowBankerBot and
        # returns early when a banking cycle was triggered.
        if self._check_inventory_pulse(now):
            return

        if self._state is BotState.FIND_TREE:
            self._find_and_click_tree(now)
        else:
            self._handle_waiting_for_stump(now)

    def scan_for_logs(self) -> ScanResult:
        search_box = self._tile_search_box()
        frame = self._screen.grab(search_box)
        logs = self._finder.find_logs(frame, region_offset=(search_box[0], search_box[1]))
        anchor = self._screen_center(search_box)
        target = self._finder.choose_target(logs, anchor=anchor)
        self._debug.log(
            "scan_complete",
            search_box=search_box,
            candidate_count=len(logs),
            target_centroid=target.centroid if target else None,
        )
        if target is None:
            self._debug.save_frame("scan_no_target", frame)
        return ScanResult(log_count=len(logs), target=target)

    def _resolve_search_box(self) -> Tuple[int, int, int, int]:
        active_window = self._active_window_region()
        if active_window is not None:
            return active_window
        region = self._cfg.search_region
        if region.width > 0 and region.height > 0:
            return (region.left, region.top, region.width, region.height)
        return self._screen.primary_monitor_region()

    def _active_window_region(self) -> Optional[Tuple[int, int, int, int]]:
        script = (
            'tell application "System Events" to tell (first process whose frontmost is true) '
            'to get {position, size} of window 1'
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
        except Exception:
            return None
        if result.returncode != 0:
            return None
        try:
            left, top, width, height = [int(value.strip()) for value in result.stdout.strip().split(",")]
        except ValueError:
            return None
        if width <= 0 or height <= 0:
            return None
        return (left, top, width, height)

    def _screen_center(self, region: Tuple[int, int, int, int]) -> Tuple[int, int]:
        left, top, width, height = region
        return left + width // 2, top + height // 2

    def _tile_search_box(self) -> Tuple[int, int, int, int]:
        """Return a box covering _SEARCH_TILES tiles in each direction around screen center."""
        full = self._resolve_search_box()
        cx, cy = self._screen_center(full)
        half = _TILE_PX * _SEARCH_TILES
        win_left, win_top, win_w, win_h = full
        left = max(win_left, cx - half)
        top = max(win_top, cy - half)
        right = min(win_left + win_w, cx + half)
        bottom = min(win_top + win_h, cy + half)
        return (left, top, right - left, bottom - top)

    def _find_and_click_tree(self, now: float) -> bool:
        result = self.scan_for_logs()
        if result.target is None:
            self._debug.log("find_tree_none")
            return False

        chosen = result.target
        self._debug.log(
            "tree_selected",
            candidate_count=result.log_count,
            click_point=chosen.click_point,
            centroid=chosen.centroid,
            area=chosen.area,
        )
        if self._cfg.dry_run:
            self._debug.log("click_skipped_dry_run", click_point=chosen.click_point)
        else:
            self._mouse.move_and_click(chosen.click_point)
        self._active_target = chosen
        self._last_click_point = chosen.click_point
        initial_stump_snapshot = self._activity.detect_stump(self._stump_search_region())
        self._stump_present_on_target_click = initial_stump_snapshot.detected
        self._stump_click_consumed_for_target = initial_stump_snapshot.detected
        self._last_stump_click_timestamp = now
        self._next_stump_retry_due = now + self._schedule_stump_retry()
        self._next_no_stump_click_due = now + self._schedule_no_stump_retry()
        self._stump_detected_previous_cycle = initial_stump_snapshot.detected
        self._state = BotState.WAITING_FOR_STUMP
        self._debug.log(
            "state_transition",
            new_state=self._state.name,
            stump_present_on_target_click=self._stump_present_on_target_click,
            stump_retry_seconds=round(self._next_stump_retry_due - now, 2),
            no_stump_retry_seconds=round(self._next_no_stump_click_due - now, 2),
        )
        return True

    def _handle_waiting_for_stump(self, now: float) -> None:
        if self._current_search_box is None:
            self._state = BotState.FIND_TREE
            self._debug.log("state_transition", new_state=self._state.name, reason="invalid_search_box")
            return

        stump_region = self._stump_search_region()
        snapshot = self._activity.detect_stump(stump_region)
        self._debug.log(
            "stump_scan",
            state=self._state.name,
            detected=snapshot.detected,
            matched_pixels=snapshot.matched_pixels,
            region=snapshot.region,
        )

        if snapshot.detected:
            self._stump_detected_previous_cycle = True
            if not self._stump_present_on_target_click and not self._stump_click_consumed_for_target:
                self._stump_click_consumed_for_target = True
                self._debug.log("stump_first_detected", action="immediate_click")
                self._trigger_tree_click(now, due_attr="_next_stump_retry_due", scheduler=self._schedule_stump_retry)
                return
            if (
                not self._stump_present_on_target_click
                and self._stump_click_consumed_for_target
                and now >= self._next_stump_retry_due
            ):
                self._debug.log("stump_retry_due", action="cooldown_click")
                self._trigger_tree_click(now, due_attr="_next_stump_retry_due", scheduler=self._schedule_stump_retry)
                return
            if now >= self._next_stump_retry_due:
                self._debug.log("stump_present_at_click_retry", action="cooldown_click")
                self._trigger_tree_click(now, due_attr="_next_stump_retry_due", scheduler=self._schedule_stump_retry)
                return
            return

        if now >= self._next_no_stump_click_due:
            self._debug.log("no_stump_retry_due", action="timed_click")
            self._trigger_tree_click(now, due_attr="_next_no_stump_click_due", scheduler=self._schedule_no_stump_retry)

    # ------------------------------------------------------------------
    # Inventory pulse
    # ------------------------------------------------------------------

    def _check_inventory_pulse(self, now: float) -> bool:
        if now < self._next_inv_pulse_due:
            return False
        self._next_inv_pulse_due = now + random.uniform(
            self._cfg.inv_pulse_min, self._cfg.inv_pulse_max
        )

        result = self._banker_bridge.pulse(_INVENTORY_FULL_THRESHOLD)
        for message in result.messages:
            self._debug.log("willow_banker", message=message)
        self._debug.log(
            "inv_pulse",
            log_count=result.log_count,
            threshold=_INVENTORY_FULL_THRESHOLD,
            bank_triggered=result.bank_triggered,
        )

        if result.bank_triggered:
            self._debug.log(
                "state_transition",
                new_state=BotState.FIND_TREE.name,
                reason="inventory_full",
                log_count=result.log_count,
            )
            self._reset_to_find_tree()
            return True
        return False

    def _reset_to_find_tree(self) -> None:
        self._state = BotState.FIND_TREE
        self._active_target = None
        self._last_click_point = None
        self._stump_detected_previous_cycle = False
        self._stump_present_on_target_click = False
        self._stump_click_consumed_for_target = False
        self._consecutive_find_tree_failures = 0

    def _trigger_tree_click(self, now: float, due_attr: str, scheduler) -> None:
        if self._find_and_click_tree(now):
            self._consecutive_find_tree_failures = 0
            return
        self._consecutive_find_tree_failures += 1
        if self._consecutive_find_tree_failures >= 4:
            self._debug.log(
                "state_transition",
                new_state=BotState.FIND_TREE.name,
                reason="consecutive_find_failures",
            )
            self._reset_to_find_tree()
            return
        setattr(self, due_attr, now + scheduler())

    def _stump_search_region(self) -> Tuple[int, int, int, int]:
        if self._active_target is not None:
            left, top, width, height = self._active_target.bounds
            pad = _STUMP_REGION_PADDING
            local_left = left - pad
            local_top = top - pad
            local_width = width + (pad * 2)
            local_height = height + (pad * 2)
        elif self._last_click_point is not None:
            x, y = self._last_click_point
            half = _STUMP_REGION_MIN_SIZE // 2
            local_left = x - half
            local_top = y - half
            local_width = _STUMP_REGION_MIN_SIZE
            local_height = _STUMP_REGION_MIN_SIZE
        else:
            return self._current_search_box or self._resolve_search_box()

        bounds_box = self._current_search_box or self._resolve_search_box()
        clamped = self._clamp_region_to_box(
            (local_left, local_top, local_width, local_height),
            bounds_box,
        )
        if clamped[2] < 8 or clamped[3] < 8:
            if self._last_click_point is not None:
                x, y = self._last_click_point
                half = _STUMP_REGION_MIN_SIZE // 2
                return self._clamp_region_to_box(
                    (x - half, y - half, _STUMP_REGION_MIN_SIZE, _STUMP_REGION_MIN_SIZE),
                    bounds_box,
                )
        return clamped

    def _clamp_region_to_box(
        self,
        region: Tuple[int, int, int, int],
        bounds: Tuple[int, int, int, int],
    ) -> Tuple[int, int, int, int]:
        left, top, width, height = region
        bound_left, bound_top, bound_width, bound_height = bounds
        right = left + width
        bottom = top + height
        bound_right = bound_left + bound_width
        bound_bottom = bound_top + bound_height

        clamped_left = max(left, bound_left)
        clamped_top = max(top, bound_top)
        clamped_right = min(right, bound_right)
        clamped_bottom = min(bottom, bound_bottom)

        return (
            clamped_left,
            clamped_top,
            max(1, clamped_right - clamped_left),
            max(1, clamped_bottom - clamped_top),
        )

    def _loop_delay(self) -> float:
        if self._state is BotState.FIND_TREE:
            return random.uniform(self._cfg.loop_delay_min, self._cfg.loop_delay_max)
        return random.uniform(0.12, 0.22)

    def _schedule_stump_retry(self) -> float:
        return random.uniform(self._cfg.stump_retry_min_seconds, self._cfg.stump_retry_max_seconds)

    def _schedule_no_stump_retry(self) -> float:
        return random.uniform(self._cfg.no_stump_retry_min_seconds, self._cfg.no_stump_retry_max_seconds)
