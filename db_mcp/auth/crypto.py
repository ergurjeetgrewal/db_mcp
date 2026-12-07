from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


def generate_creds_key() -> str:
    return Fernet.generate_key().decode("ascii")


def _fernet(key: str) -> Fernet:
    raw = (key or "").strip()
    if not raw:
        raise ValueError("DB_MCP_CREDS_KEY is empty")
    try:
        return Fernet(raw.encode("ascii") if isinstance(raw, str) else raw)
    except Exception as exc:
        raise ValueError(
            "DB_MCP_CREDS_KEY must be a Fernet key "
            '(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")'
        ) from exc


def encrypt_secret(plaintext: str, key: str) -> str:
    if plaintext is None:
        raise ValueError("plaintext required")
    return _fernet(key).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, key: str) -> str:
    if not ciphertext:
        raise ValueError("ciphertext required")
    try:
        return _fernet(key).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt secret (wrong DB_MCP_CREDS_KEY?)") from exc
