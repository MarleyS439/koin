"""Testes para data/hora, cofres isolados, bloqueio por senha, recuperação e backups criptografados."""

from __future__ import annotations

import _isolate  # noqa: F401  (must come before koin imports)

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["KOIN_NO_KEYRING"] = "1"

from PySide6.QtWidgets import QApplication

from koin.backend import KoinkBackend
from koin.notifications import build_daily_tip
from koin.oinkoin_format import OinkoinLedger
from koin.security import (
    decrypt_backup_payload,
    encrypt_backup_payload,
    generate_email_otp,
    is_encrypted_backup_file,
    verify_email_otp,
)


class TestSecurityVaultsAndDateTime(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_datetime_validation_and_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            backend = KoinkBackend(data_dir=Path(tmp))
            self.assertEqual(backend.validateDateTime("22/11/2026 14:35"), "")
            self.assertEqual(backend.validateDateTime("22/11/2026 14:35:10"), "")
            self.assertEqual(backend.validateDateTime("22/11/2026"), "")
            self.assertNotEqual(backend.validateDateTime("32/13/2026 25:99"), "")
            self.assertNotEqual(backend.validateDateTime("texto-invalido"), "")

            ms = backend._parse_date_to_ms("22/11/2026 14:35")
            self.assertGreater(ms, 0)

    def test_vaults_isolated_from_normal_summary(self) -> None:
        ledger = OinkoinLedger.empty()
        w = ledger.add_wallet("Conta Corrente", initial_amount=1000.0)
        self.assertEqual(ledger.total_balance(), 1000.0)

        v = ledger.add_vault("Reserva Emergência", initial_amount=5000.0, goal=10000.0)
        # Cofre NÃO deve entrar no total_balance das contas normais
        self.assertEqual(ledger.total_balance(), 1000.0)
        self.assertEqual(ledger.total_vaults_balance(), 5000.0)

        # Depósito vinculado à conta normal: reduz conta normal, aumenta cofre
        ledger.move_vault_funds(v["id"], "deposit", 250.0, wallet_id=w["id"], note="Aporte")
        self.assertEqual(ledger.total_balance(), 750.0)
        self.assertEqual(ledger.total_vaults_balance(), 5250.0)

        # Resgate avulso: reduz cofre, não altera conta normal
        ledger.move_vault_funds(v["id"], "withdraw", 100.0, wallet_id=None, note="Avulso")
        self.assertEqual(ledger.total_balance(), 750.0)
        self.assertEqual(ledger.total_vaults_balance(), 5150.0)

        # Resgate excedendo saldo falha
        with self.assertRaises(ValueError):
            ledger.move_vault_funds(v["id"], "withdraw", 99999.0)

        # Oinkoin export não vaza koin_vaults
        oink = ledger.to_oinkoin_dict()
        self.assertNotIn("koin_vaults", oink)

    def test_password_lock_and_reset_file_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            backend = KoinkBackend(data_dir=tdir)
            self.assertFalse(backend.isLocked)

            self.assertTrue(backend.enablePasswordLock("SenhaForte123", "user@example.com"))
            self.assertTrue(backend.lockEnabled)

            backend.lockNow()
            self.assertTrue(backend.isLocked)
            self.assertFalse(backend.unlockWithPassword("errada"))
            self.assertTrue(backend.isLocked)
            self.assertTrue(backend.unlockWithPassword("SenhaForte123"))
            self.assertFalse(backend.isLocked)

            # Arquivo de reset (.kreset)
            reset_path = tdir / "meu_reset.kreset"
            code = backend.generateResetFile(str(reset_path))
            self.assertTrue(code.startswith("KOIN-"))
            self.assertTrue(reset_path.is_file())
            self.assertEqual(backend.readResetCodeFromFile(str(reset_path)), code)

            backend.lockNow()
            self.assertFalse(backend.recoverWithResetCode("KOIN-0000-0000-0000-0000", "NovaSenha99"))
            self.assertTrue(backend.recoverWithResetCode(code, "NovaSenha99"))
            self.assertFalse(backend.isLocked)
            # Código de reset é uso único
            self.assertFalse(backend.recoverWithResetCode(code, "OutraSenha"))

            backend.lockNow()
            self.assertTrue(backend.unlockWithPassword("NovaSenha99"))

    def test_email_otp_generation_and_verification(self) -> None:
        otp, rec = generate_email_otp()
        self.assertEqual(len(otp), 6)
        self.assertTrue(verify_email_otp(otp, rec))
        self.assertFalse(verify_email_otp("000000" if otp != "000000" else "111111", rec))

    def test_encrypted_backup_roundtrip_and_password_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            backend = KoinkBackend(data_dir=tdir)
            backend.addVault("Cofre Secreto", 1234.56, 5000.0, "#8e44ad", "Teste")

            enc_path = tdir / "teste.kbackup.enc"
            self.assertTrue(backend.exportEncryptedBackupFile(str(enc_path), "ChaveBackup!42"))
            self.assertTrue(is_encrypted_backup_file(enc_path))

            # Não vaza conteúdo em texto claro
            raw_text = enc_path.read_text(encoding="utf-8")
            self.assertNotIn("Cofre Secreto", raw_text)

            # importBackupFile detecta criptografia e emite backupPasswordRequired
            prompted: list[str] = []
            backend.backupPasswordRequired.connect(prompted.append)
            backend.importBackupFile(str(enc_path))
            self.assertEqual(prompted, [str(enc_path)])

            # Senha errada falha; senha correta restaura
            self.assertFalse(backend.importEncryptedBackupFile(str(enc_path), "SenhaErrada"))
            self.assertTrue(backend.importEncryptedBackupFile(str(enc_path), "ChaveBackup!42"))
            self.assertEqual(backend.totalVaultsBalance, 1234.56)

            # Teste direto encrypt/decrypt payload
            env = encrypt_backup_payload({"ok": 1}, "abc")
            self.assertEqual(decrypt_backup_payload(env, "abc"), {"ok": 1})
            with self.assertRaises(ValueError):
                decrypt_backup_payload(env, "xyz")

    def test_contextual_daily_tips_scenarios(self) -> None:
        import datetime

        now = datetime.datetime(2026, 11, 22, 10, 0)
        # 1. Sem registros ainda
        _, body_empty = build_daily_tip({}, "morning", [], total_balance=0.0, records=[], now_dt=now)
        self.assertIn("first entry", body_empty)

        # 2. 4 dias sem registro
        old_ms = int((now - datetime.timedelta(days=4)).timestamp() * 1000)
        _, body_stale = build_daily_tip({}, "morning", [], total_balance=500.0, records=[{"datetime": old_ms}], now_dt=now)
        self.assertIn("No new entries for 4 days", body_stale)

        # 3. Noite sem registro hoje -> lembra de anotar antes de encerrar o dia
        _, body_night = build_daily_tip({}, "night", [], total_balance=500.0, records=[{"datetime": old_ms}], now_dt=now)
        self.assertIn("No entries for 4 days", body_night)

        # 4. Cofre perto da meta (85%) na tarde
        vaults = [{"name": "Viagem", "balance": 850.0, "goal": 1000.0}]
        _, body_vault = build_daily_tip({}, "afternoon", [], total_balance=500.0, records=[], vaults=vaults, now_dt=now)
        self.assertIn("Viagem", body_vault)
        self.assertIn("85%", body_vault)

    def test_privacy_mode_and_auto_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            backend = KoinkBackend(data_dir=tdir)
            self.assertFalse(backend.privacyMode)

            backend.togglePrivacyMode()
            self.assertTrue(backend.privacyMode)

            # Persiste entre instâncias
            backend2 = KoinkBackend(data_dir=tdir)
            self.assertTrue(backend2.privacyMode)
            backend2.setPrivacyMode(False)
            self.assertFalse(backend2.privacyMode)

            # Auto-bloqueio ao minimizar para bandeja e por inatividade
            self.assertTrue(backend2.enablePasswordLock("Senha123", ""))
            self.assertTrue(backend2.autoLockOnTray)
            self.assertEqual(backend2.autoLockMinutes, 0)

            backend2.handleWindowHidden()
            self.assertTrue(backend2.isLocked)
            self.assertTrue(backend2.unlockWithPassword("Senha123"))

            backend2.saveAutoLockSettings(False, 5)
            backend2.handleWindowHidden()
            self.assertFalse(backend2.isLocked)

            backend2._last_activity_at -= 305
            backend2._check_inactivity()
            self.assertTrue(backend2.isLocked)


if __name__ == "__main__":
    unittest.main()
