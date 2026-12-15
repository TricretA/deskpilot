"""GUI smoke tests (offscreen): real widgets, real engine, real background runs."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import security
from app.application import DeskPilotCore
from models.schedule import ScheduleSpec
from models.task import Task
from ui.main_window import MainWindow
from ui.scheduler_page import ScheduleDialog
from ui.tasks_page import TaskDialog


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_surprise_popups(monkeypatch):
    """A modal box in an offscreen test would hang forever; make any unexpected one a test failure."""
    from PySide6.QtWidgets import QMessageBox
    def boom(*a, **k):
        raise AssertionError(f"unexpected popup: {a[1:3]}")
    for n in ("warning", "information", "question", "critical"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(boom))


@pytest.fixture
def win(qapp, tmp_path):
    core = DeskPilotCore(tmp_path, console_log=False)
    core.start()
    w = MainWindow(core)
    w.show()
    yield w
    w._quitting = True
    w.close()
    core.shutdown()


def pump(qapp, cond, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_navigation_has_five_pages(win):
    assert [n for n, _ in win.pages] == ["Dashboard", "Tasks", "Scheduler", "Execution History", "Settings"]
    for i in range(5):
        win.group.button(i).click()
        assert win.stack.currentIndex() == i


def test_task_dialog_roundtrip_and_validation(win, qapp):
    d = TaskDialog(win)
    d.name.setText("Copy docs")
    d.form.widgets["operation"].setCurrentText("copy")
    d.form.widgets["source"].setText("/tmp/a")
    d.form.widgets["destination"].setText("/tmp/b")
    d._save()
    t = d.result_task
    assert t.type == "file" and t.config["operation"] == "copy" and t.config["destination"] == "/tmp/b"
    d2 = TaskDialog(win, win.core.tasks.create(t))        # editing loads the same values
    assert d2.form.values()["source"] == "/tmp/a" and not d2.type.isEnabled()


def test_run_task_in_background_updates_history_and_dashboard(win, qapp, tmp_path):
    src = tmp_path / "src"; src.mkdir(); (src / "a.txt").write_text("x")
    t = win.core.tasks.create(Task(name="Copy", type="file", config={
        "operation": "copy", "source": str(src), "destination": str(tmp_path / "dst")}))
    tp = dict(win.pages)["Tasks"]
    pump(qapp, lambda: tp.table.rowCount() == 1)
    tp.table.selectRow(0)
    assert tp.btns["run"].isEnabled()
    tp.btns["run"].click()
    hp, dp = dict(win.pages)["Execution History"], dict(win.pages)["Dashboard"]
    assert pump(qapp, lambda: hp.table.rowCount() == 1 and hp.table.item(0, 4).text() == "success")
    assert (tmp_path / "dst" / "a.txt").exists()
    assert dp.c_ok.value.text() == "1" and dp.table.rowCount() == 1
    hp.table.selectRow(0)
    assert "copied: a.txt" in hp.detail.toPlainText()
    # status filter
    hp.status.setCurrentIndex(hp.status.findData("failed"))
    assert hp.table.rowCount() == 0


def test_failed_script_shows_error_in_history(win, qapp, tmp_path):
    p = tmp_path / "bad.py"; p.write_text("raise SystemExit(2)")
    win.core.settings.update(approved_scripts=[security.approve_script(p).model_dump()])
    t = win.core.tasks.create(Task(name="Bad", type="script", config={"path": str(p)}))
    win.core.engine.submit(t.id)
    hp = dict(win.pages)["Execution History"]
    assert pump(qapp, lambda: hp.table.rowCount() == 1 and hp.table.item(0, 4).text() == "failed")
    hp.table.selectRow(0)
    assert "code 2" in hp.detail.toPlainText()
    assert dict(win.pages)["Dashboard"].c_fail.value.text() == "1"


def test_emergency_stop_button_pauses_and_blocks(win, qapp, tmp_path):
    t = win.core.tasks.create(Task(name="P", type="process", config={"action": "list"}))
    win.b_stop.click()
    assert win.core.settings.get().paused and "Paused" in win.pill.text()
    from app.execution_engine import ExecutionRefused
    with pytest.raises(ExecutionRefused):
        win.core.engine.submit(t.id)
    win.b_pause.click()  # Resume
    assert not win.core.settings.get().paused


def test_schedule_dialog_builds_valid_spec_and_preview(win, qapp):
    d = ScheduleDialog(win, "x", None)
    d.kind.setCurrentIndex(d.kind.findData("weekly"))
    assert "Next run" in d.preview.text()
    for c in d.days: c.setChecked(False)
    d.days[0].setChecked(True); d.days[3].setChecked(True)
    s = d.spec()
    assert s.kind == "weekly" and s.weekdays == [0, 3]
    for c in d.days: c.setChecked(False)
    d._update()
    assert not d.bb.button(d.bb.StandardButton.Save).isEnabled()     # weekly with no days is rejected
    d2 = ScheduleDialog(win, "x", ScheduleSpec(kind="interval", interval_minutes=120))
    assert d2.every.value() == 2 and d2.unit.currentText() == "hours"


def test_scheduler_page_shows_next_run(win, qapp):
    t = win.core.tasks.create(Task(name="S", type="process", config={"action": "list"}))
    win.core.tasks.set_schedule(t.id, ScheduleSpec(kind="daily", time="09:00"))
    sp = dict(win.pages)["Scheduler"]
    assert pump(qapp, lambda: sp.table.rowCount() == 1 and sp.table.item(0, 3).text() == "Active")
    assert sp.table.item(0, 2).text() != "-"
    assert dict(win.pages)["Dashboard"].c_next.sub.text() == "S"


def test_theme_switch_and_settings_persist(win, qapp):
    st = dict(win.pages)["Settings"]
    st.theme.setCurrentText("light")
    assert win.core.settings.get().theme == "light" and "#f4f5f7" in qapp.styleSheet()
    st.theme.setCurrentText("dark")
    assert "#14161a" in qapp.styleSheet()


def test_tray_menu_close_to_tray_and_restore(win, qapp):
    """Tray is created explicitly (offscreen has no system tray) and its behaviour is exercised."""
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QSystemTrayIcon
    win._tray(force=True)
    acts = {a.text(): a for a in win.tray.contextMenu().actions() if a.text()}
    assert {"Open DeskPilot", "Pause automation", "Emergency stop", "Quit"} <= set(acts)
    assert win.isVisible()
    win.close()                                   # minimize_to_tray=True -> hides, does not quit
    assert not win.isVisible() and not win._quitting
    win.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)   # click on tray icon restores
    assert win.isVisible()
    acts["Pause automation"].trigger()
    assert win.core.settings.get().paused
    assert "Resume automation" in [a.text() for a in win.tray.contextMenu().actions()]
    acts["Pause automation"].trigger()            # same action now resumes
    assert not win.core.settings.get().paused
    acts["Emergency stop"].trigger()
    assert win.core.settings.get().paused
    win.core.engine.resume()
    win.core.settings.update(minimize_to_tray=False)
    ev = QCloseEvent(); win.closeEvent(ev)
    assert ev.isAccepted() and win._quitting      # with tray off, closing really exits


@pytest.mark.parametrize("ttype", ["file", "script", "browser", "process", "excel", "launch"])
def test_every_task_type_has_a_working_form(win, ttype):
    from ui.components.form import ConfigForm
    f = ConfigForm(ttype)
    assert set(f.values()) >= set(w.key for w in f.fields)


def test_excel_task_through_dialog_and_run(win, qapp, tmp_path):
    d = TaskDialog(win)
    d.type.setCurrentIndex(d.type.findData("excel"))
    d.name.setText("Report")
    w = d.form.widgets
    w["workbook"].setText(str(tmp_path / "r.xlsx"))
    w["create_if_missing"].setChecked(True)
    w["backend"].setCurrentText("file")
    w["steps"].setPlainText('[{"action":"set_cell","cell":"A1","value":"hi"}]')
    d._save()
    t = win.core.tasks.create(d.result_task)
    win.core.engine.submit(t.id, "manual", confirmed=True)
    hp = dict(win.pages)["Execution History"]
    assert pump(qapp, lambda: hp.table.rowCount() == 1 and hp.table.item(0, 4).text() == "success")
    import openpyxl
    assert openpyxl.load_workbook(tmp_path / "r.xlsx").active["A1"].value == "hi"


def test_example_library_is_short_and_mostly_on_screen(win, qapp):
    """The example list is deliberately curated small (~5-7), weighted to on-screen demos: a huge list of
    background-only examples doesn't show the user anything is actually happening."""
    from ui import examples
    all_ex = examples.build_examples()
    assert set(all_ex) == {"file", "script", "excel", "browser", "process", "launch", "download", "textfile", "notify", "chain", "screen"}
    n = 0
    for ttype, lst in all_ex.items():
        for e in lst:
            Task(name=e["name"], type=ttype, config=e["config"])        # must validate as written
            n += 1
    assert 5 <= n <= 9
    on_screen = sum(1 for e in all_ex["screen"] if e["title"].startswith("[On screen]"))
    background = sum(len(lst) for t, lst in all_ex.items() if t != "screen")
    assert on_screen >= background          # on-screen examples dominate the list
    d = TaskDialog(win)
    idx = next(i for i in range(d.example.count()) if d.example.itemText(i).endswith("Tidy Downloads by file type"))
    d.example.setCurrentIndex(idx)
    d._save()
    t = d.result_task
    assert t.type == "file" and t.config["operation"] == "organize"


