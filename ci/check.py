"""Check the release on the current OS with Python, Node and PySide6 installed."""
import os, subprocess, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
for command in ([sys.executable,"ui/build.py","--check"],
                [sys.executable,"-m","unittest","discover","-s","tests"],
                ["node","tests/ui.cjs"],
                [sys.executable,"desktop.py","--self-test"]):
    subprocess.run(command,check=True,env=dict(os.environ, QT_QPA_PLATFORM="offscreen",
        QT_QUICK_BACKEND="software",QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu"))
