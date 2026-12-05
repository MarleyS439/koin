"""Opens the real Koin window offscreen with fictional sample data and saves screenshots.

Called by tools/screenshots.sh with a throwaway HOME, so no real data is ever read.
Usage: screenshot_capture.py REPO_DIR OUT_DIR SUFFIX
"""

from __future__ import annotations

import datetime
import json
import os
import random
import sys
from pathlib import Path

REPO, OUT, SUFFIX = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, REPO)
sys.argv = ["koin"]

home = Path.home()
if not str(home).startswith(("/tmp", os.environ.get("TMPDIR", "/tmp"))) and "scratchpad" not in str(home):
    raise SystemExit(f"refusing to run with a real HOME ({home}); use tools/screenshots.sh")

from PySide6.QtCore import QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QCursor, QGuiApplication, QMouseEvent  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402

from koin import backend as backend_mod  # noqa: E402
from koin import main as main_mod  # noqa: E402
from koin.oinkoin_format import OinkoinLedger, ScheduledItem  # noqa: E402


def ms(d: datetime.datetime) -> int:
    return int(d.timestamp() * 1000)


def build_sample_data(data_dir: Path) -> None:
    """Fictional household budget in the system currency (USD for en_US)."""
    rnd = random.Random(42)
    today = datetime.datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    led = OinkoinLedger.empty()
    led.update_wallet(1, "Checking", 1800.0, "#3daee9")
    savings = led.add_wallet("Savings", 6500.0, "#27ae60")
    cash = led.add_wallet("Cash", 200.0, "#f67400")
    for name, ctype, color, cls in [
        ("Rent", 0, "#8e44ad", "fixed"),
        ("Groceries", 0, "#e67e22", "variable"),
        ("Dining out", 0, "#da4453", "variable"),
        ("Transport", 0, "#1abc9c", "variable"),
        ("Utilities", 0, "#2980b9", "fixed"),
        ("Subscriptions", 0, "#9b59b6", "fixed"),
        ("Health", 0, "#16a085", "variable"),
        ("Freelance", 1, "#27ae60", "variable"),
    ]:
        led.add_category(name, ctype, color, cls)
    led.set_category_classification("Salary", 1, "fixed")

    start = (today.replace(day=1) - datetime.timedelta(days=95)).replace(day=1)
    day = start
    while day <= today:
        if day.day == 1:
            led.add_record("expense", 1450.0, 1, "Apartment rent", "Rent", datetime_ms=ms(day.replace(hour=9)))
            led.add_record("expense", 15.99, 1, "Music streaming", "Subscriptions", datetime_ms=ms(day.replace(hour=10)))
        if day.day == 3:
            led.add_record("income", 4200.0, 1, "Monthly salary", "Salary", datetime_ms=ms(day.replace(hour=8)), tags=["work"])
        if day.day == 8:
            led.add_record("expense", round(rnd.uniform(95, 140), 2), 1, "Electricity & water", "Utilities", datetime_ms=ms(day.replace(hour=18)))
            led.add_record("transfer", 400.0, 1, "Monthly savings", None, transfer_wallet_id=int(savings["id"]), datetime_ms=ms(day.replace(hour=19)))
        if day.day == 12:
            led.add_record("expense", 59.9, 1, "Internet", "Utilities", datetime_ms=ms(day.replace(hour=11)))
        if day.weekday() == 5:
            led.add_record("expense", round(rnd.uniform(70, 135), 2), 1, "Weekly groceries", "Groceries", datetime_ms=ms(day.replace(hour=10)), tags=["home"])
        if day.weekday() in (4, 6) and rnd.random() < 0.7:
            led.add_record("expense", round(rnd.uniform(18, 62), 2), 1, rnd.choice(["Pizza night", "Lunch with friends", "Coffee & cake", "Sushi"]), "Dining out", datetime_ms=ms(day.replace(hour=20)))
        if day.weekday() < 5 and rnd.random() < 0.35:
            led.add_record("expense", round(rnd.uniform(2.5, 4.5), 2), int(cash["id"]), "Bus ticket", "Transport", datetime_ms=ms(day.replace(hour=8, minute=15)))
        if day.day == 20 and rnd.random() < 0.8:
            led.add_record("income", round(rnd.uniform(450, 900), 2), 1, "Website project", "Freelance", datetime_ms=ms(day.replace(hour=15)), tags=["work"])
        if day.day == 24 and rnd.random() < 0.5:
            led.add_record("expense", round(rnd.uniform(25, 80), 2), 1, "Pharmacy", "Health", datetime_ms=ms(day.replace(hour=17)))
        day += datetime.timedelta(days=1)

    led.set_budget("Groceries", 480.0)
    led.set_budget("Dining out", 160.0)
    led.set_budget("Transport", 60.0)
    vault = led.add_vault("Emergency fund", 3200.0, 10000.0, "#8e44ad", "Six months of expenses")
    led.add_vault("Summer trip", 850.0, 1500.0, "#1d99f3", "")
    led.move_vault_funds(int(vault["id"]), "deposit", 250.0, 1, "Monthly top-up", ms(today - datetime.timedelta(days=3)))

    def next_on(dom: int) -> datetime.datetime:
        d = today.replace(day=dom, hour=9)
        if d <= today:
            d = (d.replace(day=1) + datetime.timedelta(days=32)).replace(day=dom)
        return d

    led.schedules = [
        ScheduledItem(1, "Apartment rent", -1450.0, ms(next_on(1)), 1, "Rent", 0),
        ScheduledItem(2, "Internet", -59.9, ms(next_on(12)), 1, "Utilities", 0),
        ScheduledItem(3, "Monthly salary", 4200.0, ms(next_on(3)), 1, "Salary", 1),
        ScheduledItem(4, "Car insurance", -320.0, ms(today + datetime.timedelta(days=9)), 1, "Transport", 0, frequency="yearly"),
    ]
    data_dir.mkdir(parents=True, exist_ok=True)
    led.save_koin_backup(data_dir / "koin_ledger.json", compact=True)
    settings = {
        "auto_backup_enabled": False,
        "notifications_enabled": False,
        "minimize_to_tray": False,
        "backup_dir": "/home/alex/Documents/Koin Backups",  # display only: backups are off
    }
    (data_dir / "settings.json").write_text(json.dumps(settings), encoding="utf-8")


