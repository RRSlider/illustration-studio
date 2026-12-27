#!/bin/sh
set -eu
cd "$(dirname "$0")"
base="$HOME/.local/share/illustration-studio-dev/desktop"
menu="$HOME/.local/share/applications"
mkdir -p "$base/optimizer-app" "$menu"
if [ ! -x "$base/env/bin/python" ]; then python3 -m venv "$base/env"; fi
"$base/env/bin/python" -m pip install 'PySide6==6.12.1' numpy pillow onnxruntime
"$base/env/bin/python" vision.py
cp desktop.py batch.py updater.py hardware.py gallery_sources.py optimizer.py postcheck.py projects.py studio.py tagger.py train_project.py vision.py index.html projects.js studio-icon.svg "$base/optimizer-app/"
cp updater.py "$base/launch.py"
extra=
if [ "${1:-}" = "--local-cpu" ]; then extra=--local-cpu; fi
cat >"$menu/illustration-studio-dev.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=Illustration Studio Dev
Comment=Illustrate, compare references and prepare LoRA projects
Exec="$base/env/bin/python" "$base/launch.py" $extra
Icon=$base/optimizer-app/studio-icon.svg
Terminal=false
Categories=Graphics;2DGraphics;
StartupNotify=true
ENTRY
chmod 755 "$menu/illustration-studio-dev.desktop"
if command -v update-desktop-database >/dev/null; then update-desktop-database "$menu"; fi
echo 'Open Illustration Studio Dev from Applications.'
