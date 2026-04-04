from willow_chopper.debug import DebugLogger


def test_debug_logger_creates_session_dir() -> None:
    logger = DebugLogger(enabled=True, save_frames=False)
    logger.log("test_event", value=1)
    assert logger.session_dir.exists()
    assert (logger.session_dir / "events.log").exists()
