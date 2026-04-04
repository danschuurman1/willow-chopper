from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


CONFIG_DIR = Path.home() / ".willow_chopper"
CONFIG_PATH = CONFIG_DIR / "config.json"


@dataclass
class ColorProfile:
    r: int = 0
    g: int = 255
    b: int = 255
    tolerance: int = 18
    enabled: bool = True


@dataclass
class SearchRegion:
    left: int = 0
    top: int = 0
    width: int = 0
    height: int = 0


@dataclass
class WillowChopperConfig:
    log_color: ColorProfile = field(default_factory=ColorProfile)
    tree_color: ColorProfile = field(default_factory=ColorProfile)
    stump_color: ColorProfile = field(default_factory=lambda: ColorProfile(enabled=False))
    stump_color2: ColorProfile = field(default_factory=lambda: ColorProfile(enabled=False))
    bank_booth_color: ColorProfile = field(default_factory=lambda: ColorProfile(enabled=False))
    min_blob_area: int = 35
    click_padding: int = 4
    loop_delay_min: float = 0.45
    loop_delay_max: float = 1.10
    stump_retry_min_seconds: float = 10.0
    stump_retry_max_seconds: float = 13.0
    no_stump_retry_min_seconds: float = 20.0
    no_stump_retry_max_seconds: float = 25.0
    inv_pulse_min: float = 10.0
    inv_pulse_max: float = 15.0
    dry_run: bool = False
    debug_enabled: bool = True
    debug_save_frames: bool = False
    search_region: SearchRegion = field(default_factory=SearchRegion)


def _color_from_dict(data: dict) -> ColorProfile:
    return ColorProfile(**{k: v for k, v in data.items() if k in ColorProfile.__dataclass_fields__})


def _region_from_dict(data: dict) -> SearchRegion:
    return SearchRegion(**{k: v for k, v in data.items() if k in SearchRegion.__dataclass_fields__})


def _config_from_dict(data: dict) -> WillowChopperConfig:
    cfg = WillowChopperConfig()
    for key, value in data.items():
        if key in {"log_color", "tree_color", "stump_color", "stump_color2", "bank_booth_color"} and isinstance(value, dict):
            setattr(cfg, key, _color_from_dict(value))
        elif key == "search_region" and isinstance(value, dict):
            cfg.search_region = _region_from_dict(value)
        elif hasattr(cfg, key):
            setattr(cfg, key, value)
    return cfg


class ConfigManager:
    def __init__(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        self.config = self.load()

    def load(self) -> WillowChopperConfig:
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text())
                return _config_from_dict(data)
            except Exception:
                pass
        cfg = WillowChopperConfig()
        CONFIG_PATH.write_text(json.dumps(asdict(cfg), indent=2))
        return cfg

    def save(self) -> None:
        CONFIG_PATH.write_text(json.dumps(asdict(self.config), indent=2))
