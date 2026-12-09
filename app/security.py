"""Security policy: script approval (path + SHA-256), path safety, destructive-action detection."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from models.settings import AppSettings, ApprovedScript
from models.task import Task

_PROTECTED = [
    "/", "/bin", "/boot", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var",
    r"c:\windows", r"c:\program files", r"c:\program files (x86)", r"c:\programdata",
]


class SecurityError(Exception):
    pass


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm(p: str | Path) -> str:
    return os.path.normcase(os.path.abspath(os.path.expanduser(str(p))))


def assert_safe_path(path: str | Path, what: str = "path") -> Path:
    """Refuse filesystem roots, the home directory itself and system directories."""
    p = Path(os.path.expanduser(str(path)))
    n = _norm(p)
    if Path(n).parent == Path(n) or n == _norm(Path.home()) or n in {_norm(x) for x in _PROTECTED}:
        raise SecurityError(f"Refusing to operate on protected {what}: {p}")
    return p


def is_destructive(task: Task) -> bool:
    """True if running the task can modify/remove user data or processes."""
    c = task.config
    if task.type == "file":
        return c.get("operation") in ("move", "rename", "organize") or bool(c.get("overwrite"))
    if task.type == "process":
        return c.get("action") == "terminate"
    if task.type == "textfile":
        return task.config.get("mode") == "overwrite"
    if task.type in ("chain", "screen"):
        return True  # may run destructive member tasks
    if task.type in ("excel", "launch"):
        return True  # excel saves over workbooks / runs macros; launch starts programs
    if task.type == "browser":
        return any(s.get("action") == "fill" for s in c.get("steps", []))
    return False


def approve_script(path: str | Path) -> ApprovedScript:
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise SecurityError(f"Script not found: {p}")
    return ApprovedScript(path=str(p), sha256=sha256_file(p))


def check_script_approved(path: str, settings: AppSettings) -> Path:
    """Return the resolved script path if it is approved and unmodified, else raise."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise SecurityError(f"Script not found: {p}")
    for a in settings.approved_scripts:
        if _norm(a.path) == _norm(p):
            if sha256_file(p) != a.sha256:
                raise SecurityError(
                    f"Script changed since it was approved: {p.name}. Review it and approve it again in Settings.")
            return p
    raise SecurityError(f"Script is not approved: {p.name}. Approve it in Settings > Approved scripts.")
