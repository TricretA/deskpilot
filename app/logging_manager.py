"""Application logging: daily-rotated files in the data dir, retention in days."""
from __future__ import annotations

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path


def setup_logging(log_dir: Path, retention_days: int = 14, console: bool = True) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("deskpilot")
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    root.setLevel(logging.INFO)
    root.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    fh = TimedRotatingFileHandler(
        log_dir / "deskpilot.log", when="midnight", backupCount=retention_days, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if console:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)


def clear_logs(log_dir: Path, retention_days: int = 14, console: bool = True) -> int:
    """Close the current log file(s), delete every log file on disk, then start a fresh one."""
    root = logging.getLogger("deskpilot")
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    removed = 0
    for f in log_dir.glob("*"):
        if f.is_file():
            try:
                f.unlink()
                removed += 1
            except OSError:
                pass
    setup_logging(log_dir, retention_days, console)
    return removed
