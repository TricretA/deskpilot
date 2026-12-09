"""SQLite storage: tasks, schedules, execution history, small key/value state."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

from models.execution import Execution, Status
from models.schedule import ScheduleSpec
from models.task import Task

MAX_TEXT = 20000  # keep the DB small

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  type TEXT NOT NULL, config TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
  timeout_seconds INTEGER NOT NULL DEFAULT 300, authorized INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS schedules(
  task_id INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE, spec TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS executions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER, task_name TEXT NOT NULL,
  trigger TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL, status TEXT NOT NULL,
  output TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS idx_exec_started ON executions(started_at);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
SCHEMA_VERSION = 1


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=5000")
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _q(self, sql: str, args=()):
        with self._lock:
            return self._conn.execute(sql, args).fetchall()

    def _x(self, sql: str, args=()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, args)

    # ---- tasks
    @staticmethod
    def _task(r: sqlite3.Row) -> Task:
        return Task(
            id=r["id"], name=r["name"], description=r["description"], type=r["type"],
            config=json.loads(r["config"]), enabled=bool(r["enabled"]),
            timeout_seconds=r["timeout_seconds"], authorized=bool(r["authorized"]),
        )

    def create_task(self, t: Task) -> Task:
        now = time.time()
        cur = self._x(
            "INSERT INTO tasks(name,description,type,config,enabled,timeout_seconds,authorized,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (t.name, t.description, t.type, json.dumps(t.config), int(t.enabled),
             t.timeout_seconds, int(t.authorized), now, now),
        )
        return t.model_copy(update={"id": cur.lastrowid})

    def update_task(self, t: Task) -> None:
        assert t.id is not None
        self._x(
            "UPDATE tasks SET name=?,description=?,type=?,config=?,enabled=?,timeout_seconds=?,"
            "authorized=?,updated_at=? WHERE id=?",
            (t.name, t.description, t.type, json.dumps(t.config), int(t.enabled),
             t.timeout_seconds, int(t.authorized), time.time(), t.id),
        )

    def delete_task(self, task_id: int) -> None:
        self._x("DELETE FROM tasks WHERE id=?", (task_id,))

    def get_task(self, task_id: int) -> Task | None:
        r = self._q("SELECT * FROM tasks WHERE id=?", (task_id,))
        return self._task(r[0]) if r else None

    def list_tasks(self) -> list[Task]:
        return [self._task(r) for r in self._q("SELECT * FROM tasks ORDER BY name COLLATE NOCASE")]

    # ---- schedules
    def set_schedule(self, task_id: int, spec: ScheduleSpec) -> None:
        self._x("INSERT OR REPLACE INTO schedules(task_id,spec) VALUES(?,?)",
                (task_id, spec.model_dump_json()))

    def get_schedule(self, task_id: int) -> ScheduleSpec | None:
        r = self._q("SELECT spec FROM schedules WHERE task_id=?", (task_id,))
        return ScheduleSpec.model_validate_json(r[0]["spec"]) if r else None

    def delete_schedule(self, task_id: int) -> None:
        self._x("DELETE FROM schedules WHERE task_id=?", (task_id,))

    def list_schedules(self) -> dict[int, ScheduleSpec]:
        return {r["task_id"]: ScheduleSpec.model_validate_json(r["spec"])
                for r in self._q("SELECT * FROM schedules")}

    # ---- executions
    def start_execution(self, task_id: int | None, task_name: str, trigger: str) -> int:
        cur = self._x(
            "INSERT INTO executions(task_id,task_name,trigger,started_at,status) VALUES(?,?,?,?,?)",
            (task_id, task_name, trigger, time.time(), Status.RUNNING),
        )
        return cur.lastrowid

    def finish_execution(self, exec_id: int, status: str, output: str = "", error: str = "") -> None:
        self._x(
            "UPDATE executions SET ended_at=?,status=?,output=?,error=? WHERE id=?",
            (time.time(), status, output[-MAX_TEXT:], error[-MAX_TEXT:], exec_id),
        )

    @staticmethod
    def _exec(r: sqlite3.Row) -> Execution:
        return Execution(**dict(r))

    def get_execution(self, exec_id: int) -> Execution | None:
        r = self._q("SELECT * FROM executions WHERE id=?", (exec_id,))
        return self._exec(r[0]) if r else None

    def list_executions(self, task_name: str | None = None, status: str | None = None,
                        since: float | None = None, until: float | None = None,
                        limit: int = 500) -> list[Execution]:
        where, args = [], []
        if task_name:
            where.append("task_name=?"); args.append(task_name)
        if status:
            where.append("status=?"); args.append(status)
        if since is not None:
            where.append("started_at>=?"); args.append(since)
        if until is not None:
            where.append("started_at<?"); args.append(until)
        sql = "SELECT * FROM executions"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY started_at DESC, id DESC LIMIT ?"
        return [self._exec(r) for r in self._q(sql, (*args, limit))]

    def execution_task_names(self) -> list[str]:
        return [r[0] for r in self._q("SELECT DISTINCT task_name FROM executions ORDER BY 1 COLLATE NOCASE")]

    def counts(self) -> dict[str, int]:
        return {r["status"]: r["n"] for r in self._q("SELECT status, COUNT(*) n FROM executions GROUP BY status")}

    def recover_interrupted(self) -> int:
        """Mark executions left 'running' by a crash/forced exit as interrupted."""
        cur = self._x(
            "UPDATE executions SET status=?, ended_at=?, error=? WHERE status=?",
            (Status.INTERRUPTED, time.time(), "DeskPilot stopped while this task was running", Status.RUNNING),
        )
        return cur.rowcount

    def prune_executions(self, keep_days: int) -> int:
        return self._x("DELETE FROM executions WHERE started_at<? AND status!=?",
                       (time.time() - keep_days * 86400, Status.RUNNING)).rowcount

    # ---- kv + backup
    def kv_get(self, key: str, default: str | None = None) -> str | None:
        r = self._q("SELECT value FROM kv WHERE key=?", (key,))
        return r[0]["value"] if r else default

    def kv_set(self, key: str, value: str) -> None:
        self._x("INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)", (key, value))

    def backup(self, dest: str | Path) -> None:
        out = sqlite3.connect(str(dest))
        try:
            with self._lock:
                self._conn.backup(out)
        finally:
            out.close()

    def wipe(self) -> None:
        """Delete every task, schedule, execution and saved state, then shrink the file on disk."""
        with self._lock:
            for t in ("executions", "schedules", "tasks", "kv"):
                self._conn.execute(f"DELETE FROM {t}")
            self._conn.execute("DELETE FROM sqlite_sequence")
            self._conn.execute("VACUUM")