build_sample_data(backend_mod.APP_DATA_DIR)
# No Ollama call while capturing (it would show a "no model" notice).
backend_mod.KoinkBackend.refreshOllamaModels = lambda self: None
_backend: list = []
_orig_init = backend_mod.KoinkBackend.__init__


def _init(self, *args, **kwargs):  # keeps a handle on the backend to pick periods
    _orig_init(self, *args, **kwargs)
    _backend.append(self)


backend_mod.KoinkBackend.__init__ = _init

# (file name, tab, period in days for the summaries: -2 = this month)
PAGES = [
    ("overview", 0, -2),
    ("transactions", 1, -2),
    ("calendar", 6, -2),
    ("budgets", 9, -2),
    ("forecast", 3, -2),
    ("wallets", 8, -2),
    ("insights", 5, 90),
    ("settings", 7, -2),
]


def window() -> QQuickWindow | None:
    wins = [w for w in QGuiApplication.topLevelWindows() if isinstance(w, QQuickWindow) and w.isVisible()]
    return max(wins, key=lambda w: w.width() * w.height()) if wins else None


def park_cursor() -> None:
    QCursor.setPos(5000, 5000)
    w = window()
    if w is not None:
        pos = QPointF(w.width() - 4, w.height() - 4)
        ev = QMouseEvent(QMouseEvent.Type.MouseMove, pos, pos, pos, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QGuiApplication.sendEvent(w, ev)


def resize() -> None:
    w = window()
    if w is not None:
        w.resize(1152, 720)
    park_cursor()


def show_page(tab: int, period: int) -> None:
    if _backend:
        _backend[0].setPeriod(period, "", "")
    w = window()
    if w is not None:
        w.setProperty("currentTab", tab)
    park_cursor()


def grab(name: str) -> None:
    w = window()
    if w is None:
        print("no window for", name, flush=True)
        return
    path = os.path.join(OUT, f"{name}{SUFFIX}.png")
    w.grabWindow().save(path)
    print("saved", path, flush=True)


steps: list[tuple[int, object]] = [(600, resize), (900, lambda: _backend and _backend[0].setCalendarMonth(-1))]
t = 7000  # let startup notices disappear
for name, tab, period in PAGES:
    steps.append((t, lambda tab=tab, period=period: show_page(tab, period)))
    steps.append((t + 1800, lambda name=name: grab(name)))
    t += 2600
steps.append((t + 500, lambda: os._exit(0)))


class CaptureApp(main_mod.QApplication):
    def exec(self) -> int:  # type: ignore[override]
        for delay, fn in steps:
            QTimer.singleShot(delay, fn)
        return super().exec()


main_mod.QApplication = CaptureApp
main_mod.main()
