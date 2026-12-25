"""Entry point for Miku Clicker — foreground auto-clicker & combo tool for browser cloud games."""

from __future__ import annotations

import atexit
from pathlib import Path
import sys

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.engine import ClickerEngine
from core.storage import ConfigStore
from ui.main_window import MainWindow
from ui.mini_overlay import ChibiMiniOverlay


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Miku Clicker")

    bundle_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    assets_dir = bundle_dir / "assets"
    app_dir = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )
    store = ConfigStore(app_dir / "config.json")
    cfg = store.load()

    icon_path = assets_dir / "chibi_miku_idle.png"
    app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    engine = ClickerEngine()
    engine.start_hooks()
    atexit.register(engine.shutdown)

    mini_overlay = ChibiMiniOverlay(assets_dir)
    if cfg.mini_overlay_x is not None and cfg.mini_overlay_y is not None:
        mini_overlay.move(cfg.mini_overlay_x, cfg.mini_overlay_y)
    else:
        screen = app.primaryScreen().availableGeometry()
        mini_overlay.move(screen.right() - mini_overlay.width() - 28, screen.top() + 80)

    window = MainWindow(assets_dir, store, cfg, engine, mini_overlay)
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)

    # System tray icon
    tray = QSystemTrayIcon(app_icon, app)
    tray.setToolTip("Miku Clicker")
    tray_menu = QMenu()
    act_show = QAction("打开主界面", tray_menu)
    act_mini = QAction("显示/隐藏 Q版悬浮条", tray_menu)
    act_quit = QAction("退出", tray_menu)
    act_show.triggered.connect(window.restore_and_raise)
    act_mini.triggered.connect(lambda: window._btn_mini.setChecked(not window._btn_mini.isChecked()))

    def _quit_all() -> None:
        engine.shutdown()
        tray.hide()
        mini_overlay.close()
        window.close()
        app.quit()

    act_quit.triggered.connect(_quit_all)
    mini_overlay.quit_requested.connect(_quit_all)
    window._btn_close.clicked.disconnect()
    window._btn_close.clicked.connect(_quit_all)

    tray_menu.addAction(act_show)
    tray_menu.addAction(act_mini)
    tray_menu.addSeparator()
    tray_menu.addAction(act_quit)
    tray.setContextMenu(tray_menu)
    tray.activated.connect(
        lambda reason: window.restore_and_raise()
        if reason == QSystemTrayIcon.Trigger
        else None
    )
    tray.show()

    window.show()
    if cfg.show_mini_overlay:
        mini_overlay.show()

    exit_code = app.exec()
    engine.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
