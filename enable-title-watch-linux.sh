#!/bin/sh
# Optional user-session title discovery. No model loading or hidden image queue.
set -eu
base="$HOME/.local/share/illustration-studio-dev/desktop"
units="$HOME/.config/systemd/user"
test -x "$base/env/bin/python" && test -f "$base/launch.py" || { echo "Install Illustration Studio Dev first."; exit 1; }
mkdir -p "$units"
cat > "$base/title-check.py" <<'PY'
import sys, shutil, subprocess
from pathlib import Path
import launch

base = Path(__file__).resolve().parent
folder = launch.folder(base, launch.config(base).get("current", "optimizer-app"))
sys.path.insert(0, str(folder))
import gallery_sources as galleries

if hasattr(galleries, "search_due"):
    count = 0
    for _ in range(12):
        n = galleries.search_due()
        if n is None:
            break
        count += n
    if count and shutil.which("notify-send"):
        subprocess.run(["notify-send", "Illustration Studio Dev",
                        f"{count} new gallery matches. Open the watchlist to review."])
PY
cat > "$units/illustration-dev-titles.service" <<'UNIT'
[Unit]
Description=Illustration Studio Dev public gallery title checks

[Service]
Type=oneshot
ExecStart="%h/.local/share/illustration-studio-dev/desktop/env/bin/python" -B "%h/.local/share/illustration-studio-dev/desktop/title-check.py"
TimeoutStartSec=15min
UNIT
cat > "$units/illustration-dev-titles.timer" <<'UNIT'
[Unit]
Description=Check due Studio title watches while signed in

[Timer]
OnStartupSec=2min
OnUnitActiveSec=5min
AccuracySec=30s

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now illustration-dev-titles.timer
