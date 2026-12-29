"""PMMP entry point."""

from __future__ import annotations

import sys


def main():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from . import __appname__, __fullname__, __version__
    from .style import QSS
    from .widgets import app_icon

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.Round
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__appname__)
    app.setApplicationDisplayName(__fullname__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("PMMP")
    app.setDesktopFileName("pmmp")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(app_icon())

    from .window import MainWindow

    win = MainWindow()
    win.show()
    # ensure scan threads are cancelled/joined on any quit path
    app.aboutToQuit.connect(win.close)

    # hidden self-test hook: --screenshot <path> [delay_ms]
    if "--screenshot" in sys.argv:
        i = sys.argv.index("--screenshot")
        path = sys.argv[i + 1] if i + 1 < len(sys.argv) else "/tmp/pmmp_shot.png"
        delay = int(sys.argv[i + 2]) if i + 2 < len(sys.argv) and sys.argv[i + 2].isdigit() else 1200
        from PySide6.QtCore import QTimer

        def shoot():
            win.grab().save(path)
            app.quit()

        QTimer.singleShot(delay, shoot)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()