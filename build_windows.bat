@echo off
REM Build DeskPilot.exe (run from the project folder on Windows, Python 3.12+)
python -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat
python -m pip install -r requirements-dev.txt || exit /b 1
python -m pytest -q || exit /b 1
python tools\make_icon.py
pyinstaller deskpilot.spec --noconfirm || exit /b 1
echo Verifying the packaged build...
dist\DeskPilot\DeskPilot.exe --self-test || exit /b 1
echo OK: dist\DeskPilot\DeskPilot.exe
