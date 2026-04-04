from types import SimpleNamespace
from unittest.mock import MagicMock

from willow_chopper.activity import StumpSnapshot
from willow_chopper.bot import BotState, WillowChopper


def _make_bot() -> WillowChopper:
    bot = WillowChopper.__new__(WillowChopper)
    bot._cfg = SimpleNamespace(
        loop_delay_min=0.45,
        loop_delay_max=1.10,
        stump_retry_min_seconds=10.0,
        stump_retry_max_seconds=13.0,
        no_stump_retry_min_seconds=10.0,
        no_stump_retry_max_seconds=20.0,
    )
    bot._debug = MagicMock()
    bot._activity = MagicMock()
    bot._state = BotState.WAITING_FOR_STUMP
    bot._current_search_box = (10, 20, 300, 200)
    bot._active_target = SimpleNamespace(bounds=(100, 120, 40, 50))
    bot._last_click_point = (120, 145)
    bot._stump_detected_previous_cycle = False
    bot._stump_present_on_target_click = False
    bot._stump_click_consumed_for_target = False
    bot._next_stump_retry_due = 0.0
    bot._next_no_stump_click_due = 0.0
    bot._consecutive_find_tree_failures = 0
    bot._find_and_click_tree = MagicMock(return_value=True)
    bot._schedule_stump_retry = MagicMock(return_value=11.0)
    bot._schedule_no_stump_retry = MagicMock(return_value=23.0)
    return bot


def test_first_stump_detection_clicks_immediately() -> None:
    bot = _make_bot()
    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_called_once_with(100.0)
    assert bot._stump_detected_previous_cycle is True
    assert bot._stump_click_consumed_for_target is True
    bot._activity.detect_stump.assert_called_once_with((76, 96, 88, 98))


def test_repeated_stump_detection_respects_cooldown() -> None:
    bot = _make_bot()
    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))
    bot._stump_detected_previous_cycle = True
    bot._stump_click_consumed_for_target = True
    bot._next_stump_retry_due = 105.0
    bot._next_no_stump_click_due = 200.0

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_not_called()


def test_repeated_stump_detection_clicks_after_cooldown() -> None:
    bot = _make_bot()
    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))
    bot._stump_detected_previous_cycle = True
    bot._next_stump_retry_due = 95.0

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_called_once_with(100.0)


def test_no_stump_uses_timed_retry_window() -> None:
    bot = _make_bot()
    bot._activity.detect_stump.return_value = StumpSnapshot(False, 0, (76, 96, 88, 98))
    bot._next_no_stump_click_due = 95.0

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_called_once_with(100.0)


def test_failed_retry_reschedules_without_loop_spam() -> None:
    bot = _make_bot()
    bot._activity.detect_stump.return_value = StumpSnapshot(False, 0, (76, 96, 88, 98))
    bot._find_and_click_tree.return_value = False
    bot._next_no_stump_click_due = 95.0

    bot._handle_waiting_for_stump(100.0)

    assert bot._next_no_stump_click_due == 123.0


def test_search_box_prefers_active_window_each_cycle() -> None:
    bot = _make_bot()
    bot._active_window_region = MagicMock(return_value=(1, 2, 3, 4))
    bot._screen = MagicMock()

    assert bot._resolve_search_box() == (1, 2, 3, 4)


def test_stump_region_uses_previous_target_bounds_with_padding() -> None:
    bot = _make_bot()

    assert bot._stump_search_region() == (76, 96, 88, 98)


def test_retry_click_does_not_clear_previous_stump_state() -> None:
    bot = _make_bot()
    bot._find_and_click_tree = WillowChopper._find_and_click_tree.__get__(bot, WillowChopper)
    bot.scan_for_logs = MagicMock(return_value=SimpleNamespace(
        log_count=1,
        target=SimpleNamespace(
            click_point=(140, 150),
            centroid=(135, 145),
            area=500,
            bounds=(110, 120, 30, 30),
        ),
    ))
    bot._cfg.dry_run = True
    bot._stump_detected_previous_cycle = True
    bot._activity.detect_stump.return_value = StumpSnapshot(False, 0, (86, 96, 78, 78))

    assert bot._find_and_click_tree(100.0) is True
    assert bot._stump_detected_previous_cycle is False
    assert bot._stump_present_on_target_click is False
    assert bot._stump_click_consumed_for_target is False


