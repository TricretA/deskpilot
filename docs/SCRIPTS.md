# Writing scripts for DeskPilot

```text
HOW TO GET A SCRIPT THAT WORKS WITH DESKPILOT

1. Ask an AI (copy this prompt, then describe what you need at the end):
-----------------------------------------------------------------
Write a Python 3 script (standard library only) for the DeskPilot automation app.
Requirements:
- It must run unattended: no input(), no GUI windows, no prompts.
- Take any settings as command-line arguments (sys.argv) with sensible defaults.
- Print progress to stdout; print errors to stderr; exit 0 on success, non-zero on failure.
- Finish in under 60 seconds unless I say otherwise.
- Do not simulate keyboard or mouse input and do not touch other programs' windows.
- Add a short comment at the top saying what it does and what arguments it takes.
(For PowerShell: same rules, using param() and Write-Output / Write-Error, `exit 1` on failure.)
What I need the script to do: <describe it here>
-----------------------------------------------------------------

2. Save it as a .py or .ps1 file (for example in the DeskPilot Scripts folder).
3. READ it. Only approve scripts you understand.
4. Settings > Approved scripts > "Approve script..." and pick the file.
5. Tasks > New task > type "Script" > pick the file, put arguments in "Arguments" (for example:  "C:/My Reports"  ).
6. Run now, then check Execution History for the output and any error.

If you edit the file later, DeskPilot refuses to run it until you approve it again (it checks the file's SHA-256).
Python scripts need Python installed and on PATH when you use the packaged DeskPilot.exe.

```
