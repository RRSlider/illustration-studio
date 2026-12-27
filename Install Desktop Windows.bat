@echo off
setlocal
cd /d "%~dp0"
set "BASE=%LOCALAPPDATA%\IllustrationStudioDev"
if not exist "%BASE%\app" mkdir "%BASE%\app"
if not exist "%BASE%\env\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv "%BASE%\env" || goto fail
  ) else (
    py -3 -m venv "%BASE%\env" || goto fail
  )
)
"%BASE%\env\Scripts\python.exe" -m pip install PySide6==6.12.1 numpy pillow onnxruntime || goto fail
"%BASE%\env\Scripts\python.exe" vision.py || goto fail
for %%F in (desktop.py batch.py updater.py hardware.py gallery_sources.py optimizer.py postcheck.py projects.py studio.py tagger.py train_project.py vision.py index.html projects.js studio-icon.svg) do copy /Y "%%F" "%BASE%\app\" >nul || goto fail
copy /Y updater.py "%BASE%\launch.py" >nul || goto fail
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Programs'),'Illustration Studio Dev.lnk')); $s.TargetPath=$env:BASE+'\env\Scripts\pythonw.exe'; $s.Arguments='launch.py'; $s.WorkingDirectory=$env:BASE; $s.Save()" || goto fail
echo Open Illustration Studio Dev from Start.
pause
exit /b 0
:fail
echo Installation failed. Check Python, venv, and internet access.
pause
exit /b 1
