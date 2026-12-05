"""Ponte QObject entre o motor Oinkoin/Analytics, relatórios, Ollama, backups e Kirigami."""

from __future__ import annotations

import datetime
import gc
import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QLocale, QObject, QTimer, QUrl, Signal, Slot

from .analytics import (
    advance_schedule_ms,
    analyze_behavior,
    build_calendar_month,
    compute_budgets_status,
    forecast_cashflow,
    simulate_investment,
)
from .notifications import (
    build_daily_tip,
    current_day_slot,
    due_schedules_summary,
    send_desktop_notification,
)
from .oinkoin_format import (
    DEFAULT_BACKUP_DIR,
    OinkoinLedger,
    ScheduledItem,
    argb_str_to_hex,
    find_latest_oinkoin_backup,
    parse_csv_transactions,
)
from .fileio import atomic_write_text, restrict_permissions
from . import i18n, secret_store
from .i18n import tr
from .ollama_service import analyze_with_ollama, list_ollama_models
from .reports import export_csv, export_pdf, export_xlsx
from .security import (
    create_reset_file,
    extract_reset_code_from_file,
    generate_email_otp,
    hash_secret,
    is_encrypted_backup_file,
    send_recovery_email,
    verify_email_otp,
    verify_secret,
)

APP_DATA_DIR = Path.home() / ".local" / "share" / "koink"
SECRET_KEYS = ("smtp_password", "auto_backup_password")
MIN_PASSWORD_LEN = 6
AUTO_BACKUP_KEEP = 30
SAFETY_SNAPSHOT_KEEP = 15


