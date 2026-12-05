"""Gravação segura de arquivos: escrita atômica e permissões restritas.

Todos os arquivos do Koin (livro-razão, configurações, backups) passam por aqui,
para que uma queda de energia ou travamento no meio da gravação nunca deixe um
arquivo vazio ou corrompido: o conteúdo é escrito num arquivo temporário na
mesma pasta, sincronizado em disco e só então trocado pelo original
(``os.replace`` é atômico no mesmo sistema de arquivos).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

PRIVATE_FILE_MODE = 0o600
PRIVATE_DIR_MODE = 0o700


def atomic_write_text(path: Path, text: str, mode: int = PRIVATE_FILE_MODE) -> None:
    """Escreve ``text`` em ``path`` de forma atômica, com permissão ``mode``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def restrict_permissions(directory: Path) -> None:
    """Deixa a pasta e seus arquivos legíveis apenas pelo dono (700/600)."""
    directory = Path(directory)
    if not directory.is_dir():
        return
    try:
        directory.chmod(PRIVATE_DIR_MODE)
    except OSError:
        pass
    for child in directory.iterdir():
        try:
            if child.is_file() and not child.is_symlink():
                child.chmod(PRIVATE_FILE_MODE)
            elif child.is_dir() and not child.is_symlink():
                restrict_permissions(child)
        except OSError:
            pass
