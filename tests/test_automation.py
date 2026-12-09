import os
import sys
import threading
import time

import pytest

from app import security
from automation import file_operations, process_management, script_execution
from automation.base import AutomationError, Cancelled, RunContext, TimedOut
from models.settings import AppSettings
from models.task import Task


def ctx(settings=None, timeout=10, state=None):
    st = state if state is not None else {}
    return RunContext(cancel=threading.Event(), deadline=time.monotonic() + timeout,
                      settings=settings or AppSettings(), state_get=st.get,
                      state_set=st.__setitem__, task_id=1)


def ftask(**cfg):
    return Task(name="f", type="file", config=cfg)


def test_copy_move_conflict_handling(tmp_path):
    src, dst = tmp_path / "s", tmp_path / "d"
    src.mkdir(); dst.mkdir()
    (src / "a.txt").write_text("1"); (src / "b.log").write_text("2")
    (dst / "a.txt").write_text("existing")
    c = ctx()
    file_operations.run(ftask(operation="copy", source=str(src), destination=str(dst), pattern="*.txt"), c)
    assert (dst / "a.txt").read_text() == "existing"          # not overwritten
    file_operations.run(ftask(operation="move", source=str(src), destination=str(dst), pattern="*.txt"), ctx())
    assert not (src / "a.txt").exists()
    assert (dst / "a (1).txt").read_text() == "1"             # unique name, nothing lost
    assert (src / "b.log").exists()                           # pattern respected


def test_rename_and_organize(tmp_path):
    (tmp_path / "IMG_1.jpg").write_text("x"); (tmp_path / "doc.pdf").write_text("x"); (tmp_path / "z.xyz").write_text("x")
    file_operations.run(ftask(operation="rename", source=str(tmp_path), rename_find="IMG_", rename_replace="photo_"), ctx())
    assert (tmp_path / "photo_1.jpg").exists()
    file_operations.run(ftask(operation="organize", source=str(tmp_path)), ctx())
    assert (tmp_path / "Images" / "photo_1.jpg").exists()
    assert (tmp_path / "Documents" / "doc.pdf").exists()
    assert (tmp_path / "Other" / "z.xyz").exists()


def test_duplicates_report_only(tmp_path):
    (tmp_path / "a").write_text("same"); (tmp_path / "b").write_text("same"); (tmp_path / "c").write_text("diff")
    c = ctx()
    file_operations.run(ftask(operation="duplicates", source=str(tmp_path)), c)
    assert "1 duplicate set" in c.output() and len(list(tmp_path.iterdir())) == 3


def test_backup_and_inside_source_guard(tmp_path):
    s, d = tmp_path / "src", tmp_path / "bk"
    (s / "sub").mkdir(parents=True); (s / "sub" / "f.txt").write_text("hi")
    file_operations.run(ftask(operation="backup", source=str(s), destination=str(d)), ctx())
    copies = list(d.glob("src_*/sub/f.txt"))
    assert len(copies) == 1 and copies[0].read_text() == "hi"
    with pytest.raises(AutomationError):
        file_operations.run(ftask(operation="backup", source=str(s), destination=str(s / "in")), ctx())


def test_monitor_detects_changes(tmp_path):
    st = {}
    (tmp_path / "a").write_text("1")
    t = ftask(operation="monitor", source=str(tmp_path))
    c1 = ctx(state=st); file_operations.run(t, c1)
    assert "Baseline" in c1.output()
    (tmp_path / "b").write_text("2"); (tmp_path / "a").unlink()
    c2 = ctx(state=st); file_operations.run(t, c2)
    assert "added: b" in c2.output() and "removed: a" in c2.output()


def test_protected_paths_refused():
    for p in ["/", "/etc", os.path.expanduser("~")]:
        with pytest.raises(AutomationError if False else security.SecurityError):
            security.assert_safe_path(p)


def test_cancel_and_timeout_inside_file_walk(tmp_path):
    for i in range(5):
        (tmp_path / f"f{i}").write_text("x")
    c = ctx(); c.cancel.set()
    with pytest.raises(Cancelled):
        file_operations.run(ftask(operation="duplicates", source=str(tmp_path)), c)
    with pytest.raises(TimedOut):
        file_operations.run(ftask(operation="duplicates", source=str(tmp_path)), ctx(timeout=-1))


# ---- scripts
def script_task(p, args=""):
    return Task(name="s", type="script", config={"path": str(p), "args": args})


def approved(p):
    return AppSettings(approved_scripts=[security.approve_script(p)])


def test_script_runs_captures_output_and_args(tmp_path):
    p = tmp_path / "ok.py"
    p.write_text("import sys; print('out', sys.argv[1:]); print('err', file=sys.stderr)")
    c = ctx(approved(p))
    script_execution.run(script_task(p, '--x "a b"'), c)
    assert "out ['--x', 'a b']" in c.output() and "--- stderr ---" in c.output()


def test_unapproved_and_modified_scripts_refused(tmp_path):
    p = tmp_path / "s.py"
    p.write_text("print(1)")
    with pytest.raises(AutomationError, match="not approved"):
        script_execution.run(script_task(p), ctx())
    s = approved(p)
    p.write_text("print('tampered')")
    with pytest.raises(AutomationError, match="changed"):
        script_execution.run(script_task(p), ctx(s))


def test_script_failure_exit_code_and_stderr(tmp_path):
    p = tmp_path / "f.py"
    p.write_text("import sys; print('x', file=sys.stderr); sys.exit(3)")
    c = ctx(approved(p))
    with pytest.raises(AutomationError, match="code 3"):
        script_execution.run(script_task(p), c)
    assert "x" in c.output()


def test_script_timeout_and_cancel_kill_process(tmp_path):
    p = tmp_path / "sleep.py"
    p.write_text("import time; print('go', flush=True); time.sleep(60)")
    s = approved(p)
    t0 = time.time()
    with pytest.raises(TimedOut):
        script_execution.run(script_task(p), ctx(s, timeout=1))
    assert time.time() - t0 < 5
    c = ctx(s)
    threading.Timer(0.5, c.cancel.set).start()
    with pytest.raises(Cancelled):
        script_execution.run(script_task(p), c)


# ---- processes
def test_process_never_terminates_itself():
    t = Task(name="p", type="process", config={"action": "terminate", "pid": os.getpid()})
    with pytest.raises(AutomationError, match="protected"):
        process_management.run(t, ctx())


def test_process_terminate_by_pid():
    import subprocess
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    t = Task(name="p", type="process", config={"action": "terminate", "pid": p.pid})
    c = ctx(); process_management.run(t, c)
    assert p.wait(5) is not None and str(p.pid) in c.output()


def test_process_list():
    c = ctx()
    process_management.run(Task(name="p", type="process", config={"action": "list"}), c)
    assert str(os.getpid()) in c.output() or len(c.output().splitlines()) > 3


def test_browser_without_playwright_or_unauthorized_fill():
    from automation import browser_automation
    t = Task(name="b", type="browser", config={"allowed_domains": ["example.com"],
             "steps": [{"action": "fill", "selector": "#q", "value": "x"}]})
    with pytest.raises(AutomationError):  # either "not installed" or "requires authorization"
        browser_automation.run(t, ctx())


def test_destructive_detection():
    assert security.is_destructive(ftask(operation="move", source="/a", destination="/b"))
    assert not security.is_destructive(ftask(operation="copy", source="/a", destination="/b"))
    assert security.is_destructive(Task(name="p", type="process", config={"action": "terminate", "pid": 5}))
