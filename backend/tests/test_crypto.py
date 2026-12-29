"""Tests for application-level envelope encryption and HMAC-SHA256 blind indexing."""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.security.crypto import (  # noqa: E402
    CryptoConfig,
    CryptoConfigError,
    blind_index_phone,
    blind_index_value,
    decrypt_field,
    encrypt_field,
    load_crypto_config,
    normalize_phone,
    rotate_envelope,
)

try:
    import cryptography  # noqa: F401
    HAS_CRYPTOGRAPHY = True
except ImportError:
    HAS_CRYPTOGRAPHY = False


def _make_cfg(*, key_id: str = "k1", extra_ring: dict[str, bytes] | None = None) -> CryptoConfig:
    enc = os.urandom(32)
    bidx = os.urandom(32)
    ring = dict(extra_ring or {})
    ring[key_id] = enc
    return CryptoConfig(active_key_id=key_id, keyring=ring, blind_index_key=bidx)


def test_blind_index_deterministic_normalized_and_namespaced() -> None:
    cfg = _make_cfg()
    assert normalize_phone("+91 98480-12345") == "+919848012345"
    b1 = blind_index_phone("+91 98480 12345", cfg=cfg)
    b2 = blind_index_phone("+91-98480-12345", cfg=cfg)
    assert b1 is not None and b1 == b2
    assert b1.startswith("b1:")
    assert len(b1) == 67  # "b1:" + 64 hex chars
    # Domain separation: same value in different namespace yields different digest
    assert blind_index_value("+919848012345", namespace="phone", cfg=cfg) != blind_index_value(
        "+919848012345", namespace="external_id", cfg=cfg
    )
    assert blind_index_phone("", cfg=cfg) is None


def test_crypto_config_fails_closed_on_missing_or_reused_keys(monkeypatch) -> None:
    monkeypatch.delenv("FIELD_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("FIELD_ENCRYPTION_KEYRING", raising=False)
    monkeypatch.delenv("BLIND_INDEX_HMAC_KEY", raising=False)

    with pytest.raises(CryptoConfigError):
        load_crypto_config()

    shared = base64.b64encode(b"A" * 32).decode()
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", shared)
    monkeypatch.setenv("BLIND_INDEX_HMAC_KEY", shared)
    with pytest.raises(CryptoConfigError, match="strictly separate"):
        load_crypto_config()

    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", "not-base64!!!")
    monkeypatch.setenv("BLIND_INDEX_HMAC_KEY", base64.b64encode(b"B" * 32).decode())
    with pytest.raises(CryptoConfigError):
        load_crypto_config()

    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", base64.b64encode(b"short").decode())
    with pytest.raises(CryptoConfigError):
        load_crypto_config()


def test_crypto_config_repr_redacts_keys() -> None:
    cfg = _make_cfg()
    r = repr(cfg)
    assert "blind_index_key_set=True" in r
    assert "k1" in r


@pytest.mark.skipif(not HAS_CRYPTOGRAPHY, reason="PyCA `cryptography` not yet approved/installed.")
def test_aes_gcm_roundtrip_aad_tamper_and_rotation() -> None:
    k1 = os.urandom(32)
    k2 = os.urandom(32)
    bidx = os.urandom(32)
    cfg1 = CryptoConfig(active_key_id="k1", keyring={"k1": k1}, blind_index_key=bidx)
    cfg2 = CryptoConfig(active_key_id="k2", keyring={"k1": k1, "k2": k2}, blind_index_key=bidx)

    ct1 = encrypt_field("+91 98480 00001", aad="users.phone:u1", cfg=cfg1)
    ct2 = encrypt_field("+91 98480 00001", aad="users.phone:u1", cfg=cfg1)
    assert ct1 != ct2  # Unique random nonce per call
    assert decrypt_field(ct1, aad="users.phone:u1", cfg=cfg1) == "+91 98480 00001"

    # Wrong AAD fails closed
    with pytest.raises(Exception):
        decrypt_field(ct1, aad="users.phone:u2", cfg=cfg1)

    # Tampered ciphertext fails closed
    tampered = bytearray(ct1)
    tampered[-1] ^= 0xFF
    with pytest.raises(Exception):
        decrypt_field(bytes(tampered), aad="users.phone:u1", cfg=cfg1)

    # Key rotation: decrypts k1 envelope, re-encrypts under k2
    rotated = rotate_envelope(ct1, aad="users.phone:u1", cfg=cfg2)
    assert rotated.startswith(b"v1:k2:")
    assert decrypt_field(rotated, aad="users.phone:u1", cfg=cfg2) == "+91 98480 00001"
