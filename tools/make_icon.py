"""Generate the PMMP application icon PNG using the app's own drawing code."""

import sys

sys.path.insert(0, "/root/PM-Music")

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv[:1])

from pmmp.widgets import app_icon_pixmap

size = int(sys.argv[2]) if len(sys.argv) > 2 else 512
out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/opencode/pmmp-icon.png"
app_icon_pixmap(size).save(out)
print(f"wrote {out} ({size}x{size})")