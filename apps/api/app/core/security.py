"""Hash de senhas, tokens JWT e criptografia de credenciais BYOK."""
import base64
import hashlib
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.db import utcnow

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except VerifyMismatchError:
        return False


def create_token(subject: str, scope: str = "access", minutes: int | None = None, **extra) -> str:
    s = get_settings()
    exp = utcnow() + timedelta(minutes=minutes or s.access_token_minutes)
    payload = {"sub": subject, "scope": scope, "exp": exp, **extra}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_token(token: str, scope: str = "access") -> dict:
    payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    if payload.get("scope") != scope:
        raise jwt.InvalidTokenError("escopo inválido")
    return payload


def _fernet() -> Fernet:
    s = get_settings()
    key = s.encryption_key
    if not key:  # somente development: deriva uma chave do secret_key
        key = base64.urlsafe_b64encode(hashlib.sha256(s.secret_key.encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError("Não foi possível descriptografar a credencial (chave alterada?)") from exc


def mask_secret(value: str) -> str:
    return "" if not value else ("•" * 6 + value[-4:] if len(value) > 8 else "•" * 6)
