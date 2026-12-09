"""Run several existing tasks in order as one workflow, sharing this run's timeout and cancellation."""
from __future__ import annotations

import dataclasses

from automation.base import AutomationError, RunContext
from models.task import ChainConfig, Task


def run(task: Task, ctx: RunContext) -> None:
    from automation import HANDLERS
    handlers = ctx.handlers or HANDLERS
    cfg: ChainConfig = task.typed_config()
    failures = 0
    for i, name in enumerate(cfg.tasks, 1):
        ctx.check()
        member = ctx.get_task_by_name(name)
        if member is None:
            raise AutomationError(f"Chain step {i}: task '{name}' not found")
        if member.type == "chain":
            raise AutomationError(f"Chain step {i}: chains cannot contain other chains")
        ctx.say(f"== Step {i}/{len(cfg.tasks)}: {name} ==")
        sub = dataclasses.replace(ctx, task_id=member.id, authorized=member.authorized)  # shares output buffer
        try:
            handlers[member.type](member, sub)
        except AutomationError as e:
            failures += 1
            ctx.say(f"Step {i} failed: {e}")
            if cfg.stop_on_failure:
                raise AutomationError(f"Chain stopped at step {i} ('{name}'): {e}") from None
    if failures:
        raise AutomationError(f"{failures} chain step(s) failed")
    ctx.say("Chain completed.")