def test_existing_stump_on_target_does_not_trigger_immediate_click() -> None:
    # Stump was already present when we clicked the tree. The click should only
    # fire after the cooldown expires — NOT immediately on first detection.
    bot = _make_bot()
    bot._stump_present_on_target_click = True
    bot._stump_click_consumed_for_target = True
    bot._next_stump_retry_due = 200.0  # cooldown has not expired yet
    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_not_called()


def test_single_false_frame_does_not_rearm_immediate_stump_click() -> None:
    bot = _make_bot()
    bot._stump_click_consumed_for_target = True
    bot._next_stump_retry_due = 200.0
    bot._activity.detect_stump.return_value = StumpSnapshot(False, 0, (76, 96, 88, 98))
    bot._next_no_stump_click_due = 200.0

    bot._handle_waiting_for_stump(100.0)
    bot._find_and_click_tree.assert_not_called()

    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))
    bot._handle_waiting_for_stump(101.0)

    bot._find_and_click_tree.assert_not_called()


# ---------------------------------------------------------------------------
# Fix 1 — stump_present_on_target_click retry path
# ---------------------------------------------------------------------------

def test_stump_present_at_click_triggers_retry_after_cooldown() -> None:
    # When a stump was already visible at click time, a new click should fire
    # once the normal stump-retry cooldown expires — bot must not idle forever.
    bot = _make_bot()
    bot._stump_present_on_target_click = True
    bot._stump_click_consumed_for_target = True
    bot._next_stump_retry_due = 95.0  # cooldown expired
    bot._activity.detect_stump.return_value = StumpSnapshot(True, 12, (76, 96, 88, 98))

    bot._handle_waiting_for_stump(100.0)

    bot._find_and_click_tree.assert_called_once_with(100.0)


# ---------------------------------------------------------------------------
# Fix 2 — degenerate stump region fallback
# ---------------------------------------------------------------------------

def test_degenerate_stump_region_falls_back_to_click_point() -> None:
    # Active target above the search box top causes the padded region to clamp
    # to 1 px tall — bot must fall back to the last-click-point box instead.
    bot = _make_bot()
    bot._current_search_box = (0, 100, 300, 200)
    bot._active_target = SimpleNamespace(bounds=(50, 60, 40, 5))
    # _last_click_point = (120, 145) from _make_bot(), well inside search box

    region = bot._stump_search_region()

    assert region[2] >= 8, f"width {region[2]} is degenerate"
    assert region[3] >= 8, f"height {region[3]} is degenerate"


# ---------------------------------------------------------------------------
# Fix 3 — consecutive find-tree failures reset to FIND_TREE
# ---------------------------------------------------------------------------

def test_consecutive_find_failures_reset_to_find_tree() -> None:
    # If the bot cannot find a tree on 4 consecutive trigger attempts it must
    # reset to FIND_TREE rather than idle in WAITING_FOR_STUMP forever.
    bot = _make_bot()
    bot._find_and_click_tree = MagicMock(return_value=False)
    bot._next_no_stump_click_due = 95.0

    for _ in range(4):
        bot._trigger_tree_click(100.0, "_next_no_stump_click_due", bot._schedule_no_stump_retry)

    assert bot._state is BotState.FIND_TREE


def test_find_success_resets_consecutive_failure_counter() -> None:
    # A successful tree click must clear the failure counter so a later
    # failure streak starts fresh.
    bot = _make_bot()
    bot._consecutive_find_tree_failures = 3
    bot._find_and_click_tree = MagicMock(return_value=True)

    bot._trigger_tree_click(100.0, "_next_stump_retry_due", bot._schedule_stump_retry)

    assert bot._consecutive_find_tree_failures == 0
