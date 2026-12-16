"""Private, atomic file handling for encrypted MOCHI state snapshots.

Only authenticated ciphertext is written. Decrypted state remains in memory.
"""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from typing import Any

from .private_state import MAX_ENVELOPE_BYTES, decrypt_state, encrypt_state


def write_encrypted_snapshot(
    path: str | Path,
    snapshot: dict[str, Any],
    *,
    key: bytes,
    key_id: str,
) -> None:
    """Encrypt and atomically replace a snapshot file with owner-only permissions."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.is_symlink():
        raise ValueError("Private-state target must not be a symbolic link.")

    encrypted = encrypt_state(snapshot, key=key, key_id=key_id)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".mochi-state-", suffix=".tmp", dir=str(target.parent)
    )
    temporary = Path(temporary_name)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encrypted)
            stream.flush()
            os.fsync(stream.fileno())
        if target.is_symlink():
            raise ValueError("Private-state target must not be a symbolic link.")
        os.replace(temporary, target)
        if hasattr(os, "chmod"):
            os.chmod(target, 0o600)
    except Exception:
        try:
            os.close(descriptor)
        except OSError:
            pass
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise


def read_encrypted_snapshot(
    path: str | Path,
    *,
    key: bytes,
    expected_key_id: str,
) -> dict[str, Any]:
    """Read a bounded regular ciphertext file and authenticate before returning state."""
    target = Path(path)
    if target.is_symlink():
        raise ValueError("Private-state source must not be a symbolic link.")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(target, flags)
    except OSError as exc:
        raise ValueError("Private-state file could not be opened safely.") from exc
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Private-state source must be a regular file.")
        if metadata.st_size <= 0 or metadata.st_size > MAX_ENVELOPE_BYTES:
            raise ValueError("Private-state file size is invalid.")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            encrypted = stream.read(MAX_ENVELOPE_BYTES + 1)
        if len(encrypted) > MAX_ENVELOPE_BYTES:
            raise ValueError("Private-state file exceeds the size limit.")
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return decrypt_state(encrypted, key=key, expected_key_id=expected_key_id)
