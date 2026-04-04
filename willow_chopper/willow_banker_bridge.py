from __future__ import annotations

import queue
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

_FIRST_TREES = Path.home() / "first-try-trees"
if str(_FIRST_TREES) not in sys.path:
    sys.path.insert(0, str(_FIRST_TREES))

from bots.willow_banker import WillowBankerBot  # noqa: E402
from config import BotConfig, ColorProfile, ConfigManager  # noqa: E402


@dataclass
class WillowBankerPulseResult:
    log_count: int
    bank_triggered: bool
    messages: List[str]


class WillowBankerBridge:
    """Delegate inventory counting and banking to first-try-trees WillowBankerBot."""

    def __init__(self, cfg) -> None:
        self._bot = WillowBankerBot(config=self._load_banker_config(cfg))

    def pulse(self, threshold: int) -> WillowBankerPulseResult:
        window = self._bot._grab_window()
        log_count = self._bot._count_logs_in_window(window)
        self._bot.log(f"Willow Banker pulse count: {log_count}")

        bank_triggered = log_count >= threshold
        if bank_triggered:
            self._bot.log(f"Threshold met ({log_count} >= {threshold}) — starting banking.")
            self._bot._run_banking_if_ready()
        else:
            self._bot.log(f"Threshold not met ({log_count} < {threshold}) — resuming chopping.")

        return WillowBankerPulseResult(
            log_count=log_count,
            bank_triggered=bank_triggered,
            messages=self._drain_logs(),
        )

    def _drain_logs(self) -> List[str]:
        messages: List[str] = []
        while True:
            try:
                messages.append(self._bot.log_queue.get_nowait())
            except queue.Empty:
                return messages

    def _load_banker_config(self, cfg) -> BotConfig:
        manager = ConfigManager()
        presets = manager.config.presets
        banker_cfg = presets.get("Willow Banker")
        if banker_cfg is not None:
            return banker_cfg

        bot_cfg = BotConfig()
        bot_cfg.log_color = self._to_color_profile(cfg.log_color)
        bot_cfg.bank_booth_color = self._to_color_profile(cfg.bank_booth_color)
        bot_cfg.min_delay = cfg.loop_delay_min
        bot_cfg.max_delay = cfg.loop_delay_max
        return bot_cfg

    def _to_color_profile(self, profile) -> ColorProfile:
        return ColorProfile(
            r=profile.r,
            g=profile.g,
            b=profile.b,
            tolerance=profile.tolerance,
            enabled=profile.enabled,
        )
