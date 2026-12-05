"""Entry point of Koin, the KDE Plasma (Qt 6 / Kirigami) personal finance app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import shiboken6
from PySide6.QtCore import QEvent, QObject, QTimer, QUrl
from PySide6.QtGui import QAction, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import APP_ID, __version__
from .backend import KoinkBackend
from .i18n import install_translators, tr


class _ActivityFilter(QObject):
    """Registra eventos de interação do usuário para o temporizador de inatividade."""

    def __init__(self, backend: KoinkBackend, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._backend = backend

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # type: ignore[override]
        if event.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
            QEvent.Type.Wheel,
            QEvent.Type.TouchBegin,
        ):
            self._backend.recordActivity()
        return False


def _data_file(name: str) -> Path:
    """Finds a file of the data/ folder, both in the source tree and in an installed copy."""
    here = Path(__file__).resolve().parent
    for base in (here / "data", here.parent / "data"):
        if (base / name).is_file():
            return base / name
    return here.parent / "data" / name


def main() -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
    QQuickStyle.setStyle(os.environ["QT_QUICK_CONTROLS_STYLE"])

    app = QApplication(sys.argv)
    app.setApplicationName("Koin")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("MarleyS439")
    app.setOrganizationDomain("marleys439.github.io")
    app.setDesktopFileName(APP_ID)
    install_translators(app)
    app.setApplicationDisplayName("Koin")
    svg_fallback = str(_data_file(f"{APP_ID}.svg"))
    tray_svg_fallback = str(_data_file(f"{APP_ID}-symbolic.svg"))
    app_icon = QIcon.fromTheme(APP_ID, QIcon(svg_fallback))
    tray_icon = QIcon.fromTheme(f"{APP_ID}-symbolic", QIcon(tray_svg_fallback))
    app.setWindowIcon(app_icon)
    app.setQuitOnLastWindowClosed(False)

    backend = KoinkBackend()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    icon_source = APP_ID if QIcon.hasThemeIcon(APP_ID) else QUrl.fromLocalFile(svg_fallback).toString()
    engine.rootContext().setContextProperty("appIconSource", icon_source)

    qml_file = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    if not engine.rootObjects():
        return 1

    root_win = engine.rootObjects()[0]
    activity_filter = _ActivityFilter(backend, root_win)
    root_win.installEventFilter(activity_filter)

    def show_window() -> None:
        root_win.show()
        root_win.raise_()
        root_win.requestActivate()

    tray_ok = QSystemTrayIcon.isSystemTrayAvailable()
    backend.set_tray_available(tray_ok)
    tray: QSystemTrayIcon | None = None

    if tray_ok:
        tray = QSystemTrayIcon(tray_icon, app)
        tray.setToolTip(tr("Koin — personal finance"))
        menu = QMenu()
        act_open = QAction(tr("Open Koin"), menu)
        act_open.triggered.connect(show_window)
        act_backup = QAction(tr("Back Up Now"), menu)
        act_backup.triggered.connect(backend.runBackupNow)
        act_quit = QAction(tr("Quit"), menu)
        act_quit.triggered.connect(app.quit)
        menu.addAction(act_open)
        menu.addAction(act_backup)
        menu.addSeparator()
        menu.addAction(act_quit)
        tray.setContextMenu(menu)

        def on_tray_activated(reason: QSystemTrayIcon.ActivationReason) -> None:
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                if root_win.isVisible():
                    root_win.hide()
                else:
                    show_window()

        tray.activated.connect(on_tray_activated)
        tray.show()
    else:
        app.setQuitOnLastWindowClosed(True)

    def on_visibility_changed(visible: bool) -> None:
        if not visible:
            backend.handleWindowHidden()
            engine.collectGarbage()
            engine.trimComponentCache()
            backend.trimMemory()
        else:
            backend.recordActivity()

    root_win.visibleChanged.connect(on_visibility_changed)

    QTimer.singleShot(250, backend.refreshOllamaModels)
    app.aboutToQuit.connect(backend.backupOnExitIfNeeded)
    rc = app.exec()
    # Destrói a interface antes do backend para evitar avisos "backend is null" ao sair
    root_win.removeEventFilter(activity_filter)
    shiboken6.delete(engine)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
