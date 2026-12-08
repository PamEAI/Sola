"""API Key encryption using Fernet symmetric encryption.

The encryption key can be supplied explicitly via the ``API_KEY_ENCRYPTION_KEY``
environment variable. When set, the same key is used for encryption and decryption
regardless of container rebuilds or data directory resets, as long as the same
value is provided.

If the environment variable is not set, the key is loaded from (or generated and
saved to) a file in the data directory, which persists across Docker rebuilds via
volume mounts.

Usage:
    encrypted = encrypt_api_key("sk-my-secret")
    decrypted = decrypt_api_key(encrypted)
    masked = mask_api_key("sk-my-secret")  # -> "sk-****cret"
"""

import base64
import os
from pathlib import Path
from cryptography.fernet import Fernet

from src.config import settings

_KEY_FILENAME = ".api_key_fernet"
_key_cache: Fernet | None = None


def _get_key_path() -> Path:
    """Get the path to the encryption key file.

    Stored in the logs directory which is volume-backed in Docker,
    ensuring the key survives container rebuilds.
    """
    logs_dir = Path(settings.data_dir) / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir / _KEY_FILENAME


def _is_valid_fernet_key(key: str) -> bool:
    """Validate that ``key`` looks like a Fernet key.

    Fernet keys are 32 bytes encoded with URL-safe base64, which yields a
    43-character string (or 44 with padding). We accept both forms.
    """
    if not key or not isinstance(key, str):
        return False
    try:
        decoded = base64.urlsafe_b64decode(key.encode())
        return len(decoded) == 32
    except Exception:
        return False


def _load_key_from_env() -> Fernet | None:
    """Load Fernet key from ``API_KEY_ENCRYPTION_KEY`` if it is valid."""
    env_key = settings.api_key_encryption_key
    if env_key and _is_valid_fernet_key(env_key):
        return Fernet(env_key.encode())
    return None


def _load_or_create_file_key() -> Fernet:
    """Load existing Fernet key from file, or create a new one."""
    key_path = _get_key_path()
    key_path.parent.mkdir(parents=True, exist_ok=True)

    if key_path.exists():
        key_bytes = key_path.read_bytes()
        if not _is_valid_fernet_key(key_bytes.decode()):
            # File exists but contains invalid data; generate a new key.
            # Existing encrypted values will become unreadable, which is
            # unavoidable when the original key is lost.
            key_bytes = Fernet.generate_key()
            key_path.write_bytes(key_bytes)
        return Fernet(key_bytes)

    key_bytes = Fernet.generate_key()
    key_path.write_bytes(key_bytes)
    # Restrict permissions on Unix-like systems
    try:
        os.chmod(key_path, 0o600)
    except Exception:
        pass
    return Fernet(key_bytes)


def _load_or_create_key() -> Fernet:
    """Load Fernet key from env, then file, then generate a new one."""
    global _key_cache
    if _key_cache is not None:
        return _key_cache

    _key_cache = _load_key_from_env()
    if _key_cache is None:
        _key_cache = _load_or_create_file_key()
    return _key_cache


def encrypt_api_key(plaintext: str) -> str:
    """Encrypt a plaintext API key. Returns base64-encoded ciphertext."""
    if not plaintext:
        return ""
    fernet = _load_or_create_key()
    return fernet.encrypt(plaintext.encode()).decode()


def decrypt_api_key(ciphertext: str) -> str:
    """Decrypt an encrypted API key. Returns the original plaintext."""
    if not ciphertext:
        return ""
    fernet = _load_or_create_key()
    try:
        return fernet.decrypt(ciphertext.encode()).decode()
    except Exception:
        # If decryption fails (e.g., key was rotated), return the ciphertext
        # as-is so the old key is still visible (though likely invalid).
        return ciphertext


def mask_api_key(raw: str) -> str:
    """Mask an API key for display: show first 4 + '****' + last 4.

    If the key is too short, show only the mask.
    Does NOT attempt decryption — pass the decrypted plaintext for masking,
    or pass the ciphertext if you want to mask the encrypted form.
    """
    if not raw:
        return ""
    if len(raw) <= 8:
        return raw[:2] + "****"
    return raw[:4] + "****" + raw[-4:]


def is_encrypted(value: str) -> bool:
    """Heuristic check: Fernet ciphertext starts with 'gAAAAA'."""
    return value.startswith("gAAAAA")


def generate_fernet_key() -> str:
    """Generate a new URL-safe base64-encoded Fernet key.

    This can be used to populate the ``API_KEY_ENCRYPTION_KEY`` environment
    variable so that encrypted API keys remain recoverable across rebuilds.
    """
    return Fernet.generate_key().decode()
