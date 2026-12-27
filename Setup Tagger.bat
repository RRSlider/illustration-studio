@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python tagger.py setup
) else (
  py -3 tagger.py setup
)
if errorlevel 1 (
  echo Check that Python 3.10 or newer is installed and review the error above.
  pause
  exit /b 1
)
pause
