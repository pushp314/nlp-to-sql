import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

_PREFIX = "enc::"


def _get_fernet() -> Fernet:
    """Derive a deterministic 32-byte URL-safe key from configuration."""
    raw_key = os.getenv("DB_ENCRYPTION_KEY") or getattr(settings, "SECRET_KEY", "dev-fallback-key")
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a plaintext secret if non-empty and not already encrypted."""
    if not plaintext:
        return ""
    if plaintext.startswith(_PREFIX):
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{_PREFIX}{token}"


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored secret, transparently supporting legacy plaintext values."""
    if not ciphertext:
        return ""
    if not ciphertext.startswith(_PREFIX):
        return ciphertext
    token = ciphertext[len(_PREFIX):]
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""
