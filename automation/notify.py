"""Visible desktop reminder (tray balloon, or a message box when there is no tray)."""
from automation.base import RunContext, expand_vars
from models.task import NotifyConfig, Task


def run(task: Task, ctx: RunContext) -> None:
    cfg: NotifyConfig = task.typed_config()
    msg = expand_vars(cfg.message)
    ctx.notify(cfg.title, msg)
    ctx.say(f"Notification shown: {cfg.title} - {msg}")
