"""Handler registry: task type -> run(task, ctx)."""
from automation import browser_automation, chain, download, excel_automation, launch, notify, textfile, file_operations, process_management, screen_automation, script_execution

HANDLERS = {
    "file": file_operations.run,
    "script": script_execution.run,
    "browser": browser_automation.run,
    "process": process_management.run,
    "excel": excel_automation.run,
    "launch": launch.run,
    "download": download.run,
    "textfile": textfile.run,
    "notify": notify.run,
    "chain": chain.run,
    "screen": screen_automation.run,
}