def test_the_one_background_example_really_runs_and_organizes_files(win, qapp, tmp_path):
    from ui import examples
    src = tmp_path / "src"; src.mkdir()
    (src / "a.jpg").write_text("x"); (src / "b.pdf").write_text("x")
    e = next(x for x in examples.build_examples()["file"] if "Tidy Downloads" in x["title"])
    cfg = {**e["config"], "source": str(src)}
    t = win.core.tasks.create(Task(name="t", type="file", config=cfg))
    win.core.engine.submit(t.id, "manual", confirmed=True)
    hp = dict(win.pages)["Execution History"]
    assert pump(qapp, lambda: hp.table.rowCount() == 1 and hp.table.item(0, 4).text() == "success")
    assert (src / "Images" / "a.jpg").exists() and (src / "Documents" / "b.pdf").exists()


def test_notify_task_reaches_the_ui(win, qapp):
    win._tray(force=True)
    shown = []
    win.tray.showMessage = lambda *a, **k: shown.append(a[:2])
    t = win.core.tasks.create(Task(name="r", type="notify", config={"title": "T", "message": "hello"}))
    win.core.engine.submit(t.id)
    assert pump(qapp, lambda: bool(shown)) and shown[0] == ("T", "hello")


def test_scheduler_test_button_creates_one_time_schedule_that_fires(win, qapp):
    sp = dict(win.pages)["Scheduler"]
    t = win.core.tasks.create(Task(name="L", type="notify", config={"message": "x"}))
    pump(qapp, lambda: sp.table.rowCount() == 1)
    sp.table.selectRow(0)
    from unittest import mock
    with mock.patch("ui.scheduler_page.QMessageBox.information"):
        sp.test_in_one_minute()
    spec = win.core.db.get_schedule(t.id)
    assert spec.kind == "once" and 50 <= (spec.run_at - __import__("datetime").datetime.now()).total_seconds() <= 61
    assert win.core.scheduler.next_run(t.id) is not None


