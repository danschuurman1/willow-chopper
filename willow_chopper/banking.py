from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Optional


_RUNNER_SCRIPT = Path(__file__).parent / "banker_runner.py"
_DEFAULT_TIMEOUT = 120.0


class BankingRunner:
    """
    Manages a one-shot banking subprocess (banker_runner.py).

    States returned by poll():
        "running"  — subprocess is still active
        "done"     — exited 0 (banking succeeded)
        "failed"   — exited non-zero (banking failed)
        "timeout"  — exceeded timeout; process was killed
    """

    def __init__(self, timeout: float = _DEFAULT_TIMEOUT) -> None:
        self._timeout = timeout
        self._proc: Optional[subprocess.Popen] = None
        self._start_time: float = 0.0

    def start(self) -> None:
        if self._proc is not None:
            return
        self._proc = subprocess.Popen(
            [sys.executable, str(_RUNNER_SCRIPT)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._start_time = time.monotonic()

    def poll(self) -> str:
        if self._proc is None:
            return "failed"

        ret = self._proc.poll()
        if ret is None:
            if time.monotonic() - self._start_time >= self._timeout:
                self.kill()
                return "timeout"
            return "running"

        self._drain_output()
        self._proc = None
        return "done" if ret == 0 else "failed"

    def kill(self) -> None:
        if self._proc is None:
            return
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=3)
        self._proc = None

    def _drain_output(self) -> None:
        if self._proc and self._proc.stdout:
            for line in self._proc.stdout:
                line = line.rstrip()
                if line:
                    print(f"[banker] {line}")
