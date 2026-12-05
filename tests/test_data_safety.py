"""Testes de proteção contra perda de dados e armazenamento seguro de senhas."""

from __future__ import annotations

import _isolate  # noqa: F401  (must come before koin imports)

import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["KOIN_NO_KEYRING"] = "1"

from PySide6.QtWidgets import QApplication

from koin import backend as backend_mod
from koin.backend import KoinkBackend
from koin.fileio import atomic_write_text


class _FakeKeyring:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def store(self, key: str, value: str, profile: str = "default") -> bool:
        self.data[(profile, key)] = value
        return True

    def load(self, key: str, profile: str = "default") -> str | None:
        return self.data.get((profile, key))


class TestDataSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def _mode(self, path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)

    def test_atomic_write_keeps_original_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "ledger.json"
            atomic_write_text(target, '{"ok": 1}')
            self.assertEqual(self._mode(target), 0o600)
            with mock.patch("koin.fileio.os.replace", side_effect=OSError("disco cheio")):
                with self.assertRaises(OSError):
                    atomic_write_text(target, '{"ok": 2}')
            self.assertEqual(json.loads(target.read_text()), {"ok": 1})
            self.assertEqual([p.name for p in Path(td).iterdir()], ["ledger.json"])

    def test_permissions_restricted_on_startup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td) / "data"
            tdir.mkdir(mode=0o755)
            (tdir / "settings.json").write_text("{}")
            (tdir / "settings.json").chmod(0o644)
            KoinkBackend(data_dir=tdir)
            self.assertEqual(self._mode(tdir), 0o700)
            for f in tdir.iterdir():
                self.assertEqual(self._mode(f), 0o600, f.name)

    def test_plaintext_secrets_migrated_to_keyring(self) -> None:
        fake = _FakeKeyring()
        with tempfile.TemporaryDirectory() as td, mock.patch.object(
            backend_mod.secret_store, "store_secret", fake.store
        ), mock.patch.object(backend_mod.secret_store, "load_secret", fake.load):
            tdir = Path(td)
            (tdir / "settings.json").write_text(
                json.dumps({"smtp_password": "app pass ", "auto_backup_password": "bk"})
            )
            b = KoinkBackend(data_dir=tdir)
            saved = json.loads((tdir / "settings.json").read_text())
            self.assertEqual(saved["smtp_password"], "")
            self.assertEqual(saved["auto_backup_password"], "")
            self.assertTrue(saved["smtp_password_in_keyring"])
            self.assertEqual(b._get_secret("smtp_password"), "app pass ")
            self.assertTrue(b.hasBackupPassword)
            self.assertNotIn("app pass", (tdir / "settings.json").read_text())

    def test_secrets_stay_in_file_when_keyring_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            (tdir / "settings.json").write_text(json.dumps({"smtp_password": "x"}))
            b = KoinkBackend(data_dir=tdir)
            self.assertEqual(b._get_secret("smtp_password"), "x")
            self.assertEqual(self._mode(tdir / "settings.json"), 0o600)

    def test_import_creates_safety_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td) / "data"
            b = KoinkBackend(data_dir=tdir)
            wid = b.wallets[0]["id"]
            b.addTransaction("expense", 42.5, wid, "Antes", "Outros", -1, "", "", "")
            before = b.recordCount
            other = Path(td) / "other.kbackup.json"
            KoinkBackend(data_dir=Path(td) / "empty")._ledger.save_koin_backup(other)
            b.importBackupFile(str(other))
            snaps = list((tdir / "safety").glob("koin_pre_import_*.kbackup.json"))
            self.assertEqual(len(snaps), 1)
            restored = KoinkBackend(data_dir=Path(td) / "restore")
            restored.importBackupFile(str(snaps[0]))
            self.assertEqual(restored.recordCount, before)

    def test_backup_rotation_and_exit_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td) / "data"
            bdir = Path(td) / "bk"
            bdir.mkdir()
            for i in range(35):
                f = bdir / f"koin_2020-01-01T00-00-{i:02d}.kbackup.json"
                f.write_text("{}")
                os.utime(f, (1_600_000_000 + i, 1_600_000_000 + i))
            (bdir / "unrelated.txt").write_text("keep")
            b = KoinkBackend(data_dir=tdir)
            b._settings["backup_dir"] = str(bdir)
            b._settings["last_backup_at"] = 0
            b.backupOnExitIfNeeded()
            backups = list(bdir.glob("koin_*.kbackup.json"))
            self.assertEqual(len(backups), backend_mod.AUTO_BACKUP_KEEP)
            self.assertTrue((bdir / "unrelated.txt").exists())
            newest = max(backups, key=lambda p: p.stat().st_mtime)
            self.assertGreater(newest.stat().st_mtime, 1_700_000_000)
            # Sem alterações desde o último backup: não cria outro
            b._settings["last_backup_at"] = int(time.time()) + 5
            b.backupOnExitIfNeeded()
            self.assertEqual(len(list(bdir.glob("koin_*.kbackup.json"))), backend_mod.AUTO_BACKUP_KEEP)

    def test_corrupt_ledger_recovered_from_backup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td) / "data"
            bdir = Path(td) / "bk"
            b = KoinkBackend(data_dir=tdir)
            wid = b.wallets[0]["id"]
            b.addTransaction("income", 1000, wid, "Salário", "Salário", -1, "", "", "")
            b._settings["backup_dir"] = str(bdir)
            b._save_settings()
            b.runBackupNow()
            count = b.recordCount
            (tdir / "koin_ledger.json").write_text('{"records": [')
            b2 = KoinkBackend(data_dir=tdir)
            self.assertEqual(b2.recordCount, count)
            self.assertEqual(len(list(tdir.glob("koin_ledger.corrupt-*.json"))), 1)

    def test_lockout_escalates_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            b = KoinkBackend(data_dir=tdir)
            self.assertFalse(b.enablePasswordLock("12345", ""))
            self.assertTrue(b.enablePasswordLock("123456", ""))
            b.lockNow()
            for _ in range(5):
                b.unlockWithPassword("errada")
            first_wait = b._lock_cooldown_until - int(time.time())
            self.assertTrue(10 <= first_wait <= 15)
            b._lock_cooldown_until = 0
            for _ in range(5):
                b.unlockWithPassword("errada")
            second_wait = b._lock_cooldown_until - int(time.time())
            self.assertTrue(25 <= second_wait <= 30)
            # Reiniciar o app não zera a espera
            b2 = KoinkBackend(data_dir=tdir)
            self.assertFalse(b2.unlockWithPassword("123456"))
            b2._lock_cooldown_until = 0
            self.assertTrue(b2.unlockWithPassword("123456"))
            self.assertEqual(b2._lockout_level, 0)

    def test_amounts_rounded_to_cents(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            b = KoinkBackend(data_dir=Path(td))
            wid = b.wallets[0]["id"]
            b.addTransaction("expense", 10.129999, wid, "Café", "Outros", -1, "", "", "")
            rec = max(b._ledger.records, key=lambda r: int(r["id"]))
            self.assertEqual(rec["value"], -10.13)


if __name__ == "__main__":
    unittest.main()