def test_screen_task_shows_in_tray_not_a_banner_and_tray_stop_cancels_it(win, qapp, monkeypatch):
    """No on-screen overlay: the indicator and the stop control live in the tray only."""
    from automation import screen_automation as sa
    from tests.test_screen import FakeBackend
    win._tray(force=True)
    monkeypatch.setattr(sa, "_backend_factory", lambda: FakeBackend())
    t = win.core.tasks.create(Task(name="Live", type="screen", config={
        "steps": [{"action": "wait", "seconds": 30}], "countdown_seconds": 0, "step_delay": 0}))
    win.core.engine.submit(t.id, "manual", confirmed=True)
    assert pump(qapp, lambda: win.t_stop_screen.isEnabled())
    assert "Operating screen: Live" in win.pill.text()
    assert not any(w.isVisible() and w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint for w in qapp.topLevelWidgets())
    win.t_stop_screen.trigger()
    hp = dict(win.pages)["Execution History"]
    assert pump(qapp, lambda: hp.table.rowCount() == 1 and hp.table.item(0, 4).text() == "cancelled")
    assert pump(qapp, lambda: not win.t_stop_screen.isEnabled())
    assert "Operating screen" not in win.pill.text()


def test_every_screen_example_builds_its_support_files(win):
    from ui import examples
    xlsx, csvp = examples.live_sheet_files()
    assert xlsx.exists() and len(csvp.read_text().splitlines()) == 41 and "=D2*E2" in csvp.read_text()


