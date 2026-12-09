"""Download one file from a URL you configured (stdlib only; size-capped, cancellable)."""
from __future__ import annotations

import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

from app import security
from automation.base import AutomationError, RunContext
from automation.file_operations import _unique
from models.task import DownloadConfig, Task


def run(task: Task, ctx: RunContext) -> None:
    cfg: DownloadConfig = task.typed_config()
    dest_dir = security.assert_safe_path(cfg.destination, "destination")
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = cfg.filename or Path(unquote(urlparse(cfg.url).path)).name or "download"
    target = dest_dir / name
    if target.exists() and not cfg.overwrite:
        target = _unique(target)
    limit = cfg.max_mb * 1048576
    req = urllib.request.Request(cfg.url, headers={"User-Agent": "DeskPilot"})
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=min(30, max(1, ctx.remaining()))) as r, open(target, "wb") as f:
            while True:
                ctx.check()
                chunk = r.read(65536)
                if not chunk:
                    break
                got += len(chunk)
                if got > limit:
                    raise AutomationError(f"File larger than the {cfg.max_mb} MB limit")
                f.write(chunk)
    except (OSError, ValueError) as e:        # network/HTTP/disk errors
        target.unlink(missing_ok=True)
        raise AutomationError(f"Download failed: {e}") from None
    except BaseException:                      # cancel, timeout, size limit: never leave a partial file
        target.unlink(missing_ok=True)
        raise
    ctx.say(f"Downloaded {got / 1024:.1f} KB -> {target}")
