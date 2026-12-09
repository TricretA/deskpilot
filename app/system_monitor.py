"""Process listing and (explicit, user-authorized) termination via psutil."""
from __future__ import annotations

import os
from dataclasses import dataclass

import psutil


@dataclass
class ProcInfo:
    pid: int
    name: str
    cpu: float
    rss_mb: float
    user: str


def list_processes(limit: int = 200) -> list[ProcInfo]:
    out = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "username"]):
        try:
            i = p.info
            mem = i["memory_info"].rss / 1048576 if i["memory_info"] else 0.0
            out.append(ProcInfo(i["pid"], i["name"] or "?", 0.0, mem, i["username"] or ""))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    out.sort(key=lambda x: x.rss_mb, reverse=True)
    return out[:limit]


def own_usage() -> tuple[float, float]:
    """(RSS MB, thread count) of this DeskPilot process."""
    p = psutil.Process(os.getpid())
    return p.memory_info().rss / 1048576, p.num_threads()


def terminate(pid: int | None = None, name: str = "", force: bool = False) -> list[int]:
    """Terminate by PID, or all processes with this exact name. Never terminates DeskPilot itself."""
    me = os.getpid()
    if pid:
        targets = [pid]
    else:
        targets = [p.pid for p in psutil.process_iter(["pid", "name"])
                   if (p.info["name"] or "").lower() == name.strip().lower()]
        if not targets:
            raise ValueError(f"No process named '{name}'")
    done = []
    for t in targets:
        if t in (me, os.getppid()) or t <= 4:
            raise PermissionError(f"Refusing to terminate protected process {t}")
        proc = psutil.Process(t)
        proc.kill() if force else proc.terminate()
        try:
            proc.wait(5)
        except psutil.TimeoutExpired:
            raise TimeoutError(f"Process {t} did not exit (use force)") from None
        done.append(t)
    return done
