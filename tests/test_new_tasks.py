import http.server
import os
import threading
import time
import zipfile

import pytest

from automation import chain, download, file_operations, notify, textfile
from automation.base import AutomationError, Cancelled
from models.task import Task
from tests.test_automation import ctx, ftask


def test_zip_and_older_than_filter(tmp_path):
    src, out = tmp_path / "s", tmp_path / "o"
    (src / "sub").mkdir(parents=True)
    (src / "new.txt").write_text("n"); (src / "sub" / "old.txt").write_text("o")
    old = time.time() - 90 * 86400
    os.utime(src / "sub" / "old.txt", (old, old))
    c = ctx(); file_operations.run(ftask(operation="zip", source=str(src), destination=str(out)), c)
    z = zipfile.ZipFile(next(out.glob("*.zip")))
    assert sorted(z.namelist()) == ["new.txt", "sub/old.txt"] or sorted(z.namelist()) == ["new.txt", "sub\\old.txt"]
    # only files older than 30 days are moved
    arch = tmp_path / "arch"
    file_operations.run(ftask(operation="move", source=str(src), destination=str(arch), recursive=True,
                              older_than_days=30), ctx())
    assert (arch / "sub" / "old.txt").exists() and (src / "new.txt").exists()
    with pytest.raises(AutomationError, match="inside"):
        file_operations.run(ftask(operation="zip", source=str(src), destination=str(src / "z")), ctx())


def test_textfile_append_overwrite_and_placeholders(tmp_path):
    p = tmp_path / "d" / "log.txt"
    t = lambda mode: Task(name="t", type="textfile", config={"path": str(p), "text": "done {date} {time}", "mode": mode})
    textfile.run(t("append"), ctx()); textfile.run(t("append"), ctx())
    lines = p.read_text().splitlines()
    assert len(lines) == 2 and "{date}" not in lines[0] and lines[0].startswith("done 20")
    textfile.run(t("overwrite"), ctx())
    assert len(p.read_text().splitlines()) == 1


def test_notify_calls_back():
    got = []
    c = ctx(); c.notify = lambda title, msg: got.append((title, msg))
    notify.run(Task(name="n", type="notify", config={"title": "Hi", "message": "Stretch {date}"}), c)
    assert got and got[0][0] == "Hi" and "{date}" not in got[0][1]


class _H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/big":
            body = b"x" * (3 * 1048576)
        elif self.path == "/missing":
            self.send_error(404); return
        else:
            body = b"hello-file"
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def web():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


def dtask(url, dest, **kw):
    return Task(name="d", type="download", config={"url": url, "destination": str(dest), **kw})


def test_download_names_dedupes_and_limits(web, tmp_path):
    download.run(dtask(web + "/a/report.txt", tmp_path), ctx())
    download.run(dtask(web + "/a/report.txt", tmp_path), ctx())
    assert (tmp_path / "report.txt").read_text() == "hello-file" and (tmp_path / "report (1).txt").exists()
    download.run(dtask(web + "/x", tmp_path, filename="named.bin"), ctx())
    assert (tmp_path / "named.bin").exists()
    with pytest.raises(AutomationError, match="limit"):
        download.run(dtask(web + "/big", tmp_path, filename="big.bin", max_mb=1), ctx())
    assert not (tmp_path / "big.bin").exists()                      # partial file removed
    with pytest.raises(AutomationError, match="Download failed"):
        download.run(dtask(web + "/missing", tmp_path), ctx())
    with pytest.raises(Exception):
        dtask("ftp://x/y", tmp_path)


def test_chain_runs_in_order_stops_on_failure_and_blocks_nesting(tmp_path):
    a = Task(id=1, name="A", type="textfile", config={"path": str(tmp_path / "o.txt"), "text": "one"})
    b = Task(id=2, name="B", type="textfile", config={"path": str(tmp_path / "o.txt"), "text": "two"})
    bad = Task(id=3, name="Bad", type="file", config={"operation": "copy", "source": str(tmp_path / "no"), "destination": str(tmp_path)})
    nest = Task(id=4, name="N", type="chain", config={"tasks": ["A"]})
    reg = {t.name: t for t in (a, b, bad, nest)}

    def mk(names, **kw):
        c = ctx(); c.get_task_by_name = reg.get
        return Task(name="chain", type="chain", config={"tasks": names, **kw}), c

    t, c = mk(["A", "B"]); chain.run(t, c)
    assert (tmp_path / "o.txt").read_text().splitlines() == ["one", "two"] and "Chain completed" in c.output()
    t, c = mk(["Bad", "A"])
    with pytest.raises(AutomationError, match="stopped at step 1"): chain.run(t, c)
    assert (tmp_path / "o.txt").read_text().splitlines() == ["one", "two"]          # step 2 never ran
    t, c = mk(["Bad", "A"], stop_on_failure=False)
    with pytest.raises(AutomationError, match="1 chain step"): chain.run(t, c)
    t, c = mk(["N"]);
    with pytest.raises(AutomationError, match="other chains"): chain.run(t, c)
    t, c = mk(["Missing"])
    with pytest.raises(AutomationError, match="not found"): chain.run(t, c)


def test_excel_append_row_and_templates_and_gridcraft_style_default(tmp_path):
    import openpyxl
    from automation import excel_automation as ex
    p = tmp_path / "log.xlsx"
    mk = lambda: Task(name="x", type="excel", config={"workbook": str(p), "create_if_missing": True,
        "steps": [{"action": "append_row", "values": [["{date}", "done", 5]]}]})
    assert mk().config["backend"] == "file"            # default never touches Microsoft Excel
    ex.run(mk(), ctx()); ex.run(mk(), ctx())
    ws = openpyxl.load_workbook(p).active
    assert ws.max_row == 2 and ws["B2"].value == "done" and ws["A1"].value.startswith("20")


def test_excel_auto_falls_back_to_file_when_excel_broken(tmp_path, monkeypatch):
    from automation import excel_automation as ex
    monkeypatch.setattr(ex, "excel_available", lambda: True)
    class Broken:
        def __init__(self, *a): raise RuntimeError("unlicensed")
    from models.task import ExcelConfig
    cfg = ExcelConfig(workbook=str(tmp_path / "a.xlsx"), create_if_missing=True, backend="auto")
    eng = ex.open_engine(cfg, tmp_path / "a.xlsx", {"excel": Broken, "openpyxl": ex.OpenpyxlEngine})
    assert eng.name == "openpyxl"


def test_open_after_uses_default_app(tmp_path, monkeypatch):
    from automation import excel_automation as ex, launch
    opened = []
    monkeypatch.setattr(launch, "open_document", lambda p, c: opened.append(p))
    t = Task(name="x", type="excel", config={"workbook": str(tmp_path / "o.xlsx"), "create_if_missing": True, "open_after": True})
    ex.run(t, ctx())
    assert opened == [tmp_path / "o.xlsx"]
