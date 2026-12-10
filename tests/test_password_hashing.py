from __future__ import annotations

import hashlib
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.seed import hash_password, is_legacy_hash, verify_password


def test_pbkdf2_unique_salts_and_verification():
    h1 = hash_password("SecretPass!2026")
    h2 = hash_password("SecretPass!2026")

    assert h1 != h2
    assert h1.startswith("pbkdf2_sha256$310000$")
    assert not is_legacy_hash(h1)
    assert verify_password("SecretPass!2026", h1) is True
    assert verify_password("WrongPassword", h1) is False


def test_legacy_sha256_hash_verification():
    legacy = hashlib.sha256(b"sparx-salt:demo123").hexdigest()
    assert is_legacy_hash(legacy) is True
    assert verify_password("demo123", legacy) is True
    assert verify_password("badpass", legacy) is False
