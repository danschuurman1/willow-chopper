from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np


class DebugLogger:
    def __init__(self, enabled: bool = True, save_frames: bool = False) -> None:
        self._enabled = enabled
        self._save_frames = save_frames
        root = Path.home() / ".willow_chopper" / "logs"
        root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self._session_dir = root / stamp
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._log_path = self._session_dir / "events.log"

    @property
    def session_dir(self) -> Path:
        return self._session_dir

    def log(self, event: str, **fields: Any) -> None:
        if not self._enabled:
            return
        payload = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "event": event,
            **fields,
        }
        line = json.dumps(payload, sort_keys=True)
        print(line, flush=True)
        with self._log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def save_frame(self, name: str, frame: np.ndarray) -> None:
        if not (self._enabled and self._save_frames):
            return
        path = self._session_dir / f"{name}.png"
        cv2.imwrite(str(path), frame)
