"""Real Chromium against a local HTTP server (skipped if Playwright / a browser is unavailable)."""
import glob
import http.server
import os
import threading

import pytest

pytest.importorskip("playwright")
from automation import browser_automation
from automation.base import AutomationError
from models.task import Task
from tests.test_automation import ctx

PAGE = b"""<html><body><h1 id=t>Hello DeskPilot</h1>
<input id=q><button id=go onclick="document.getElementById('out').innerText='got:'+document.getElementById('q').value">Go</button>
<p id=out></p><a id=dl href="/file.txt">download</a><a id=away href="/redirect">away</a></body></html>"""


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path == "/file.txt":
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="file.txt"'); self.end_headers()
            self.wfile.write(b"payload")
        elif self.path == "/redirect":
            self.send_response(302); self.send_header("Location", f"http://localhost:{self.server.server_port}/"); self.end_headers()
        else:
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(PAGE)


@pytest.fixture(scope="module")
def server():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_port
    s.shutdown()


def chrome():
    if os.name == "nt":
        return ""   # use Edge via channel
    hits = glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")
    return hits[0] if hits else None


def btask(port, steps, authorized=False, tmp=None):
    exe = chrome()
    if exe is None:
        pytest.skip("no browser available")
    return Task(name="b", type="browser", authorized=authorized, config={
        "allowed_domains": ["127.0.0.1"], "start_url": f"http://127.0.0.1:{port}/", "steps": steps,
        "executable_path": exe, "download_dir": str(tmp) if tmp else ""})


def test_extract_fill_click_download(server, tmp_path):
    steps = [{"action": "extract", "selector": "#t"},
             {"action": "fill", "selector": "#q", "value": "abc"},
             {"action": "click", "selector": "#go"},
             {"action": "extract", "selector": "#out"},
             {"action": "download", "selector": "#dl"}]
    c = ctx(timeout=60)
    browser_automation.run(btask(server, steps, True, tmp_path), c)
    out = c.output()
    assert "Hello DeskPilot" in out and "got:abc" in out
    assert (tmp_path / "file.txt").read_text() == "payload"


def test_fill_requires_authorization(server):
    with pytest.raises(AutomationError, match="authorized"):
        browser_automation.run(btask(server, [{"action": "fill", "selector": "#q", "value": "x"}]), ctx(timeout=60))


def test_navigation_outside_allowed_domain_is_blocked(server):
    with pytest.raises(AutomationError, match="outside allowed"):
        browser_automation.run(btask(server, [{"action": "click", "selector": "#away"}]), ctx(timeout=60))


def test_direct_url_download(server, tmp_path):
    steps = [{"action": "download", "url": f"http://127.0.0.1:{server}/file.txt"}]
    browser_automation.run(btask(server, steps, tmp=tmp_path), ctx(timeout=60))
    assert (tmp_path / "file.txt").exists()