def test_example_titles_say_whether_the_screen_is_operated():
    from ui import examples
    from models.task import Task
    for e in examples.build_examples()["file"] + examples.build_examples()["script"]:
        assert e["title"].startswith("[Background]"), e["title"]
    assert all(e["title"].startswith("[On screen]") for e in examples.build_examples()["screen"])
    big = next(e for e in examples.build_examples()["screen"] if "Financial Report 2026" in e["title"])
    cfg = Task(name="x", type="screen", config=big["config"]).typed_config()
    est = len(cfg.steps) * cfg.step_delay
    for s in cfg.steps:
        if s.action == "type_table":
            for row in s.rows:
                for v in row:
                    est += cfg.cell_delay + (len(str(v)) * cfg.type_interval if v not in (None, "") else 0)
    assert est > 300, est   # runs for many minutes at a fixed, watchable pace (title says ~15-25 min)


def test_settings_reset_button_wipes_everything_with_confirmation(win, qapp, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    sp = dict(win.pages)["Settings"]
    t = win.core.tasks.create(Task(name="to-be-wiped", type="process", config={"action": "list"}))
    win.core.tasks.set_schedule(t.id, __import__("models.schedule", fromlist=["ScheduleSpec"]).ScheduleSpec(kind="daily", time="09:00"))
    win.core.settings.update(theme="light")
    tp = dict(win.pages)["Tasks"]
    pump(qapp, lambda: tp.table.rowCount() == 1)

    # declining the first confirmation changes nothing
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Cancel))
    sp.reset_everything()
    assert win.core.tasks.list()

    # confirming but typing the wrong word also changes nothing
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("nope", True)))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    sp.reset_everything()
    assert win.core.tasks.list()

    # typing RESET actually wipes it, and the open UI reflects it immediately
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("RESET", True)))
    sp.reset_everything()
    assert win.core.tasks.list() == []
    assert win.core.settings.get().theme == "dark"
    pump(qapp, lambda: tp.table.rowCount() == 0)


def test_pro_example_loads_into_the_editor_with_editable_timings(win, qapp, tmp_path, monkeypatch):
    """Picking the PRO example fills the form, creates its fresh files, and every pacing value stays editable
    (the user asked to tune typing / cell / row timing when editing the task)."""
    monkeypatch.setenv("DESKPILOT_HOME", str(tmp_path))
    d = TaskDialog(win)
    idx = next(i for i in range(d.example.count()) if "PRO - 1,200 rows" in d.example.itemText(i))
    d.example.setCurrentIndex(idx)
    vals = d.form.values()
    assert vals["type_interval"] == 0.18 and vals["cell_delay"] == 0.8 and vals["row_delay"] == 1.2
    assert vals["type_variation"] == 0.35 and len(vals["steps"]) > 300
    assert d.timeout.value() > 6 * 3600
    from ui import examples
    assert (examples._ex_dir() / "Financial Report 2026 PRO.xlsx").exists()
    # change the pacing in the form and save: the saved task carries the new numbers
    d.form.widgets["type_interval"].setValue(0.5)
    d.form.widgets["row_delay"].setValue(3.0)
    d.form.widgets["type_variation"].setValue(0.1)
    d._save()
    cfg = d.result_task.typed_config()
    assert (cfg.type_interval, cfg.row_delay, cfg.type_variation) == (0.5, 3.0, 0.1)