class KoinkBackend(QObject):
    """Backend Qt6 exposto ao QML para gestão financeira Koin (Oinkoin)."""

    dataChanged = Signal()
    forecastChanged = Signal()
    investmentChanged = Signal()
    settingsChanged = Signal()
    ollamaChanged = Signal()
    lockChanged = Signal()
    privacyChanged = Signal()
    recoveryEmailResult = Signal(bool, str)  # ok, message
    backupPasswordRequired = Signal(str)  # file_path
    _emailSendDone = Signal(bool, str)
    _ollamaDone = Signal(str, bool)  # text_or_err, is_error
    statusMessage = Signal(str, bool)  # message, is_error

    def __init__(self, data_dir: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._data_dir = data_dir or APP_DATA_DIR
        self._data_dir.mkdir(parents=True, exist_ok=True)
        restrict_permissions(self._data_dir)
        self._secret_profile = str(self._data_dir.resolve())
        self._startup_warnings: list[str] = []
        self._koin_file = self._data_dir / "koin_ledger.json"
        self._ledger_file = self._data_dir / "ledger_obackup.json"
        self._schedules_file = self._data_dir / "schedules.json"
        self._fixed_file = self._data_dir / "fixed_records.json"
        self._settings_file = self._data_dir / "settings.json"

        self._filter_kind: str = "all"
        self._filter_query: str = ""
        self._filter_wallet_id: int = -1
        self._records_limit: int = 60
        self._has_more_records: bool = False
        self._forecast_days: int = 90
        self._period_days: int = -2  # -2=Mês Atual (padrão), -1=Tudo, 7,14,30,60,90, 0=Custom
        self._custom_start: str = ""
        self._custom_end: str = ""
        self._selected_wallet_id: int = -1
        today = datetime.date.today()
        self._cal_year: int = today.year
        self._cal_month: int = today.month

        self._settings = self._load_settings()
        i18n.set_currency(str(self._settings.get("currency") or ""))
        self._migrate_secrets_to_keyring()
        self._ledger = self._load_initial_ledger()
        self._behavior_cache: dict[str, Any] = {}
        self._forecast_cache: dict[str, Any] = {}
        self._investment_cache: dict[str, Any] = {}
        self._budgets_cache: list[dict[str, Any]] = []
        self._sorted_records_cache: list[dict[str, Any]] = []
        self._calendar_cache: dict[str, Any] = {}
        self._calendar_dirty: bool = True
        self._tray_available: bool = False

        self._ollama_models: list[str] = []
        self._ollama_busy: bool = False
        self._ollama_result: str = ""
        self._ollamaDone.connect(self._on_ollama_finished)
        self._emailSendDone.connect(self._on_email_send_finished)

        self._is_locked: bool = bool(self._settings.get("lock_enabled", False) and self._settings.get("lock_password_record"))
        self._failed_unlocks: int = int(self._settings.get("lock_failed_unlocks") or 0)
        self._lock_cooldown_until: int = int(self._settings.get("lock_cooldown_until") or 0)
        self._lockout_level: int = int(self._settings.get("lock_lockout_level") or 0)
        self._last_activity_at: float = time.monotonic()
        self._pending_otp_record: dict[str, Any] | None = None

        self._recompute_all()
        surplus = max(100.0, float(self._behavior_cache.get("avg_monthly_surplus") or 500.0))
        self.runInvestmentSim(
            max(0.0, round(self._ledger.total_balance() * 0.2, 2)),
            round(surplus, 2),
            12.0,
            10,
            4.5,
        )

        # Timer de 60s para backup automático e notificações (manhã/tarde/noite + vencimentos)
        self._timer = QTimer(self)
        self._timer.setInterval(60_000)
        self._timer.timeout.connect(self._on_periodic_tick)
        self._timer.start()

        # Timer de 15s para verificar bloqueio automático por inatividade
        self._inactivity_timer = QTimer(self)
        self._inactivity_timer.setInterval(15_000)
        self._inactivity_timer.timeout.connect(self._check_inactivity)
        self._inactivity_timer.start()

        # Verificação inicial (backup atrasado + avisos) logo após a interface abrir
        QTimer.singleShot(5_000, self._startup_checks)

    def _load_settings(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "auto_backup_enabled": True,
            "auto_backup_interval": 24,
            "auto_backup_unit": "hours",
            "backup_dir": str(DEFAULT_BACKUP_DIR),
            "last_backup_at": 0,
            "notifications_enabled": True,
            "minimize_to_tray": True,
            "last_notified_slots": {},
            "last_due_notified_date": "",
            "selected_ollama_model": "",
            "lock_enabled": False,
            "lock_password_record": None,
            "auto_lock_on_tray": True,
            "auto_lock_minutes": 0,
            "privacy_mode": False,
            "reset_code_record": None,
            "recovery_email": "",
            "smtp_host": "",
            "smtp_port": 587,
            "smtp_user": "",
            "smtp_password": "",
            "smtp_ssl": False,
            "encrypted_auto_backup": False,
            "auto_backup_password": "",
            "currency": "",
        }
        if self._settings_file.is_file():
            try:
                loaded = json.loads(self._settings_file.read_text(encoding="utf-8"))
                defaults.update(loaded)
            except Exception:
                pass
        return defaults

    def _save_settings(self) -> None:
        atomic_write_text(self._settings_file, json.dumps(self._settings, ensure_ascii=False, indent=2))

    # ---------------- Senhas no cofre do sistema ----------------
    def _migrate_secrets_to_keyring(self) -> None:
        """Move senhas gravadas em texto puro no settings.json para o KWallet."""
        changed = False
        for key in SECRET_KEYS:
            value = str(self._settings.get(key) or "")
            if not value:
                continue
            if secret_store.store_secret(key, value, self._secret_profile) and secret_store.load_secret(key, self._secret_profile) == value:
                self._settings[key] = ""
                self._settings[f"{key}_in_keyring"] = True
                changed = True
            else:
                self._startup_warnings.append(
                    tr("The system password vault is not available: passwords stay in settings.json (permission 600).")
                )
        if changed:
            self._save_settings()

    def _get_secret(self, key: str) -> str:
        value = str(self._settings.get(key) or "")
        if value:
            return value
        if self._settings.get(f"{key}_in_keyring"):
            return secret_store.load_secret(key, self._secret_profile) or ""
        return ""

    def _has_secret(self, key: str) -> bool:
        return bool(self._settings.get(key) or self._settings.get(f"{key}_in_keyring"))

    def _set_secret(self, key: str, value: str) -> None:
        if secret_store.store_secret(key, value, self._secret_profile):
            self._settings[key] = ""
            self._settings[f"{key}_in_keyring"] = True
        else:
            self._settings[key] = value
            self._settings[f"{key}_in_keyring"] = False
            self.statusMessage.emit(
                tr("The password vault (KWallet) is not available: password saved in the settings file."), True
            )

    # ---------------- Proteção contra perda de dados ----------------
    @staticmethod
    def _prune(directory: Path, patterns: tuple[str, ...], keep: int) -> None:
        files: list[Path] = []
        for pat in patterns:
            files.extend(p for p in directory.glob(pat) if p.is_file())
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            try:
                old.unlink()
            except OSError:
                pass

    def _safety_snapshot(self, reason: str) -> Path | None:
        """Salva uma cópia do livro atual antes de operações que o substituem."""
        try:
            stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
            safety_dir = self._data_dir / "safety"
            out = safety_dir / f"koin_pre_{reason}_{stamp}.kbackup.json"
            self._ledger.save_koin_backup(out, compact=True)
            self._prune(safety_dir, ("koin_pre_*.kbackup.json",), SAFETY_SNAPSHOT_KEEP)
            return out
        except Exception as exc:
            raise RuntimeError(tr("could not create a safety copy: {error}", error=exc)) from exc

    def _latest_plain_backup(self) -> Path | None:
        dirs = [Path(self._settings.get("backup_dir") or DEFAULT_BACKUP_DIR), self._data_dir / "safety"]
        candidates: list[Path] = []
        for d in dirs:
            if d.is_dir():
                candidates.extend(p for p in d.glob("koin_*.kbackup.json") if p.is_file())
        return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None

    def _load_initial_ledger(self) -> OinkoinLedger:
        if self._koin_file.is_file():
            try:
                return OinkoinLedger.from_any_file(self._koin_file)
            except Exception as exc:
                stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                corrupt = self._koin_file.with_name(f"koin_ledger.corrupt-{stamp}.json")
                os.replace(self._koin_file, corrupt)
                latest = self._latest_plain_backup()
                if latest is None:
                    raise RuntimeError(
                        tr("Unreadable ledger ({error}); file kept as {file} and no backup found.", error=exc, file=corrupt.name)
                    ) from exc
                ledger = OinkoinLedger.from_any_file(latest)
                ledger.save_koin_backup(self._koin_file, compact=True)
                self._startup_warnings.append(
                    tr("The ledger was damaged (kept as {file}); restored from the backup {backup}.", file=corrupt.name, backup=latest.name)
                )
                return ledger

        if self._ledger_file.is_file():
            ledger = OinkoinLedger.from_any_file(self._ledger_file)
        else:
            latest = find_latest_oinkoin_backup(DEFAULT_BACKUP_DIR)
            if latest is not None:
                ledger = OinkoinLedger.from_any_file(latest)
            else:
                ledger = OinkoinLedger.empty()

        if self._schedules_file.is_file():
            try:
                raw_sched = json.loads(self._schedules_file.read_text(encoding="utf-8"))
                ledger.schedules = [ScheduledItem.from_dict(x) for x in raw_sched]
            except Exception:
                pass
        if self._fixed_file.is_file():
            try:
                raw_fix = json.loads(self._fixed_file.read_text(encoding="utf-8"))
                for x in raw_fix:
                    ledger.set_fixed(int(x), True)
            except Exception:
                pass
        ledger.save_koin_backup(self._koin_file, compact=True)
        return ledger

    def _persist(self) -> None:
        self._ledger.save_koin_backup(self._koin_file, compact=True)

    def _startup_checks(self) -> None:
        for msg in self._startup_warnings:
            self.statusMessage.emit(msg, True)
        self._startup_warnings.clear()
        if self._settings.get("auto_backup_enabled") and not (
            self._settings.get("encrypted_auto_backup") and self._has_secret("auto_backup_password")
        ):
            self.statusMessage.emit(
                tr("Automatic backups are not encrypted. Turn encryption on in Settings → Backup."), True
            )
        self._on_periodic_tick()

    def _ledger_changed_since_backup(self) -> bool:
        try:
            return int(self._koin_file.stat().st_mtime) > int(self._settings.get("last_backup_at", 0))
        except OSError:
            return False

    @Slot()
    def backupOnExitIfNeeded(self) -> None:
        """Ao sair, garante que alterações feitas desde o último backup sejam salvas."""
        if self._settings.get("auto_backup_enabled") and self._ledger_changed_since_backup():
            self.runBackupNow()

    def _recompute_all(self) -> None:
        self._sorted_records_cache = sorted(
            self._ledger.records,
            key=lambda r: int(r.get("datetime") or 0),
            reverse=True,
        )
        self._calendar_dirty = True
        days_arg = None if self._period_days == -1 else (self._period_days if self._period_days != 0 else None)
        self._behavior_cache = analyze_behavior(
            self._ledger,
            days=days_arg,
            start_date=self._custom_start if self._period_days == 0 else "",
            end_date=self._custom_end if self._period_days == 0 else "",
        )
        self._forecast_cache = forecast_cashflow(self._ledger, days=self._forecast_days)
        self._budgets_cache = compute_budgets_status(self._ledger)

    # ---------------- Properties ----------------
    @Property(float, notify=dataChanged)
    def totalBalance(self) -> float:
        return round(self._ledger.total_balance(), 2)

    @Property(int, notify=dataChanged)
    def recordCount(self) -> int:
        return len(self._ledger.records)

    @Property(str, notify=dataChanged)
    def sourceName(self) -> str:
        return Path(self._ledger.source_path).name if self._ledger.source_path else tr("Local ledger")

    @Property(str, notify=dataChanged)
    def sourceInfo(self) -> str:
        return tr("{name} ({count} entries)", name=self.sourceName, count=len(self._ledger.records))

    @Property(int, notify=dataChanged)
    def periodDays(self) -> int:
        return self._period_days

    @Property(str, notify=dataChanged)
    def customStart(self) -> str:
        return self._custom_start

    @Property(str, notify=dataChanged)
    def customEnd(self) -> str:
        return self._custom_end

    @Property("QVariantList", notify=dataChanged)
    def wallets(self) -> list[dict[str, Any]]:
        balances = self._ledger.wallet_balances()
        items: list[dict[str, Any]] = []
        for w in sorted(self._ledger.wallets, key=lambda x: int(x.get("sort_order") or 0)):
            if w.get("is_archived"):
                continue
            wid = int(w["id"])
            items.append(
                {
                    "id": wid,
                    "name": str(w.get("name") or tr("Wallet {id}", id=wid)),
                    "balance": round(balances.get(wid, 0.0), 2),
                    "initial_amount": round(float(w.get("initial_amount") or 0.0), 2),
                    "color": argb_str_to_hex(w.get("color")),
                    "currency": str(w.get("currency") or i18n.currency_code()),
                    "is_hidden": bool(w.get("is_hidden")),
                    "exclude_from_reports": bool(w.get("exclude_from_reports")),
                    "is_default": bool(w.get("is_default")),
                }
            )
        return items

    @Property("QVariantList", notify=dataChanged)
    def allWallets(self) -> list[dict[str, Any]]:
        balances = self._ledger.wallet_balances()
        tx_counts: dict[int, int] = {}
        for r in self._ledger.records:
            wid = int(r.get("wallet_id") or 0)
            tx_counts[wid] = tx_counts.get(wid, 0) + 1
            twid = r.get("transfer_wallet_id")
            if twid is not None:
                tx_counts[int(twid)] = tx_counts.get(int(twid), 0) + 1
        items: list[dict[str, Any]] = []
        for w in sorted(self._ledger.wallets, key=lambda x: int(x.get("sort_order") or 0)):
            wid = int(w["id"])
            items.append(
                {
                    "id": wid,
                    "name": str(w.get("name") or tr("Wallet {id}", id=wid)),
                    "balance": round(balances.get(wid, 0.0), 2),
                    "initial_amount": round(float(w.get("initial_amount") or 0.0), 2),
                    "color": argb_str_to_hex(w.get("color")),
                    "currency": str(w.get("currency") or i18n.currency_code()),
                    "is_hidden": bool(w.get("is_hidden")),
                    "is_archived": bool(w.get("is_archived")),
                    "exclude_from_reports": bool(w.get("exclude_from_reports")),
                    "tx_count": tx_counts.get(wid, 0),
                }
            )
        return items

    @Property("QVariantList", notify=dataChanged)
    def expenseCategories(self) -> list[dict[str, Any]]:
        return self._categories_by_type(0)

    @Property("QVariantList", notify=dataChanged)
    def incomeCategories(self) -> list[dict[str, Any]]:
        return self._categories_by_type(1)

    def _categories_by_type(self, ctype: int) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for c in sorted(self._ledger.categories, key=lambda x: int(x.get("sort_order") or 0)):
            if c.get("is_archived") or c.get("category_type") != ctype:
                continue
            name = str(c.get("name") or "")
            out.append(
                {
                    "name": name,
                    "category_type": ctype,
                    "color": argb_str_to_hex(c.get("color")),
                    "emoji": str(c.get("icon_emoji") or ""),
                    "classification": self._ledger.get_category_classification(name, ctype),
                }
            )
        return out

    @Property("QStringList", notify=dataChanged)
    def availableTags(self) -> list[str]:
        return self._ledger.all_tags()

    @Property(int, notify=dataChanged)
    def selectedWalletId(self) -> int:
        return self._selected_wallet_id

    @Property("QVariantMap", notify=dataChanged)
    def selectedWalletDetail(self) -> dict[str, Any]:
        if self._selected_wallet_id < 0:
            return {}
        wmap = self._ledger.wallet_map()
        w = wmap.get(self._selected_wallet_id)
        if not w:
            return {}
        bals = self._ledger.wallet_balances()
        days_arg = None if self._period_days == -1 else (self._period_days if self._period_days != 0 else None)
        beh = analyze_behavior(
            self._ledger,
            days=days_arg,
            start_date=self._custom_start if self._period_days == 0 else "",
            end_date=self._custom_end if self._period_days == 0 else "",
            wallet_id=self._selected_wallet_id,
        )
        tmap = self._ledger.tags_by_record()
        txs: list[dict[str, Any]] = []
        for r in sorted(self._ledger.records, key=lambda x: int(x.get("datetime") or 0), reverse=True):
            wid = int(r.get("wallet_id") or 0)
            twid = int(r.get("transfer_wallet_id") or -1) if r.get("transfer_wallet_id") is not None else -1
            if wid != self._selected_wallet_id and twid != self._selected_wallet_id:
                continue
            is_tr = r.get("transfer_wallet_id") is not None
            val = float(r.get("value") or 0.0)
            ctype = r.get("category_type")
            kind = "transfer" if is_tr else ("income" if (ctype == 1 or val > 0) else "expense")
            dt = datetime.datetime.fromtimestamp(int(r.get("datetime") or 0) / 1000.0)
            txs.append(
                {
                    "id": int(r.get("id") or 0),
                    "kind": kind,
                    "title": str(r.get("title") or r.get("category_name") or (tr("Transfer") if is_tr else tr("Entry"))),
                    "category": str(r.get("category_name") or (tr("Transfer") if is_tr else tr("Uncategorized"))),
                    "amount": round(abs(val), 2),
                    "date_str": i18n.format_datetime(dt),
                    "tags": ", ".join(tmap.get(int(r.get("id") or 0), [])),
                    "is_fixed": self._ledger.get_record_classification(r) == "fixed",
                }
            )
            if len(txs) >= 80:
                break
        return {
            "id": self._selected_wallet_id,
            "name": str(w.get("name") or ""),
            "color": argb_str_to_hex(w.get("color")),
            "balance": round(bals.get(self._selected_wallet_id, 0.0), 2),
            "behavior": beh,
            "records": txs,
        }

    @Property("QVariantMap", notify=dataChanged)
    def calendarData(self) -> dict[str, Any]:
        if self._calendar_dirty or not self._calendar_cache:
            self._calendar_cache = build_calendar_month(self._ledger, self._cal_year, self._cal_month)
            self._calendar_dirty = False
        return self._calendar_cache

    @Property("QVariantList", notify=dataChanged)
    def filteredRecords(self) -> list[dict[str, Any]]:
        wmap = self._ledger.wallet_map()
        q = self._filter_query.strip().lower()
        out: list[dict[str, Any]] = []
        for r in self._sorted_records_cache:
            is_transfer = r.get("transfer_wallet_id") is not None
            val = float(r.get("value") or 0.0)
            ctype = r.get("category_type")
            kind = "transfer" if is_transfer else ("income" if (ctype == 1 or val > 0) else "expense")

            if self._filter_kind != "all" and kind != self._filter_kind:
                continue
            wid = int(r.get("wallet_id") or 0)
            twid = int(r["transfer_wallet_id"]) if is_transfer else -1
            if self._filter_wallet_id != -1 and wid != self._filter_wallet_id and twid != self._filter_wallet_id:
                continue

            title = str(r.get("title") or "")
            cat = str(r.get("category_name") or (tr("Transfer") if is_transfer else tr("Uncategorized")))
            desc = str(r.get("description") or "")
            wname = str(wmap.get(wid, {}).get("name") or tr("Wallet {id}", id=wid))
            twname = str(wmap.get(twid, {}).get("name") or tr("Wallet {id}", id=twid)) if is_transfer else ""
            tags = r.get("tags") or []

            if q:
                hay = f"{title} {cat} {desc} {wname} {twname} {' '.join(tags)}".lower()
                if q not in hay:
                    continue

            dt = datetime.datetime.fromtimestamp(int(r.get("datetime") or 0) / 1000.0)
            rid = int(r.get("id") or 0)
            out.append(
                {
                    "id": rid,
                    "kind": kind,
                    "title": title or (f"{wname} → {twname}" if is_transfer else cat),
                    "category": cat,
                    "amount": round(abs(val), 2),
                    "signed_amount": round(val, 2),
                    "wallet": wname,
                    "wallet_id": wid,
                    "transfer_wallet": twname,
                    "transfer_wallet_id": twid,
                    "date_str": i18n.format_datetime(dt),
                    "description": desc,
                    "tags": ", ".join(tags),
                    "is_fixed": self._ledger.get_record_classification(r) == "fixed",
                    "classification": self._ledger.get_record_classification(r),
                }
            )
            if len(out) >= self._records_limit:
                self._has_more_records = True
                return out
        self._has_more_records = False
        return out

    @Property(bool, notify=dataChanged)
    def hasMoreRecords(self) -> bool:
        return self._has_more_records

    @Slot()
    def loadMoreRecords(self) -> None:
        self._records_limit += 100
        self.dataChanged.emit()

    @Slot()
    def trimMemory(self) -> None:
        gc.collect()

    @Property("QVariantList", notify=dataChanged)
    def schedules(self) -> list[dict[str, Any]]:
        wmap = self._ledger.wallet_map()
        now_ms = int(time.time() * 1000)
        freq_labels = {
            "once": tr("Once"),
            "weekly": tr("Weekly"),
            "biweekly": tr("Every two weeks"),
            "monthly": tr("Monthly"),
            "yearly": tr("Yearly"),
        }
        items: list[dict[str, Any]] = []
        for s in sorted(self._ledger.schedules, key=lambda x: x.next_datetime_ms):
            dt = datetime.datetime.fromtimestamp(s.next_datetime_ms / 1000.0)
            wname = str(wmap.get(s.wallet_id, {}).get("name") or tr("Wallet {id}", id=s.wallet_id))
            twname = (
                str(wmap.get(s.transfer_wallet_id, {}).get("name") or "")
                if s.transfer_wallet_id is not None
                else ""
            )
            kind = "transfer" if s.transfer_wallet_id is not None else ("income" if s.value > 0 else "expense")
            items.append(
                {
                    "id": s.id,
                    "title": s.title,
                    "kind": kind,
                    "amount": round(abs(s.value), 2),
                    "wallet": wname,
                    "transfer_wallet": twname,
                    "category": s.category_name or (tr("Transfer") if kind == "transfer" else tr("Other")),
                    "next_date": i18n.format_date(dt),
                    "frequency": freq_labels.get(s.frequency, s.frequency),
                    "overdue": s.active and s.next_datetime_ms < now_ms,
                    "active": s.active,
                }
            )
        return items

    @Property("QVariantMap", notify=dataChanged)
    def behavior(self) -> dict[str, Any]:
        return self._behavior_cache

    @Property("QVariantMap", notify=forecastChanged)
    def forecast(self) -> dict[str, Any]:
        return self._forecast_cache

    @Property(int, notify=forecastChanged)
    def forecastDays(self) -> int:
        return self._forecast_days

    @Property("QVariantMap", notify=investmentChanged)
    def investment(self) -> dict[str, Any]:
        return self._investment_cache

    # Settings properties
    @Property(bool, notify=settingsChanged)
    def autoBackupEnabled(self) -> bool:
        return bool(self._settings.get("auto_backup_enabled", True))

    @Property(int, notify=settingsChanged)
    def autoBackupInterval(self) -> int:
        return int(self._settings.get("auto_backup_interval", 24))

    @Property(str, notify=settingsChanged)
    def autoBackupUnit(self) -> str:
        return str(self._settings.get("auto_backup_unit", "hours"))

    @Property(str, notify=settingsChanged)
    def backupDir(self) -> str:
        return str(self._settings.get("backup_dir", str(DEFAULT_BACKUP_DIR)))

    @Property(str, notify=settingsChanged)
    def lastBackupStr(self) -> str:
        ts = int(self._settings.get("last_backup_at", 0))
        if ts <= 0:
            return tr("No automatic backup yet")
        return i18n.format_datetime(datetime.datetime.fromtimestamp(ts))

    @Property(bool, notify=settingsChanged)
    def notificationsEnabled(self) -> bool:
        return bool(self._settings.get("notifications_enabled", True))

    @Property(bool, notify=settingsChanged)
    def minimizeToTray(self) -> bool:
        return bool(self._settings.get("minimize_to_tray", True))

    @Property(bool, notify=settingsChanged)
    def trayAvailable(self) -> bool:
        return self._tray_available

    def set_tray_available(self, available: bool) -> None:
        self._tray_available = bool(available)
        self.settingsChanged.emit()

    # ---------------- Language, currency and dates ----------------
    @Property(str, notify=settingsChanged)
    def currencyCode(self) -> str:
        """Currency picked in Settings; empty means "follow the system language"."""
        return str(self._settings.get("currency") or "")

    @Property(str, notify=settingsChanged)
    def currencySymbol(self) -> str:
        return i18n.currency_symbol()

    @Property("QVariantList", notify=settingsChanged)
    def currencyChoices(self) -> list[dict[str, str]]:
        auto = tr("Automatic ({code}, from the system language)", code=QLocale().currencySymbol(QLocale.CurrencySymbolFormat.CurrencyIsoCode) or "USD")
        items = [{"code": "", "label": auto}]
        for code, sym in i18n.CURRENCY_SYMBOLS.items():
            items.append({"code": code, "label": f"{code} ({sym})"})
        return items

    @Slot(str)
    def setCurrency(self, code: str) -> None:
        clean = (code or "").strip().upper()
        self._settings["currency"] = clean
        i18n.set_currency(clean)
        self._save_settings()
        self.settingsChanged.emit()
        self.dataChanged.emit()
        self.forecastChanged.emit()
        self.investmentChanged.emit()

    @Slot(float, result=str)
    def formatMoney(self, value: float) -> str:
        return i18n.money(value)

    @Property(str, constant=True)
    def datePlaceholder(self) -> str:
        """Date format hint for the system language, e.g. MM/DD/YYYY."""
        return i18n.date_placeholder()

    @Slot(int, int, int, result=str)
    def formatDateParts(self, year: int, month: int, day: int) -> str:
        try:
            return i18n.format_date(datetime.date(int(year), int(month), int(day)))
        except ValueError:
            return ""

    @Slot(str, result="QVariantList")
    def parseDateParts(self, text: str) -> list[int]:
        """Returns [year, month, day] for a date typed in the app, or [] if invalid."""
        d = i18n.parse_date(text)
        return [d.year, d.month, d.day] if d else []

    @Slot(int, int, result=str)
    def monthYearLabel(self, year: int, month: int) -> str:
        return i18n.month_year(int(year), int(month))

    @Property("QVariantList", notify=dataChanged)
    def budgets(self) -> list[dict[str, Any]]:
        return self._budgets_cache

    # Ollama properties
    @Property("QStringList", notify=ollamaChanged)
    def ollamaModels(self) -> list[str]:
        return self._ollama_models

    @Property(bool, notify=ollamaChanged)
    def ollamaBusy(self) -> bool:
        return self._ollama_busy

    @Property(str, notify=ollamaChanged)
    def ollamaResult(self) -> str:
        return self._ollama_result

    # ---------------- Slots ----------------
    @Slot(str, str, int)
    def setFilter(self, kind: str, query: str, wallet_id: int) -> None:
        self._filter_kind = kind or "all"
        self._filter_query = query or ""
        self._filter_wallet_id = int(wallet_id)
        self._records_limit = 120
        self.dataChanged.emit()

    @Slot(int, str, str)
    def setPeriod(self, days: int, custom_start: str, custom_end: str) -> None:
        self._period_days = int(days)
        self._custom_start = custom_start.strip()
        self._custom_end = custom_end.strip()
        self._recompute_all()
        self.dataChanged.emit()

    @Slot(result=str)
    def currentDateTimeStr(self) -> str:
        return i18n.format_datetime(datetime.datetime.now())

    @Slot(result=str)
    def currentDateStr(self) -> str:
        return i18n.format_date(datetime.datetime.now())

    @Slot(result=str)
    def currentTimeStr(self) -> str:
        return datetime.datetime.now().strftime("%H:%M")

    @Slot(str, result=str)
    def validateDateTime(self, date_str: str) -> str:
        try:
            self._parse_date_to_ms(date_str)
            return ""
        except ValueError as exc:
            return str(exc)

    @Slot(int)
    def openWalletDetail(self, wallet_id: int) -> None:
        self._selected_wallet_id = int(wallet_id)
        self.dataChanged.emit()

    @Slot()
    def closeWalletDetail(self) -> None:
        self._selected_wallet_id = -1
        self.dataChanged.emit()

    @Slot(str, str, result="QVariantList")
    def suggestTitles(self, query: str, kind: str = "") -> list[dict[str, Any]]:
        """Sugere títulos frequentes e recentes com base nos registros existentes."""
        q = (query or "").strip().lower()
        stats: dict[str, dict[str, Any]] = {}
        for r in self._ledger.records:
            is_tr = r.get("transfer_wallet_id") is not None
            val = float(r.get("value") or 0.0)
            ctype = r.get("category_type")
            rec_kind = "transfer" if is_tr else ("income" if (ctype == 1 or val > 0) else "expense")
            if kind and rec_kind != kind:
                continue
            title = str(r.get("title") or "").strip()
            if not title:
                continue
            if q and q not in title.lower():
                continue
            key = title.lower()
            ts = int(r.get("datetime") or 0)
            cat = str(r.get("category_name") or "")
            entry = stats.get(key)
            if entry is None:
                stats[key] = {"title": title, "category": cat, "count": 1, "last_ts": ts}
            else:
                entry["count"] += 1
                if ts >= entry["last_ts"]:
                    entry["last_ts"] = ts
                    entry["title"] = title
                    if cat:
                        entry["category"] = cat

        ranked = sorted(
            stats.values(),
            key=lambda x: (x["count"], x["last_ts"]),
            reverse=True,
        )
        return [{"title": x["title"], "category": x["category"], "count": x["count"]} for x in ranked[:8]]

    @Slot(int)
    def setCalendarMonth(self, delta: int) -> None:
        m = self._cal_month + int(delta)
        y = self._cal_year
        while m > 12:
            m -= 12
            y += 1
        while m < 1:
            m += 12
            y -= 1
        self._cal_year = y
        self._cal_month = m
        self._calendar_dirty = True
        self.dataChanged.emit()

    @Slot()
    def resetCalendarToday(self) -> None:
        t = datetime.date.today()
        self._cal_year = t.year
        self._cal_month = t.month
        self._calendar_dirty = True
        self.dataChanged.emit()

    @Slot(str, float, int, str, str, int, str, str, str)
    def addTransaction(
        self,
        kind: str,
        amount: float,
        wallet_id: int,
        title: str,
        category_name: str,
        transfer_wallet_id: int,
        date_str: str,
        description: str,
        tags_csv: str,
    ) -> None:
        try:
            ts_ms = self._parse_date_to_ms(date_str)
            tags = [t.strip() for t in tags_csv.split(",") if t.strip()] if tags_csv else []
            self._ledger.add_record(
                kind=kind,
                amount=amount,
                wallet_id=wallet_id,
                title=title.strip(),
                category_name=category_name.strip() or None,
                transfer_wallet_id=transfer_wallet_id if kind == "transfer" else None,
                datetime_ms=ts_ms,
                description=description.strip(),
                tags=tags,
            )
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Entry saved."), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not save the entry: {error}", error=exc), True)

    @Slot(int, str, float, int, str, str, int, str, str, str)
    def editTransaction(
        self,
        record_id: int,
        kind: str,
        amount: float,
        wallet_id: int,
        title: str,
        category_name: str,
        transfer_wallet_id: int,
        date_str: str,
        description: str,
        tags_csv: str,
    ) -> None:
        try:
            ts_ms = self._parse_date_to_ms(date_str)
            tags = [t.strip() for t in tags_csv.split(",") if t.strip()] if tags_csv else []
            ok = self._ledger.update_record(
                record_id=record_id,
                kind=kind,
                amount=amount,
                wallet_id=wallet_id,
                title=title.strip(),
                category_name=category_name.strip() or None,
                transfer_wallet_id=transfer_wallet_id if kind == "transfer" else None,
                datetime_ms=ts_ms,
                description=description.strip(),
                tags=tags,
            )
            if not ok:
                self.statusMessage.emit(tr("Entry not found."), True)
                return
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Entry updated."), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not update the entry: {error}", error=exc), True)

    @Slot(str, int, str)
    def setCategoryClassification(self, category_name: str, category_type: int, classification: str) -> None:
        if self._ledger.set_category_classification(category_name, int(category_type), classification):
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            labels = {"unset": tr("Unclassified"), "fixed": tr("Fixed"), "variable": tr("Variable")}
            self.statusMessage.emit(
                tr("Category '{name}' set to {kind}.", name=category_name.strip(), kind=labels.get(classification, classification)),
                False,
            )

    @Slot(str, int)
    def cycleCategoryClassification(self, category_name: str, category_type: int) -> None:
        cur = self._ledger.get_category_classification(category_name, int(category_type))
        nxt = {"unset": "fixed", "fixed": "variable", "variable": "unset"}.get(cur, "fixed")
        self.setCategoryClassification(category_name, int(category_type), nxt)

    @Slot(str, int, str, str)
    def addCategory(self, name: str, category_type: int, color_hex: str, classification: str) -> None:
        try:
            self._ledger.add_category(name, int(category_type), color_hex, classification)
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Category '{name}' created.", name=name.strip()), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the category: {error}", error=exc), True)

    @Slot(str)
    def addTag(self, tag_name: str) -> None:
        try:
            clean = self._ledger.add_tag(tag_name)
            self._persist()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Tag #{tag} created.", tag=clean), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the tag: {error}", error=exc), True)

    @Slot(str)
    def deleteTag(self, tag_name: str) -> None:
        clean = tag_name.strip().lstrip("#")
        if self._ledger.delete_tag(clean):
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Tag #{tag} removed.", tag=clean), False)

    @Slot(int)
    def deleteTransaction(self, record_id: int) -> None:
        if self._ledger.delete_record(int(record_id)):
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Entry removed."), False)

    @Slot(str, result=str)
    def previewCsvPaste(self, csv_text: str) -> str:
        items = parse_csv_transactions(csv_text)
        if not items:
            return tr("No valid entries found.")
        inc = sum(1 for x in items if x["kind"] == "income")
        exp = sum(1 for x in items if x["kind"] == "expense")
        trf = sum(1 for x in items if x["kind"] == "transfer")
        return tr(
            "{count} entries found: {expenses} expense(s), {income} income, {transfers} transfer(s).",
            count=len(items),
            expenses=exp,
            income=inc,
            transfers=trf,
        )

    @Slot(str, int, int)
    def importCsvPaste(self, csv_text: str, default_wallet_id: int, fallback_dest_wallet_id: int) -> None:
        items = parse_csv_transactions(csv_text)
        if not items:
            self.statusMessage.emit(tr("No valid entries found in the CSV."), True)
            return
        try:
            self._safety_snapshot("csv")
        except RuntimeError as exc:
            self.statusMessage.emit(tr("Import cancelled: {error}", error=exc), True)
            return
        name_to_id = {str(w.get("name") or "").strip().lower(): int(w["id"]) for w in self._ledger.wallets}
        imported = 0
        for item in items:
            wid = name_to_id.get(item["wallet_name"].lower(), int(default_wallet_id))
            dest_id = None
            kind = item["kind"]
            if kind == "transfer":
                dest_id = name_to_id.get(item["transfer_wallet_name"].lower(), int(fallback_dest_wallet_id))
                if dest_id == wid:
                    kind = "expense"
                    dest_id = None
            self._ledger.add_record(
                kind=kind,
                amount=item["amount"],
                wallet_id=wid,
                title=item["title"],
                category_name=item["category_name"],
                transfer_wallet_id=dest_id,
                datetime_ms=item["datetime_ms"],
                tags=item["tags"],
            )
            imported += 1

        self._persist()
        self._recompute_all()
        self.dataChanged.emit()
        self.forecastChanged.emit()
        self.statusMessage.emit(tr("{count} entries imported from CSV.", count=imported), False)

    @Slot(str, float, int, str, str, int, str, str)
    def addSchedule(
        self,
        kind: str,
        amount: float,
        wallet_id: int,
        title: str,
        category_name: str,
        transfer_wallet_id: int,
        next_date_str: str,
        frequency: str,
    ) -> None:
        try:
            amt = abs(float(amount))
            if amt <= 0:
                raise ValueError(tr("The amount must be greater than zero."))
            if kind == "transfer" and transfer_wallet_id == wallet_id:
                raise ValueError(tr("The destination wallet must be different from the source."))
            ts_ms = self._parse_date_to_ms(next_date_str)
            signed = amt if kind == "income" else -amt
            ctype = None if kind == "transfer" else (1 if kind == "income" else 0)
            item = ScheduledItem(
                id=self._ledger.next_schedule_id(),
                title=title.strip() or category_name or tr("Scheduled payment"),
                value=signed,
                next_datetime_ms=ts_ms,
                wallet_id=int(wallet_id),
                category_name=None if kind == "transfer" else (category_name or tr("Other")),
                category_type=ctype,
                transfer_wallet_id=int(transfer_wallet_id) if kind == "transfer" else None,
                frequency=frequency or "monthly",
            )
            self._ledger.schedules.append(item)
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Scheduled payment saved."), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not save the scheduled payment: {error}", error=exc), True)

    @Slot(int)
    def executeSchedule(self, schedule_id: int) -> None:
        for s in self._ledger.schedules:
            if s.id == int(schedule_id):
                kind = "transfer" if s.transfer_wallet_id is not None else ("income" if s.value > 0 else "expense")
                self._ledger.add_record(
                    kind=kind,
                    amount=abs(s.value),
                    wallet_id=s.wallet_id,
                    title=s.title,
                    category_name=s.category_name,
                    transfer_wallet_id=s.transfer_wallet_id,
                    datetime_ms=int(time.time() * 1000),
                    description=s.description or tr("Created from a scheduled payment"),
                )
                nxt = advance_schedule_ms(s.next_datetime_ms, s.frequency)
                if nxt is None:
                    s.active = False
                else:
                    s.next_datetime_ms = nxt
                self._persist()
                self._recompute_all()
                self.dataChanged.emit()
                self.forecastChanged.emit()
                self.statusMessage.emit(tr("Scheduled payment '{title}' recorded.", title=s.title), False)
                return

    @Slot(int)
    def toggleScheduleCompleted(self, schedule_id: int) -> None:
        for s in self._ledger.schedules:
            if s.id == int(schedule_id):
                s.active = not s.active
                self._persist()
                self._recompute_all()
                self.dataChanged.emit()
                self.forecastChanged.emit()
                self.statusMessage.emit(
                    tr("Scheduled payment marked as done.") if not s.active else tr("Scheduled payment reopened."),
                    False,
                )
                return

    @Slot(int)
    def deleteSchedule(self, schedule_id: int) -> None:
        before = len(self._ledger.schedules)
        self._ledger.schedules = [s for s in self._ledger.schedules if s.id != int(schedule_id)]
        if len(self._ledger.schedules) < before:
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Scheduled payment removed."), False)

    @Slot(int)
    def setForecastDays(self, days: int) -> None:
        self._forecast_days = int(days)
        self._forecast_cache = forecast_cashflow(self._ledger, days=self._forecast_days)
        self._budgets_cache = compute_budgets_status(self._ledger)
        self.forecastChanged.emit()

    @Slot(float, float, float, int, float)
    def runInvestmentSim(
        self,
        initial_amount: float,
        monthly_contribution: float,
        annual_rate_pct: float,
        years: int,
        annual_inflation_pct: float,
    ) -> None:
        self._investment_cache = simulate_investment(
            initial_amount=initial_amount,
            monthly_contribution=monthly_contribution,
            annual_rate_pct=annual_rate_pct,
            years=years,
            annual_inflation_pct=annual_inflation_pct,
        )
        self.investmentChanged.emit()

    @Slot(str, float, str, str, bool)
    @Slot(str, float, str, str, bool, bool)
    def addWallet(
        self,
        name: str,
        initial_amount: float,
        color_hex: str,
        currency: str,
        is_hidden: bool,
        exclude_from_reports: bool = False,
    ) -> None:
        try:
            self._ledger.add_wallet(
                name=name,
                initial_amount=initial_amount,
                color_hex=color_hex,
                currency=currency,
                is_hidden=is_hidden,
                exclude_from_reports=exclude_from_reports,
            )
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Wallet '{name}' created.", name=name.strip()), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the wallet: {error}", error=exc), True)

    @Slot(int, str, float, str, str, bool, bool)
    @Slot(int, str, float, str, str, bool, bool, bool)
    def editWallet(
        self,
        wallet_id: int,
        name: str,
        initial_amount: float,
        color_hex: str,
        currency: str,
        is_hidden: bool,
        is_archived: bool,
        exclude_from_reports: bool = False,
    ) -> None:
        try:
            ok = self._ledger.update_wallet(
                wallet_id=wallet_id,
                name=name,
                initial_amount=initial_amount,
                color_hex=color_hex,
                currency=currency,
                is_hidden=is_hidden,
                is_archived=is_archived,
                exclude_from_reports=exclude_from_reports,
            )
            if not ok:
                self.statusMessage.emit(tr("Wallet not found."), True)
                return
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Wallet '{name}' updated.", name=name.strip()), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not edit the wallet: {error}", error=exc), True)

    @Slot(str, float)
    def setBudget(self, category_name: str, monthly_limit: float) -> None:
        try:
            self._ledger.set_budget(category_name, monthly_limit)
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Budget for '{name}' saved.", name=category_name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not save the budget: {error}", error=exc), True)

    @Slot(str)
    def deleteBudget(self, category_name: str) -> None:
        if self._ledger.delete_budget(category_name):
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Budget for '{name}' removed.", name=category_name), False)

    @Slot(bool)
    def setMinimizeToTray(self, enabled: bool) -> None:
        self._settings["minimize_to_tray"] = bool(enabled)
        self._save_settings()
        self.settingsChanged.emit()
        self.statusMessage.emit(
            tr("Minimize to the system tray turned on.") if enabled else tr("Closing the window will quit Koin."),
            False,
        )

    # ---------------- Cofres (Vaults) ----------------
    @Property("QVariantList", notify=dataChanged)
    def vaults(self) -> list[dict[str, Any]]:
        wmap = self._ledger.wallet_map()
        out: list[dict[str, Any]] = []
        for v in self._ledger.vaults:
            bal = round(float(v.get("balance") or 0.0), 2)
            goal = round(float(v.get("goal") or 0.0), 2)
            pct = round(min(100.0, (bal / goal) * 100.0), 1) if goal > 0 else 0.0
            hist_items: list[dict[str, Any]] = []
            for h in (v.get("history") or [])[:25]:
                dt = datetime.datetime.fromtimestamp(int(h.get("datetime") or 0) / 1000.0)
                wid = h.get("wallet_id")
                wname = str(wmap.get(int(wid), {}).get("name") or "") if wid is not None else ""
                hist_items.append({
                    "id": int(h.get("id") or 0),
                    "kind": str(h.get("kind") or "deposit"),
                    "amount": round(float(h.get("amount") or 0.0), 2),
                    "wallet_name": wname,
                    "date_str": i18n.format_datetime(dt),
                    "note": str(h.get("note") or ""),
                })
            out.append({
                "id": int(v.get("id") or 0),
                "name": str(v.get("name") or tr("Vault")),
                "balance": bal,
                "goal": goal,
                "progress_pct": pct,
                "color": str(v.get("color") or "#8e44ad"),
                "notes": str(v.get("notes") or ""),
                "history": hist_items,
            })
        return out

    @Property(float, notify=dataChanged)
    def totalVaultsBalance(self) -> float:
        return self._ledger.total_vaults_balance()

    @Slot(str, float, float, str, str)
    def addVault(self, name: str, initial_amount: float, goal: float, color_hex: str, notes: str) -> None:
        try:
            self._ledger.add_vault(
                name=name,
                initial_amount=initial_amount,
                goal=goal,
                color_hex=color_hex,
                notes=notes,
            )
            self._persist()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Vault '{name}' created (kept out of the account totals).", name=name.strip()), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the vault: {error}", error=exc), True)

    @Slot(int, str, float, str, str)
    def editVault(self, vault_id: int, name: str, goal: float, color_hex: str, notes: str) -> None:
        try:
            ok = self._ledger.update_vault(
                vault_id=vault_id,
                name=name,
                goal=goal,
                color_hex=color_hex,
                notes=notes,
            )
            if not ok:
                self.statusMessage.emit(tr("Vault not found."), True)
                return
            self._persist()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Vault '{name}' updated.", name=name.strip()), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not update the vault: {error}", error=exc), True)

    @Slot(int)
    def deleteVault(self, vault_id: int) -> None:
        if self._ledger.delete_vault(vault_id):
            self._persist()
            self.dataChanged.emit()
            self.statusMessage.emit(tr("Vault removed."), False)

    @Slot(int, str, float, int, str, str)
    def moveVaultFunds(
        self,
        vault_id: int,
        kind: str,
        amount: float,
        wallet_id: int,
        note: str,
        date_str: str,
    ) -> None:
        try:
            ts_ms = self._parse_date_to_ms(date_str)
            wid = int(wallet_id) if int(wallet_id) >= 0 else None
            self._ledger.move_vault_funds(
                vault_id=vault_id,
                kind=kind,
                amount=amount,
                wallet_id=wid,
                note=note,
                datetime_ms=ts_ms,
            )
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            label = tr("Deposit to the vault recorded.") if kind == "deposit" else tr("Withdrawal from the vault recorded.")
            self.statusMessage.emit(label, False)
        except Exception as exc:
            self.statusMessage.emit(tr("Vault error: {error}", error=exc), True)

    # ---------------- Bloqueio por Senha & Recuperação ----------------
    @Property(bool, notify=lockChanged)
    def isLocked(self) -> bool:
        return self._is_locked

    @Property(bool, notify=lockChanged)
    def lockEnabled(self) -> bool:
        return bool(self._settings.get("lock_enabled", False) and self._settings.get("lock_password_record"))

    @Property(bool, notify=lockChanged)
    def hasResetCode(self) -> bool:
        return bool(self._settings.get("reset_code_record"))

    @Property(str, notify=settingsChanged)
    def recoveryEmail(self) -> str:
        return str(self._settings.get("recovery_email") or "")

    @Property(str, notify=settingsChanged)
    def smtpHost(self) -> str:
        return str(self._settings.get("smtp_host") or "")

    @Property(int, notify=settingsChanged)
    def smtpPort(self) -> int:
        return int(self._settings.get("smtp_port") or 587)

    @Property(str, notify=settingsChanged)
    def smtpUser(self) -> str:
        return str(self._settings.get("smtp_user") or "")

    @Property(bool, notify=settingsChanged)
    def smtpSsl(self) -> bool:
        return bool(self._settings.get("smtp_ssl", False))

    @Property(bool, notify=settingsChanged)
    def encryptedAutoBackup(self) -> bool:
        return bool(self._settings.get("encrypted_auto_backup", False))

    @Property(bool, notify=settingsChanged)
    def hasBackupPassword(self) -> bool:
        return self._has_secret("auto_backup_password")

    # ---------------- Privacidade (Ocultar Saldos) ----------------
    @Property(bool, notify=privacyChanged)
    def privacyMode(self) -> bool:
        return bool(self._settings.get("privacy_mode", False))

    @Slot()
    def togglePrivacyMode(self) -> None:
        self.setPrivacyMode(not self.privacyMode)

    @Slot(bool)
    def setPrivacyMode(self, enabled: bool) -> None:
        val = bool(enabled)
        self._settings["privacy_mode"] = val
        self._save_settings()
        self.privacyChanged.emit()
        self.statusMessage.emit(
            tr("Privacy mode on: balances hidden.") if val else tr("Balances visible again."),
            False,
        )

    @Property(bool, notify=settingsChanged)
    def autoLockOnTray(self) -> bool:
        return bool(self._settings.get("auto_lock_on_tray", True))

    @Property(int, notify=settingsChanged)
    def autoLockMinutes(self) -> int:
        return max(0, int(self._settings.get("auto_lock_minutes") or 0))

    @Slot(bool, int)
    def saveAutoLockSettings(self, on_tray: bool, minutes: int) -> None:
        self._settings["auto_lock_on_tray"] = bool(on_tray)
        self._settings["auto_lock_minutes"] = max(0, int(minutes))
        self._last_activity_at = time.monotonic()
        self._save_settings()
        self.settingsChanged.emit()
        self.statusMessage.emit(tr("Auto-lock preferences saved."), False)

    @Slot()
    def recordActivity(self) -> None:
        self._last_activity_at = time.monotonic()

    @Slot()
    def handleWindowHidden(self) -> None:
        if self.lockEnabled and self.autoLockOnTray and not self._is_locked:
            self.lockNow()

    def _check_inactivity(self) -> None:
        if not self.lockEnabled or self._is_locked:
            return
        mins = self.autoLockMinutes
        if mins > 0 and (time.monotonic() - self._last_activity_at) >= mins * 60:
            self.lockNow()

    @Slot()
    def lockNow(self) -> None:
        if not self.lockEnabled:
            self.statusMessage.emit(tr("Set a lock password in Settings → Security."), True)
            return
        self._is_locked = True
        self.lockChanged.emit()

    @Slot(str, result=bool)
    def unlockWithPassword(self, password: str) -> bool:
        now = int(time.time())
        if now < self._lock_cooldown_until:
            wait_s = self._lock_cooldown_until - now
            self.statusMessage.emit(tr("Too many attempts. Wait {seconds}s.", seconds=wait_s), True)
            return False
        if verify_secret(password, self._settings.get("lock_password_record")):
            self._reset_lockout()
            self._last_activity_at = time.monotonic()
            self._is_locked = False
            self.lockChanged.emit()
            return True
        self._failed_unlocks += 1
        if self._failed_unlocks >= 5:
            # Espera dobra a cada rodada de 5 erros: 15s, 30s, 60s ... até 15 min
            wait = min(15 * (2 ** self._lockout_level), 900)
            self._lock_cooldown_until = now + wait
            self._lockout_level += 1
            self._failed_unlocks = 0
            self.statusMessage.emit(tr("Wrong password. Locked for {seconds}s.", seconds=wait), True)
        else:
            self.statusMessage.emit(tr("Wrong password."), True)
        self._persist_lockout()
        return False

    def _persist_lockout(self) -> None:
        self._settings["lock_failed_unlocks"] = self._failed_unlocks
        self._settings["lock_cooldown_until"] = self._lock_cooldown_until
        self._settings["lock_lockout_level"] = self._lockout_level
        self._save_settings()

    def _reset_lockout(self) -> None:
        changed = self._failed_unlocks or self._lock_cooldown_until or self._lockout_level
        self._failed_unlocks = 0
        self._lock_cooldown_until = 0
        self._lockout_level = 0
        if changed:
            self._persist_lockout()

    @Slot(str, str, result=bool)
    def enablePasswordLock(self, new_password: str, recovery_email: str) -> bool:
        if len(new_password) < MIN_PASSWORD_LEN:
            self.statusMessage.emit(tr("The password must have at least {count} characters.", count=MIN_PASSWORD_LEN), True)
            return False
        self._settings["lock_password_record"] = hash_secret(new_password)
        self._settings["lock_enabled"] = True
        self._last_activity_at = time.monotonic()
        if recovery_email.strip():
            self._settings["recovery_email"] = recovery_email.strip()
        self._save_settings()
        self.lockChanged.emit()
        self.settingsChanged.emit()
        self.statusMessage.emit(tr("Password lock turned on."), False)
        return True

    @Slot(str, str, result=bool)
    def changePasswordLock(self, current_password: str, new_password: str) -> bool:
        if not verify_secret(current_password, self._settings.get("lock_password_record")):
            self.statusMessage.emit(tr("The current password is wrong."), True)
            return False
        if len(new_password) < MIN_PASSWORD_LEN:
            self.statusMessage.emit(tr("The new password must have at least {count} characters.", count=MIN_PASSWORD_LEN), True)
            return False
        self._settings["lock_password_record"] = hash_secret(new_password)
        self._save_settings()
        self.lockChanged.emit()
        self.statusMessage.emit(tr("Password changed."), False)
        return True

    @Slot(str, result=bool)
    def disablePasswordLock(self, current_password: str) -> bool:
        if self.lockEnabled and not verify_secret(current_password, self._settings.get("lock_password_record")):
            self.statusMessage.emit(tr("The current password is wrong."), True)
            return False
        self._settings["lock_enabled"] = False
        self._settings["lock_password_record"] = None
        self._is_locked = False
        self._save_settings()
        self.lockChanged.emit()
        self.statusMessage.emit(tr("Password lock turned off."), False)
        return True

    @Slot(str, result=str)
    def generateResetFile(self, file_url_or_path: str) -> str:
        try:
            path = self._resolve_path(file_url_or_path)
            if not path.name.endswith(".kreset"):
                path = path.with_suffix(".kreset")
            code, record = create_reset_file(path)
            self._settings["reset_code_record"] = record
            self._save_settings()
            self.lockChanged.emit()
            self.statusMessage.emit(tr("Reset file saved as {file}", file=path.name), False)
            return code
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the reset file: {error}", error=exc), True)
            return ""

    @Slot(str, result=str)
    def readResetCodeFromFile(self, file_url_or_path: str) -> str:
        try:
            path = self._resolve_path(file_url_or_path)
            return extract_reset_code_from_file(path)
        except Exception as exc:
            self.statusMessage.emit(tr("Invalid reset file: {error}", error=exc), True)
            return ""

    @Slot(str, str, result=bool)
    def recoverWithResetCode(self, code: str, new_password: str) -> bool:
        if len(new_password) < MIN_PASSWORD_LEN:
            self.statusMessage.emit(tr("The new password must have at least {count} characters.", count=MIN_PASSWORD_LEN), True)
            return False
        clean_code = code.strip().upper()
        if not verify_secret(clean_code, self._settings.get("reset_code_record")):
            self.statusMessage.emit(tr("Invalid reset code."), True)
            return False
        self._settings["lock_password_record"] = hash_secret(new_password)
        self._settings["lock_enabled"] = True
        self._last_activity_at = time.monotonic()
        self._settings["reset_code_record"] = None  # Uso único por segurança
        self._is_locked = False
        self._reset_lockout()
        self._save_settings()
        self.lockChanged.emit()
        self.statusMessage.emit(tr("Password reset with the reset code. Create a new reset file!"), False)
        return True

    @Slot(str, str, int, str, str, bool)
    def saveSmtpSettings(
        self,
        recovery_email: str,
        smtp_host: str,
        smtp_port: int,
        smtp_user: str,
        smtp_password: str,
        smtp_ssl: bool,
    ) -> None:
        self._settings["recovery_email"] = recovery_email.strip()
        self._settings["smtp_host"] = smtp_host.strip()
        self._settings["smtp_port"] = int(smtp_port or 587)
        self._settings["smtp_user"] = smtp_user.strip()
        if smtp_password:
            self._set_secret("smtp_password", smtp_password)
        self._settings["smtp_ssl"] = bool(smtp_ssl)
        self._save_settings()
        self.settingsChanged.emit()
        self.statusMessage.emit(tr("E-mail recovery settings saved."), False)

    @Slot()
    def requestEmailRecoveryCode(self) -> None:
        to_email = str(self._settings.get("recovery_email") or "").strip()
        host = str(self._settings.get("smtp_host") or "").strip()
        port = int(self._settings.get("smtp_port") or 587)
        user = str(self._settings.get("smtp_user") or "").strip()
        pwd = self._get_secret("smtp_password")
        use_ssl = bool(self._settings.get("smtp_ssl", False))
        if not to_email or not host:
            self.recoveryEmailResult.emit(False, tr("E-mail or SMTP server not set in Settings → Security."))
            return

        otp, record = generate_email_otp()
        self._pending_otp_record = record

        def _send() -> None:
            try:
                send_recovery_email(to_email, otp, host, port, user, pwd, use_ssl=use_ssl)
                self._emailSendDone.emit(True, tr("Code sent to {email} (valid for 15 min).", email=to_email))
            except Exception as exc:
                self._emailSendDone.emit(False, tr("Could not send the e-mail: {error}", error=exc))

        threading.Thread(target=_send, daemon=True).start()

    @Slot(bool, str)
    def _on_email_send_finished(self, ok: bool, message: str) -> None:
        self.recoveryEmailResult.emit(ok, message)
        self.statusMessage.emit(message, not ok)

    @Slot(str, str, result=bool)
    def recoverWithEmailOtp(self, otp: str, new_password: str) -> bool:
        if len(new_password) < MIN_PASSWORD_LEN:
            self.statusMessage.emit(tr("The new password must have at least {count} characters.", count=MIN_PASSWORD_LEN), True)
            return False
        if not verify_email_otp(otp, self._pending_otp_record):
            self.statusMessage.emit(tr("Invalid or expired e-mail code."), True)
            return False
        self._pending_otp_record = None
        self._settings["lock_password_record"] = hash_secret(new_password)
        self._settings["lock_enabled"] = True
        self._last_activity_at = time.monotonic()
        self._is_locked = False
        self._reset_lockout()
        self._save_settings()
        self.lockChanged.emit()
        self.statusMessage.emit(tr("Password reset with the e-mail code."), False)
        return True

    # ---------------- Backups & Settings ----------------
    @Slot(bool, int, str, str, bool, bool, str)
    def saveBackupSettings(
        self,
        auto_enabled: bool,
        interval: int,
        unit: str,
        backup_dir_url_or_path: str,
        notifications_enabled: bool,
        encrypted_auto_backup: bool = False,
        auto_backup_password: str = "",
    ) -> None:
        bdir = str(self._resolve_path(backup_dir_url_or_path)) if backup_dir_url_or_path.strip() else str(DEFAULT_BACKUP_DIR)
        self._settings["auto_backup_enabled"] = bool(auto_enabled)
        self._settings["auto_backup_interval"] = max(1, int(interval))
        self._settings["auto_backup_unit"] = unit if unit in ("minutes", "hours", "days") else "hours"
        self._settings["backup_dir"] = bdir
        self._settings["notifications_enabled"] = bool(notifications_enabled)
        self._settings["encrypted_auto_backup"] = bool(encrypted_auto_backup)
        if auto_backup_password:
            self._set_secret("auto_backup_password", auto_backup_password)
        self._save_settings()
        self.settingsChanged.emit()
        self.statusMessage.emit(tr("Backup and notification settings saved."), False)

    @Slot()
    def runBackupNow(self) -> None:
        try:
            dest_dir = Path(self._settings.get("backup_dir") or DEFAULT_BACKUP_DIR)
            stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
            enc_enabled = bool(self._settings.get("encrypted_auto_backup", False))
            enc_pwd = self._get_secret("auto_backup_password") if enc_enabled else ""
            if enc_enabled and not enc_pwd:
                self.statusMessage.emit(
                    tr("Encrypted backup password not found: saving the backup without encryption."), True
                )
            if enc_enabled and enc_pwd:
                out_path = dest_dir / f"koin_{stamp}.kbackup.enc"
                self._ledger.save_encrypted_koin_backup(out_path, enc_pwd)
            else:
                out_path = dest_dir / f"koin_{stamp}.kbackup.json"
                self._ledger.save_koin_backup(out_path, compact=False)
            self._prune(dest_dir, ("koin_*.kbackup.json", "koin_*.kbackup.enc"), AUTO_BACKUP_KEEP)
            self._settings["last_backup_at"] = int(time.time())
            self._save_settings()
            self.settingsChanged.emit()
            self.statusMessage.emit(tr("Koin backup saved as {file}", file=out_path.name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not save the backup: {error}", error=exc), True)

    @Slot(str)
    def importBackupFile(self, file_url_or_path: str) -> None:
        path = self._resolve_path(file_url_or_path)
        try:
            if is_encrypted_backup_file(path):
                self.backupPasswordRequired.emit(str(path))
                return
            loaded = OinkoinLedger.from_any_file(path)
            if not loaded.schedules and self._ledger.schedules:
                loaded.schedules = self._ledger.schedules
            snap = self._safety_snapshot("import")
            self._ledger = loaded
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(
                tr("Backup imported: {file} (previous data kept in {snapshot})", file=path.name, snapshot=snap.name), False
            )
        except Exception as exc:
            self.statusMessage.emit(tr("Could not import the backup: {error}", error=exc), True)

    @Slot(str, str, result=bool)
    def importEncryptedBackupFile(self, file_url_or_path: str, password: str) -> bool:
        path = self._resolve_path(file_url_or_path)
        try:
            loaded = OinkoinLedger.from_encrypted_file(path, password)
            if not loaded.schedules and self._ledger.schedules:
                loaded.schedules = self._ledger.schedules
            self._safety_snapshot("import")
            self._ledger = loaded
            self._persist()
            self._recompute_all()
            self.dataChanged.emit()
            self.forecastChanged.emit()
            self.statusMessage.emit(tr("Encrypted backup imported: {file}", file=path.name), False)
            return True
        except Exception as exc:
            self.statusMessage.emit(tr("Could not restore the backup: {error}", error=exc), True)
            return False

    @Slot(str)
    def exportBackupFile(self, file_url_or_path: str) -> None:
        path = self._resolve_path(file_url_or_path)
        try:
            if path.name.endswith("_obackup.json"):
                self._ledger.save_oinkoin_backup(path)
                self.statusMessage.emit(tr("Oinkoin-format backup exported: {file}", file=path.name), False)
            else:
                self._ledger.save_koin_backup(path)
                self.statusMessage.emit(tr("Koin backup exported: {file}", file=path.name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not export the backup: {error}", error=exc), True)

    @Slot(str, str, result=bool)
    def exportEncryptedBackupFile(self, file_url_or_path: str, password: str) -> bool:
        path = self._resolve_path(file_url_or_path)
        if not path.name.endswith(".kbackup.enc"):
            path = Path(str(path) + ".kbackup.enc")
        try:
            self._ledger.save_encrypted_koin_backup(path, password)
            self.statusMessage.emit(tr("Encrypted backup exported: {file}", file=path.name), False)
            return True
        except Exception as exc:
            self.statusMessage.emit(tr("Could not export the encrypted backup: {error}", error=exc), True)
            return False

    @Slot()
    def reloadLatestBackup(self) -> None:
        bdir = Path(self._settings.get("backup_dir") or DEFAULT_BACKUP_DIR)
        latest = find_latest_oinkoin_backup(bdir) or find_latest_oinkoin_backup(DEFAULT_BACKUP_DIR)
        if latest is None:
            self.statusMessage.emit(tr("No *_obackup.json file found in the backup folder."), True)
            return
        self.importBackupFile(str(latest))

    def _current_days_arg(self) -> int | None:
        return None if self._period_days == -1 else (self._period_days if self._period_days != 0 else None)

    # ---------------- Export Reports ----------------
    @Slot(str)
    def exportCsvReport(self, file_url_or_path: str) -> None:
        try:
            path = self._resolve_path(file_url_or_path)
            wid = self._selected_wallet_id if self._selected_wallet_id >= 0 else None
            cnt, lbl = export_csv(
                self._ledger,
                path,
                days=self._current_days_arg(),
                start_date=self._custom_start if self._period_days == 0 else "",
                end_date=self._custom_end if self._period_days == 0 else "",
                wallet_id=wid,
            )
            self.statusMessage.emit(tr("CSV exported ({count} entries, {period}): {file}", count=cnt, period=lbl, file=path.name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not export the CSV: {error}", error=exc), True)

    @Slot(str)
    def exportXlsxReport(self, file_url_or_path: str) -> None:
        try:
            path = self._resolve_path(file_url_or_path)
            wid = self._selected_wallet_id if self._selected_wallet_id >= 0 else None
            beh = self.selectedWalletDetail.get("behavior", self._behavior_cache) if wid is not None else self._behavior_cache
            cnt, lbl = export_xlsx(
                self._ledger,
                beh,
                path,
                days=self._current_days_arg(),
                start_date=self._custom_start if self._period_days == 0 else "",
                end_date=self._custom_end if self._period_days == 0 else "",
                wallet_id=wid,
            )
            self.statusMessage.emit(tr("XLSX spreadsheet exported ({count} entries, {period}): {file}", count=cnt, period=lbl, file=path.name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not export the spreadsheet: {error}", error=exc), True)

    @Slot(str)
    @Slot(str, bool)
    def exportPdfReport(self, file_url_or_path: str, include_records: bool = True) -> None:
        try:
            path = self._resolve_path(file_url_or_path)
            wid = self._selected_wallet_id if self._selected_wallet_id >= 0 else None
            beh = self.selectedWalletDetail.get("behavior", self._behavior_cache) if wid is not None else self._behavior_cache
            cnt, lbl = export_pdf(
                self._ledger,
                beh,
                self._forecast_cache,
                self._ollama_result,
                path,
                days=self._current_days_arg(),
                start_date=self._custom_start if self._period_days == 0 else "",
                end_date=self._custom_end if self._period_days == 0 else "",
                wallet_id=wid,
                include_records=bool(include_records),
            )
            self.statusMessage.emit(tr("PDF report created ({count} entries, {period}): {file}", count=cnt, period=lbl, file=path.name), False)
        except Exception as exc:
            self.statusMessage.emit(tr("Could not create the PDF: {error}", error=exc), True)

    # ---------------- Ollama ----------------
    @Slot()
    def refreshOllamaModels(self) -> None:
        self._ollama_models = list_ollama_models()
        self.ollamaChanged.emit()
        if not self._ollama_models:
            self.statusMessage.emit(tr("No Ollama model found at 127.0.0.1:11434."), True)

    @Slot(str)
    def runOllamaAnalysis(self, model_name: str) -> None:
        if self._ollama_busy:
            return
        model = model_name.strip() or (self._ollama_models[0] if self._ollama_models else "")
        if not model:
            self.statusMessage.emit(tr("Select or refresh an Ollama model first."), True)
            return
        self._ollama_busy = True
        self._ollama_result = tr("Analyzing your finances with {model}…", model=model)
        self.ollamaChanged.emit()

        bal = self._ledger.total_balance()
        beh = dict(self._behavior_cache)
        fc = dict(self._forecast_cache)

        def _worker() -> None:
            try:
                ans = analyze_with_ollama(model, bal, beh, fc)
                self._ollamaDone.emit(ans, False)
            except Exception as exc:
                self._ollamaDone.emit(str(exc), True)

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(str, bool)
    def _on_ollama_finished(self, text: str, is_error: bool) -> None:
        self._ollama_busy = False
        self._ollama_result = text
        self.ollamaChanged.emit()
        if is_error:
            self.statusMessage.emit(text, True)
        else:
            self.statusMessage.emit(tr("Ollama analysis finished."), False)

    # ---------------- Notifications & Periodic Tick ----------------
    @Slot()
    def testNotificationNow(self) -> None:
        slot = current_day_slot() or "morning"
        title, body = build_daily_tip(
            self._behavior_cache,
            slot,
            self._ledger.schedules,
            total_balance=self._ledger.total_balance(),
            budgets=self._budgets_cache,
            records=self._ledger.records,
            vaults=self._ledger.vaults,
        )
        ok = send_desktop_notification(title, body)
        self.statusMessage.emit(
            tr("Notification sent to Plasma.") if ok else tr("notify-send is not available."),
            not ok,
        )

    def _on_periodic_tick(self) -> None:
        now = int(time.time())
        if self._settings.get("auto_backup_enabled"):
            mult = {"minutes": 60, "hours": 3600, "days": 86400}.get(
                str(self._settings.get("auto_backup_unit", "hours")),
                3600,
            )
            due_sec = int(self._settings.get("auto_backup_interval", 24)) * mult
            if now - int(self._settings.get("last_backup_at", 0)) >= due_sec:
                self.runBackupNow()

        if self._settings.get("notifications_enabled"):
            today_str = datetime.date.today().isoformat()
            due_cnt, due_lines = due_schedules_summary(self._ledger.schedules)
            if due_cnt > 0 and self._settings.get("last_due_notified_date") != today_str:
                send_desktop_notification(
                    tr("Koin • {count} scheduled payment(s) due soon or overdue", count=due_cnt),
                    " | ".join(due_lines[:3]),
                    urgency="critical",
                )
                self._settings["last_due_notified_date"] = today_str
                self._save_settings()

            slot = current_day_slot()
            if slot:
                slots_map = dict(self._settings.get("last_notified_slots") or {})
                if slots_map.get(slot) != today_str:
                    title, body = build_daily_tip(
                        self._behavior_cache,
                        slot,
                        self._ledger.schedules,
                        total_balance=self._ledger.total_balance(),
                        budgets=self._budgets_cache,
                        records=self._ledger.records,
                        vaults=self._ledger.vaults,
                    )
                    send_desktop_notification(title, body)
                    slots_map[slot] = today_str
                    self._settings["last_notified_slots"] = slots_map
                    self._save_settings()

    @staticmethod
    def _resolve_path(url_or_path: str) -> Path:
        if url_or_path.startswith("file://"):
            return Path(QUrl(url_or_path).toLocalFile())
        return Path(url_or_path)

    @staticmethod
    def _parse_date_to_ms(date_str: str) -> int:
        s = (date_str or "").strip()
        if not s:
            return int(time.time() * 1000)
        dt = i18n.parse_datetime(s)
        if dt is not None:
            return int(dt.timestamp() * 1000)
        example = i18n.format_datetime(datetime.datetime(2026, 11, 22, 14, 30))
        raise ValueError(
            tr("Invalid date and time. Use {format} HH:MM (e.g. {example}).", format=i18n.date_placeholder(), example=example)
        )
