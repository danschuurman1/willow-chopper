# Willow Chopper

Standalone Python project for full-screen OSRS willow/log highlight detection.

This repository does not import from or modify any previous project. It uses:

- `mss` for screen capture
- `opencv-python` for color masking and contour detection
- `pynput` for mouse input

## Features

- Searches the full game client region instead of a narrow viewport
- Detects all matching color blobs on screen
- Chooses a randomized click point inside the detected contour
- Uses a 2s XP poll and tree-color validation before retargeting
- Supports independent local config in `~/.willow_chopper/config.json`
- Writes per-session debug logs to `~/.willow_chopper/logs/<timestamp>/events.log`

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

## Permissions

On macOS, grant Terminal or iTerm:

- Screen Recording
- Accessibility
