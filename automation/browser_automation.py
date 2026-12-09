"""Optional Playwright automation restricted to explicitly allowed domains.

No CAPTCHA handling, no password-field filling, no stealth options.
"""
from __future__ import annotations

import os
from pathlib import Path

from automation.base import AutomationError, RunContext
from models.task import BrowserConfig, Task


def _launch_args(cfg: BrowserConfig) -> dict:
    """Edge ships with Windows, so 'auto' needs no browser download there."""
    args: dict = {"headless": cfg.headless}
    if cfg.executable_path:
        args["executable_path"] = cfg.executable_path
    elif cfg.browser == "auto":
        if os.name == "nt":
            args["channel"] = "msedge"
    elif cfg.browser in ("msedge", "chrome"):
        args["channel"] = cfg.browser
    return args


def run(task: Task, ctx: RunContext) -> None:
    cfg: BrowserConfig = task.typed_config()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise AutomationError(
            "Playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from None
    if any(s.action == "fill" for s in cfg.steps) and not task.authorized:
        raise AutomationError("Form filling requires the task to be authorized by the user")
    dl_dir = Path(cfg.download_dir).expanduser() if cfg.download_dir else Path.home() / "Downloads"

    def guard(page) -> None:
        if page.url not in ("about:blank", "") and not cfg.url_allowed(page.url):
            raise AutomationError(f"Navigated outside allowed domains: {page.url}")

    with sync_playwright() as p:
        browser = p.chromium.launch(**_launch_args(cfg))
        try:
            bctx = browser.new_context(accept_downloads=True)
            page = bctx.new_page()
            page.set_default_timeout(max(1000, min(30000, int(ctx.remaining() * 1000))))
            if cfg.start_url:
                page.goto(cfg.start_url)
                guard(page)
                ctx.say(f"opened {page.url}")
            for i, s in enumerate(cfg.steps, 1):
                ctx.check()
                if s.action == "goto":
                    page.goto(s.url)
                    ctx.say(f"{i}. goto {s.url}")
                elif s.action == "click":
                    page.click(s.selector)
                    ctx.say(f"{i}. click {s.selector}")
                elif s.action == "fill":
                    page.fill(s.selector, s.value)
                    ctx.say(f"{i}. fill {s.selector}")
                elif s.action == "extract":
                    text = page.inner_text(s.selector)[:5000]
                    ctx.say(f"{i}. extract {s.selector}:\n{text}")
                elif s.action == "download":
                    dl_dir.mkdir(parents=True, exist_ok=True)
                    if s.url:
                        resp = bctx.request.get(s.url)
                        name = Path(s.url.split("?")[0]).name or "download"
                        (dl_dir / name).write_bytes(resp.body())
                        ctx.say(f"{i}. downloaded {s.url} -> {dl_dir / name}")
                    else:
                        with page.expect_download() as d:
                            page.click(s.selector)
                        dest = dl_dir / d.value.suggested_filename
                        d.value.save_as(dest)
                        ctx.say(f"{i}. downloaded -> {dest}")
                guard(page)
        finally:
            browser.close()
