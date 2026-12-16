"""Armazenamento de áudio. Implementação local; R2/MinIO (S3) entra atrás da mesma interface."""
import re
from pathlib import Path

from app.core.config import get_settings

_SAFE = re.compile(r"^[A-Za-z0-9/_.-]+$")


def _path(key: str) -> Path:
    if not _SAFE.match(key) or ".." in key:
        raise ValueError("chave de armazenamento inválida")
    root = get_settings().storage_dir.resolve()
    p = (root / key).resolve()
    if root not in p.parents:
        raise ValueError("chave fora do diretório de armazenamento")
    return p


def save(key: str, data: bytes) -> None:
    p = _path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def read(key: str) -> bytes:
    return _path(key).read_bytes()


def local_path(key: str) -> Path:
    return _path(key)


def delete(key: str) -> None:
    _path(key).unlink(missing_ok=True)


def delete_prefix(prefix: str) -> None:
    root = _path(prefix)
    if root.is_dir():
        for f in sorted(root.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
        root.rmdir()
