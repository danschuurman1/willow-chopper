"""
One-shot banking runner for the Willow Chopper.

Adds first-try-trees to sys.path, loads the bridge config, runs one
BankerHelper cycle, then exits with code 0 (success) or 1 (failure).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Locate and inject the first-try-trees repo so we can import BankerHelper
# ---------------------------------------------------------------------------
_FIRST_TREES = Path.home() / "first-try-trees"
if str(_FIRST_TREES) not in sys.path:
    sys.path.insert(0, str(_FIRST_TREES))

from config import BotConfig, ColorProfile  # noqa: E402  (first-try-trees)
from core.color import ColorDetector         # noqa: E402
from core.mouse import MouseController       # noqa: E402
from core.screen import ScreenCapture        # noqa: E402
from bots.helpers.banker import BankerHelper  # noqa: E402

_CONFIG_PATH = Path.home() / ".willow_chopper" / "config.json"


def _profile_from_dict(d: dict) -> ColorProfile:
    return ColorProfile(
        r=int(d.get("r", 0)),
        g=int(d.get("g", 0)),
        b=int(d.get("b", 0)),
        tolerance=int(d.get("tolerance", 20)),
        enabled=bool(d.get("enabled", True)),
    )


def main() -> int:
    try:
        data = json.loads(_CONFIG_PATH.read_text())
    except Exception as exc:
        print(f"[banker_runner] Failed to load config from {_CONFIG_PATH}: {exc}")
        return 1

    cfg = BotConfig()
    for key in ("log_color", "bank_booth_color"):
        if key in data and isinstance(data[key], dict):
            setattr(cfg, key, _profile_from_dict(data[key]))

    if not cfg.bank_booth_color.enabled:
        print("[banker_runner] bank_booth_color is disabled — cannot bank.")
        return 1

    screen = ScreenCapture()
    mouse = MouseController()
    detector = ColorDetector()
    helper = BankerHelper(cfg, screen, mouse, detector)

    print("[banker_runner] Starting banking sequence...")
    success = helper.run(log_callback=print)
    print(f"[banker_runner] Banking {'succeeded' if success else 'failed'}.")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
