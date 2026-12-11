"""Application start-up."""

from __future__ import annotations

import sys


def main() -> None:
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    from hotbarshuffle import APP_NAME, __version__
    from hotbarshuffle.config import config_dir, load_config
    from hotbarshuffle.library import Library
    from hotbarshuffle.ui import theme
    from hotbarshuffle.ui.main_window import MainWindow

    if sys.platform == "win32":
        import ctypes

        # Own taskbar group and icon, not the generic Python one.
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HotbarShuffle.App")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    theme.apply_theme(app)
    app.setWindowIcon(theme.app_icon())

    # Two copies would both switch slots on each click.
    lock = QLockFile(str(config_dir() / "instance.lock"))
    if not lock.tryLock(200):
        QMessageBox.information(None, APP_NAME, f"{APP_NAME} is already running.")
        return

    cfg = load_config()
    library = Library.load(config_dir() / "library.json")
    window = MainWindow(cfg, library)
    window.show()
    code = app.exec()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()
