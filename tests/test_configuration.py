import json

import pytest
from pydantic import ValidationError

from app.configuration import SettingsStore
from models.schedule import ScheduleSpec
from models.task import Task


def test_settings_defaults_persist_and_validate(tmp_path):
    s = SettingsStore(tmp_path / "s.json")
    assert s.get().theme == "dark" and s.get().minimize_to_tray
    s.update(theme="light", log_retention_days=3)
    assert SettingsStore(tmp_path / "s.json").get().log_retention_days == 3
    with pytest.raises(ValidationError):
        s.update(log_retention_days=0)
    with pytest.raises(ValidationError):
        s.update(theme="neon")
    assert s.get().theme == "light"  # failed update changed nothing


def test_reset_restores_defaults_and_persists(tmp_path):
    p = tmp_path / "s.json"
    s = SettingsStore(p)
    s.update(theme="light", paused=True, log_retention_days=99)
    s.reset()
    assert s.get().theme == "dark" and s.get().paused is False and s.get().log_retention_days == 14
    assert SettingsStore(p).get().theme == "dark"   # reload from disk confirms it was written


def test_corrupt_settings_fall_back_and_are_preserved(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{not json")
    assert SettingsStore(p).get().theme == "dark"
    assert (tmp_path / "s.invalid.json").exists()


@pytest.mark.parametrize("type_,cfg", [
    ("file", {"operation": "move", "source": "/a"}),               # no destination
    ("file", {"operation": "rename", "source": "/a"}),             # no find text
    ("file", {"operation": "explode", "source": "/a"}),
    ("script", {"path": "evil.exe"}),
    ("browser", {"allowed_domains": []}),
    ("browser", {"allowed_domains": ["example.com"], "start_url": "https://evil.com"}),
    ("browser", {"allowed_domains": ["example.com"],
                 "steps": [{"action": "fill", "selector": "input[type=password]", "value": "x"}]}),
    ("process", {"action": "terminate"}),
])
def test_invalid_task_configs_rejected(type_, cfg):
    with pytest.raises(ValidationError):
        Task(name="x", type=type_, config=cfg)


def test_task_name_required_and_timeout_bounds():
    with pytest.raises(ValidationError):
        Task(name="  ", type="process", config={})
    with pytest.raises(ValidationError):
        Task(name="x", type="process", config={}, timeout_seconds=0)


def test_browser_subdomain_allowed():
    t = Task(name="b", type="browser", config={"allowed_domains": ["example.com"],
             "start_url": "https://www.example.com/x"})
    assert t.typed_config().url_allowed("https://a.example.com")
    assert not t.typed_config().url_allowed("https://notexample.com")


def test_schedule_validation():
    for bad in [dict(kind="once"), dict(kind="weekly"), dict(kind="daily", time="25:00"),
                dict(kind="interval", interval_minutes=0),
                dict(kind="daily", start_date="2026-02-01T00:00", end_date="2026-01-01T00:00")]:
        with pytest.raises(ValidationError):
            ScheduleSpec(**bad)
