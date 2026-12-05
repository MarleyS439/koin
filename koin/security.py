"""Utilitários criptográficos e de segurança para o Koin.

Fornece:
- Hash e verificação de senha de bloqueio com scrypt + salt aleatório.
- Geração e validação de arquivo/código de recuperação (.kreset).
- Envio de código OTP por e-mail (SMTP TLS/SSL) com validade limitada.
- Criptografia autenticada (AES-256-GCM + scrypt) para backups (.kbackup.enc).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .fileio import atomic_write_text
from .i18n import tr

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_LEN = 32
BACKUP_AAD = b"koink-backup-v1"
OTP_TTL_SECONDS = 900  # 15 minutos


def _b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def derive_key(secret: str, salt: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    return hashlib.scrypt(
        secret.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=SCRYPT_LEN,
    )


def hash_secret(secret: str) -> dict[str, Any]:
    """Gera hash scrypt com salt aleatório de 16 bytes."""
    salt = secrets.token_bytes(16)
    digest = derive_key(secret, salt)
    return {
        "kdf": "scrypt",
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "salt": _b64e(salt),
        "hash": _b64e(digest),
    }


def verify_secret(secret: str, record: dict[str, Any] | None) -> bool:
    """Verifica um segredo contra um registro scrypt em tempo constante."""
    if not secret or not isinstance(record, dict):
        return False
    try:
        salt = _b64d(str(record["salt"]))
        expected = _b64d(str(record["hash"]))
        n = int(record.get("n", SCRYPT_N))
        r = int(record.get("r", SCRYPT_R))
        p = int(record.get("p", SCRYPT_P))
        candidate = derive_key(secret, salt, n=n, r=r, p=p)
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def generate_reset_code() -> str:
    """Gera código de recuperação legível de alta entropia (ex: KOIN-XXXX-XXXX-XXXX-XXXX)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    groups = [
        "".join(secrets.choice(alphabet) for _ in range(4))
        for _ in range(4)
    ]
    return "KOIN-" + "-".join(groups)


def create_reset_file(path: Path) -> tuple[str, dict[str, Any]]:
    """Cria arquivo .kreset com código de recuperação e retorna (código_em_claro, registro_hash)."""
    code = generate_reset_code()
    record = hash_secret(code)
    payload = {
        "app": "Koin",
        "type": "koink_password_reset",
        "version": 1,
        "created_at": int(time.time()),
        "reset_code": code,
    }
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2))
    return code, record


def extract_reset_code_from_file(path: Path) -> str:
    """Lê o código de recuperação de um arquivo .kreset."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("type") != "koink_password_reset":
        raise ValueError(tr("Invalid recovery file."))
    code = str(data.get("reset_code") or "").strip().upper()
    if not code:
        raise ValueError(tr("The recovery code is missing from the file."))
    return code


def generate_email_otp() -> tuple[str, dict[str, Any]]:
    """Gera código OTP de 6 dígitos com validade de 15 minutos."""
    otp = f"{secrets.randbelow(1_000_000):06d}"
    record = hash_secret(otp)
    record["expires_at"] = int(time.time()) + OTP_TTL_SECONDS
    return otp, record


def verify_email_otp(otp: str, record: dict[str, Any] | None) -> bool:
    if not record:
        return False
    if int(time.time()) > int(record.get("expires_at") or 0):
        return False
    return verify_secret(otp.strip(), record)


def send_recovery_email(
    to_email: str,
    otp_code: str,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    use_ssl: bool = False,
) -> None:
    """Envia código de recuperação por e-mail via SMTP TLS/SSL."""
    if not to_email.strip() or not smtp_host.strip():
        raise ValueError(tr("Enter the destination e-mail and the SMTP server."))

    msg = EmailMessage()
    msg["Subject"] = tr("Koin — access recovery code")
    msg["From"] = smtp_user.strip() or to_email.strip()
    msg["To"] = to_email.strip()
    msg.set_content(
        tr(
            "Hello,\n\n"
            "Your Koin recovery code is: {code}\n\n"
            "This code expires in 15 minutes.\n"
            "If you did not request this recovery, ignore this e-mail.\n",
            code=otp_code,
        )
    )

    port = int(smtp_port or (465 if use_ssl else 587))
    if use_ssl:
        with smtplib.SMTP_SSL(smtp_host.strip(), port, timeout=15) as server:
            if smtp_user.strip():
                server.login(smtp_user.strip(), smtp_password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host.strip(), port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            if smtp_user.strip():
                server.login(smtp_user.strip(), smtp_password)
            server.send_message(msg)


def encrypt_backup_payload(data: dict[str, Any], password: str) -> dict[str, Any]:
    """Criptografa um dicionário de backup usando scrypt + AES-256-GCM."""
    if not password:
        raise ValueError(tr("Enter a password to encrypt the backup."))
    plaintext = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    key = derive_key(password, salt)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, BACKUP_AAD)
    return {
        "koin_encrypted_backup": 1,
        "app": "Koin",
        "kdf": "scrypt",
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "cipher": "AES-256-GCM",
        "salt": _b64e(salt),
        "nonce": _b64e(nonce),
        "ciphertext": _b64e(ciphertext),
    }


def decrypt_backup_payload(envelope: dict[str, Any], password: str) -> dict[str, Any]:
    """Descriptografa um envelope .kbackup.enc validando a senha e integridade."""
    if not password:
        raise ValueError(tr("Enter the backup password."))
    if not isinstance(envelope, dict) or "koin_encrypted_backup" not in envelope:
        raise ValueError(tr("This file is not an encrypted Koin backup."))
    try:
        salt = _b64d(str(envelope["salt"]))
        nonce = _b64d(str(envelope["nonce"]))
        ciphertext = _b64d(str(envelope["ciphertext"]))
        n = int(envelope.get("n", SCRYPT_N))
        r = int(envelope.get("r", SCRYPT_R))
        p = int(envelope.get("p", SCRYPT_P))
        key = derive_key(password, salt, n=n, r=r, p=p)
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, BACKUP_AAD)
        return json.loads(plaintext.decode("utf-8"))
    except InvalidTag as exc:
        raise ValueError(tr("Wrong password or damaged backup file.")) from exc


def is_encrypted_backup_file(path: Path) -> bool:
    """Detecta rapidamente se um arquivo de backup está criptografado."""
    if path.name.endswith(".kbackup.enc"):
        return True
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return isinstance(raw, dict) and "koin_encrypted_backup" in raw
    except Exception:
        return False
