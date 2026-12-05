"""Armazenamento de senhas no cofre do sistema (KWallet/GNOME Keyring via Secret Service).

Usa a ferramenta ``secret-tool`` (libsecret), presente no KDE Plasma, para não
depender de bibliotecas Python extras. Se o cofre não estiver disponível, as
funções retornam False/None e o chamador decide o que fazer — o Koin nunca
volta a gravar a senha em texto puro no settings.json sem avisar.
"""

from __future__ import annotations

import os
import shutil
import subprocess

_SERVICE = "org.kde.koin"  # kept from earlier versions so saved passwords keep working
_TIMEOUT = 20


def _tool() -> str | None:
    if os.environ.get("KOIN_NO_KEYRING"):  # usado nos testes para não tocar no cofre real
        return None
    return shutil.which("secret-tool")


def is_available() -> bool:
    return _tool() is not None


def store_secret(key: str, value: str, profile: str = "default") -> bool:
    tool = _tool()
    if not tool:
        return False
    try:
        proc = subprocess.run(
            [tool, "store", f"--label=Koin: {key}", "service", _SERVICE, "profile", profile, "key", key],
            input=value.encode("utf-8"),
            capture_output=True,
            timeout=_TIMEOUT,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def load_secret(key: str, profile: str = "default") -> str | None:
    tool = _tool()
    if not tool:
        return None
    try:
        proc = subprocess.run(
            [tool, "lookup", "service", _SERVICE, "profile", profile, "key", key],
            capture_output=True,
            timeout=_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8")


def delete_secret(key: str, profile: str = "default") -> bool:
    tool = _tool()
    if not tool:
        return False
    try:
        proc = subprocess.run(
            [tool, "clear", "service", _SERVICE, "profile", profile, "key", key],
            capture_output=True,
            timeout=_TIMEOUT,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
