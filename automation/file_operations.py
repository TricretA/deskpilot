"""File automation: move, copy, rename, organize, duplicates, backup, folder monitoring."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import shutil
import time
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from app import security
from automation.base import AutomationError, RunContext
from models.task import FileConfig, Task

CATEGORIES = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".heic"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".odt"},
    "Video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".m4a", ".ogg"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Code": {".py", ".js", ".ts", ".json", ".html", ".css", ".ps1", ".bat", ".sh"},
}


def _files(src: Path, pattern: str, recursive: bool, ctx: RunContext, older_days: int = 0):
    if src.is_file():
        yield src
        return
    cutoff = time.time() - older_days * 86400 if older_days else None
    it = src.rglob("*") if recursive else src.iterdir()
    for p in it:
        ctx.check()
        if p.is_file() and fnmatch.fnmatch(p.name, pattern) and (cutoff is None or p.stat().st_mtime < cutoff):
            yield p


def _unique(target: Path) -> Path:
    if not target.exists():
        return target
    for i in range(1, 10000):
        cand = target.with_name(f"{target.stem} ({i}){target.suffix}")
        if not cand.exists():
            return cand
    raise AutomationError(f"Could not find a free name for {target}")


def _target(dest: Path, src_root: Path, f: Path, recursive: bool) -> Path:
    if recursive and src_root.is_dir():
        return dest / f.relative_to(src_root)
    return dest / f.name


def _move_or_copy(cfg: FileConfig, src: Path, ctx: RunContext, move: bool) -> None:
    dest = security.assert_safe_path(cfg.destination, "destination")
    dest.mkdir(parents=True, exist_ok=True)
    if src.is_dir() and dest.resolve().is_relative_to(src.resolve()) and cfg.recursive:
        raise AutomationError("Destination is inside the source folder")
    n = skipped = 0
    for f in list(_files(src, cfg.pattern, cfg.recursive, ctx, cfg.older_than_days)):
        if cfg.recursive and src.is_dir() and f.resolve().is_relative_to(dest.resolve()):
            continue
        t = _target(dest, src, f, cfg.recursive)
        t.parent.mkdir(parents=True, exist_ok=True)
        if t.exists() and not cfg.overwrite:
            if move:
                t = _unique(t)
            else:
                skipped += 1
                ctx.say(f"skip (exists): {t.name}")
                continue
        (shutil.move if move else shutil.copy2)(str(f), str(t))
        n += 1
        ctx.say(f"{'moved' if move else 'copied'}: {f.name} -> {t}")
    ctx.say(f"Done: {n} file(s) {'moved' if move else 'copied'}, {skipped} skipped.")


def _rename(cfg: FileConfig, src: Path, ctx: RunContext) -> None:
    if not src.is_dir():
        raise AutomationError("Rename needs a source folder")
    n = 0
    for f in list(_files(src, cfg.pattern, cfg.recursive, ctx, cfg.older_than_days)):
        new = f.name.replace(cfg.rename_find, cfg.rename_replace)
        if new == f.name or not new:
            continue
        t = f.with_name(new)
        if t.exists():
            ctx.say(f"skip (target exists): {f.name} -> {new}")
            continue
        f.rename(t)
        n += 1
        ctx.say(f"renamed: {f.name} -> {new}")
    ctx.say(f"Done: {n} file(s) renamed.")


def _organize(cfg: FileConfig, src: Path, ctx: RunContext) -> None:
    if not src.is_dir():
        raise AutomationError("Organize needs a source folder")
    root = security.assert_safe_path(cfg.destination, "destination") if cfg.destination else src
    n = 0
    for f in list(_files(src, cfg.pattern, False, ctx, cfg.older_than_days)):
        cat = next((c for c, ex in CATEGORIES.items() if f.suffix.lower() in ex), "Other")
        t = _unique(root / cat / f.name)
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(f), str(t))
        n += 1
        ctx.say(f"{f.name} -> {cat}/")
    ctx.say(f"Done: {n} file(s) organized.")


def _duplicates(cfg: FileConfig, src: Path, ctx: RunContext) -> None:
    by_size: dict[int, list[Path]] = defaultdict(list)
    for f in _files(src, cfg.pattern, cfg.recursive, ctx, cfg.older_than_days):
        by_size[f.stat().st_size].append(f)
    groups = 0
    wasted = 0
    for size, files in by_size.items():
        if len(files) < 2 or size == 0:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for f in files:
            ctx.check()
            by_hash[security.sha256_file(f)].append(f)
        for h, same in by_hash.items():
            if len(same) > 1:
                groups += 1
                wasted += size * (len(same) - 1)
                ctx.say(f"Duplicate set ({size} bytes):")
                for p in same:
                    ctx.say(f"  {p}")
    ctx.say(f"Found {groups} duplicate set(s), {wasted / 1048576:.2f} MB reclaimable. "
            "Nothing was deleted (report only).")


def _backup(cfg: FileConfig, src: Path, ctx: RunContext) -> None:
    if not src.exists():
        raise AutomationError(f"Source not found: {src}")
    dest_root = security.assert_safe_path(cfg.destination, "destination")
    if src.is_dir() and dest_root.resolve().is_relative_to(src.resolve()):
        raise AutomationError("Backup destination is inside the source folder")
    dest = dest_root / f"{src.name}_{datetime.now():%Y%m%d_%H%M%S}"
    n = 0
    for f in _files(src, cfg.pattern, True, ctx, cfg.older_than_days):
        t = dest / (f.relative_to(src) if src.is_dir() else f.name)
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, t)
        n += 1
    ctx.say(f"Backup complete: {n} file(s) -> {dest}")


def _zip(cfg: FileConfig, src: Path, ctx: RunContext) -> None:
    dest_dir = security.assert_safe_path(cfg.destination, "destination")
    if src.is_dir() and dest_dir.resolve().is_relative_to(src.resolve()):
        raise AutomationError("Zip destination is inside the source folder")
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"{src.name}_{datetime.now():%Y%m%d_%H%M%S}.zip"
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in _files(src, cfg.pattern, True, ctx, cfg.older_than_days):
            z.write(f, f.relative_to(src) if src.is_dir() else f.name)
            n += 1
    ctx.say(f"Zipped {n} file(s) -> {out} ({out.stat().st_size / 1048576:.2f} MB)")


def _monitor(cfg: FileConfig, src: Path, ctx: RunContext, key: str) -> None:
    snap: dict[str, list] = {}
    for f in _files(src, cfg.pattern, cfg.recursive, ctx, cfg.older_than_days):
        st = f.stat()
        snap[str(f.relative_to(src)) if src.is_dir() else f.name] = [st.st_size, int(st.st_mtime)]
        if len(snap) > 50000:
            raise AutomationError("Too many files to monitor (limit 50,000)")
    prev_raw = ctx.state_get(key)
    ctx.state_set(key, json.dumps(snap))
    if prev_raw is None:
        ctx.say(f"Baseline recorded: {len(snap)} file(s). Changes will be reported on the next run.")
        return
    prev = json.loads(prev_raw)
    added = sorted(set(snap) - set(prev))
    removed = sorted(set(prev) - set(snap))
    changed = sorted(k for k in snap.keys() & prev.keys() if snap[k] != prev[k])
    for label, items in (("added", added), ("modified", changed), ("removed", removed)):
        for i in items:
            ctx.say(f"{label}: {i}")
    ctx.say(f"Changes: {len(added)} added, {len(changed)} modified, {len(removed)} removed.")


def run(task: Task, ctx: RunContext) -> None:
    cfg: FileConfig = task.typed_config()
    src = security.assert_safe_path(cfg.source, "source")
    if not src.exists():
        raise AutomationError(f"Source not found: {src}")
    op = cfg.operation
    if op == "move":
        _move_or_copy(cfg, src, ctx, True)
    elif op == "copy":
        _move_or_copy(cfg, src, ctx, False)
    elif op == "rename":
        _rename(cfg, src, ctx)
    elif op == "organize":
        _organize(cfg, src, ctx)
    elif op == "duplicates":
        _duplicates(cfg, src, ctx)
    elif op == "backup":
        _backup(cfg, src, ctx)
    elif op == "zip":
        _zip(cfg, src, ctx)
    elif op == "monitor":
        _monitor(cfg, src, ctx, f"monitor:{ctx.task_id}")
