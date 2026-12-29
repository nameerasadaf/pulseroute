"""
Application-level authenticated envelope encryption and HMAC blind indexing.

Security design:
- Authenticated Encryption: AES-256-GCM via PyCA `cryptography` (vetted library — ZERO custom crypto).
  * Envelope format (binary BYTEA): `b"v1:" + key_id + b":" + nonce_12 + ciphertext_and_tag`
  * Secure random 96-bit nonce per encryption (`os.urandom(12)`).
  * Optional Associated Data (AAD) binds ciphertext to column/record context.
  * Keyring rotation: `FIELD_ENCRYPTION_KEY_ID` + `FIELD_ENCRYPTION_KEY` (current key, base64 32 bytes)
    and optional `FIELD_ENCRYPTION_KEYRING` (`"k1:<b64>,k2:<b64>"`) for zero-downtime decryption.
- Blind Indexing: RFC 2104 HMAC-SHA256 using Python stdlib (`hmac`, `hashlib`) and a
  SEPARATE key (`BLIND_INDEX_HMAC_KEY`, base64 >= 32 bytes).
  * Versioned format: `"b1:<64-char-hex>"`
  * Domain-separated by namespace (e.g. `"phone"`, `"external_id"`).
- Fail-closed: missing, malformed, or short keys raise `CryptoConfigError`. Never falls back
  to plaintext storage. Missing `cryptography` raises `CryptoUnavailableError`.
- Never prints or logs keys or plaintext values.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass

_ENVELOPE_PREFIX = b"v1:"
_NONCE_LEN = 12
_AES_KEY_LEN = 32
_MIN_HMAC_KEY_LEN = 32
_KEY_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,24}$")


class CryptoConfigError(RuntimeError):
    """Raised when encryption or blind-index keys are missing, invalid, or reused."""


class CryptoUnavailableError(RuntimeError):
    """Raised when the vetted `cryptography` dependency is not installed."""


def _decode_b64_key(raw: str, label: str, *, exact_len: int | None = None, min_len: int = 32) -> bytes:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise CryptoConfigError(f"{label} is not configured.")
    try:
        key_bytes = base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise CryptoConfigError(f"{label} is not valid base64.") from exc
    if exact_len is not None and len(key_bytes) != exact_len:
        raise CryptoConfigError(f"{label} must decode to exactly {exact_len} bytes.")
    if len(key_bytes) < min_len:
        raise CryptoConfigError(f"{label} must decode to at least {min_len} bytes.")
    return key_bytes


def _require_aesgcm():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore import-not-found
    except ImportError as exc:
        raise CryptoUnavailableError(
            "PyCA `cryptography` package is not installed. "
            "Approve installing `cryptography` before enabling envelope encryption."
        ) from exc
    return AESGCM


@dataclass(frozen=True)
class CryptoConfig:
    active_key_id: str
    keyring: dict[str, bytes]
    blind_index_key: bytes

    def __repr__(self) -> str:
        return (
            f"CryptoConfig(active_key_id={self.active_key_id!r}, "
            f"keyring_ids={sorted(self.keyring.keys())}, blind_index_key_set={bool(self.blind_index_key)})"
        )


def load_crypto_config(*, require_encryption_key: bool = True, require_blind_key: bool = True) -> CryptoConfig:
    active_id = (os.getenv("FIELD_ENCRYPTION_KEY_ID") or "k1").strip()
    if not _KEY_ID_RE.match(active_id):
        raise CryptoConfigError("FIELD_ENCRYPTION_KEY_ID contains invalid characters.")

    keyring: dict[str, bytes] = {}
    raw_ring = (os.getenv("FIELD_ENCRYPTION_KEYRING") or "").strip()
    if raw_ring:
        for entry in raw_ring.split(","):
            part = entry.strip()
            if not part:
                continue
            if ":" not in part:
                raise CryptoConfigError("FIELD_ENCRYPTION_KEYRING entries must use '<key_id>:<base64>'.")
            kid, kb64 = part.split(":", 1)
            kid = kid.strip()
            if not _KEY_ID_RE.match(kid):
                raise CryptoConfigError(f"Invalid key id {kid!r} in FIELD_ENCRYPTION_KEYRING.")
            keyring[kid] = _decode_b64_key(kb64, f"FIELD_ENCRYPTION_KEYRING[{kid}]", exact_len=_AES_KEY_LEN)

    raw_active = (os.getenv("FIELD_ENCRYPTION_KEY") or "").strip()
    if raw_active:
        keyring[active_id] = _decode_b64_key(raw_active, "FIELD_ENCRYPTION_KEY", exact_len=_AES_KEY_LEN)
    elif require_encryption_key and active_id not in keyring:
        raise CryptoConfigError("FIELD_ENCRYPTION_KEY is not configured (fail-closed).")

    raw_bidx = (os.getenv("BLIND_INDEX_HMAC_KEY") or "").strip()
    bidx_key = b""
    if raw_bidx:
        bidx_key = _decode_b64_key(raw_bidx, "BLIND_INDEX_HMAC_KEY", min_len=_MIN_HMAC_KEY_LEN)
    elif require_blind_key:
        raise CryptoConfigError("BLIND_INDEX_HMAC_KEY is not configured (fail-closed).")

    # Enforce strict key separation between encryption and blind-indexing keys
    if bidx_key and any(hmac.compare_digest(bidx_key, enc_k) for enc_k in keyring.values()):
        raise CryptoConfigError(
            "BLIND_INDEX_HMAC_KEY must be strictly separate from FIELD_ENCRYPTION_KEY."
        )

    return CryptoConfig(active_key_id=active_id, keyring=keyring, blind_index_key=bidx_key)


def normalize_phone(value: str) -> str:
    """Normalize phone numbers for deterministic blind indexing (digits + leading +)."""
    stripped = (value or "").strip()
    digits = "".join(ch for ch in stripped if ch.isdigit())
    if stripped.startswith("+") and digits:
        return "+" + digits
    return digits


def blind_index_value(
    plaintext: str,
    *,
    namespace: str = "generic",
    cfg: CryptoConfig | None = None,
) -> str:
    """Compute a versioned, domain-separated HMAC-SHA256 blind index."""
    if not namespace or ":" in namespace:
        raise ValueError("Invalid blind-index namespace.")
    active_cfg = cfg or load_crypto_config(require_encryption_key=False, require_blind_key=True)
    if len(active_cfg.blind_index_key) < _MIN_HMAC_KEY_LEN:
        raise CryptoConfigError("BLIND_INDEX_HMAC_KEY is missing or too short.")
    msg = f"pr-bidx:v1:{namespace}:{plaintext}".encode("utf-8")
    digest = hmac.new(active_cfg.blind_index_key, msg, hashlib.sha256).hexdigest()
    return f"b1:{digest}"


def blind_index_phone(phone: str, *, cfg: CryptoConfig | None = None) -> str | None:
    norm = normalize_phone(phone)
    if not norm:
        return None
    return blind_index_value(norm, namespace="phone", cfg=cfg)


def encrypt_field(
    plaintext: str,
    *,
    aad: str = "",
    cfg: CryptoConfig | None = None,
) -> bytes:
    """Encrypt a sensitive UTF-8 string into versioned AES-256-GCM envelope bytes."""
    AESGCM = _require_aesgcm()
    active_cfg = cfg or load_crypto_config(require_encryption_key=True, require_blind_key=False)
    key = active_cfg.keyring.get(active_cfg.active_key_id)
    if not key or len(key) != _AES_KEY_LEN:
        raise CryptoConfigError(f"Active encryption key {active_cfg.active_key_id!r} unavailable.")
    nonce = os.urandom(_NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8") if aad else None)
    return _ENVELOPE_PREFIX + active_cfg.active_key_id.encode("ascii") + b":" + nonce + ct


def decrypt_field(
    envelope: bytes,
    *,
    aad: str = "",
    cfg: CryptoConfig | None = None,
) -> str:
    """Decrypt a versioned AES-256-GCM envelope using the matching key from the keyring."""
    AESGCM = _require_aesgcm()
    if not envelope or not envelope.startswith(_ENVELOPE_PREFIX):
        raise ValueError("Unsupported or malformed encrypted envelope.")
    rest = envelope[len(_ENVELOPE_PREFIX):]
    sep_idx = rest.find(b":")
    if sep_idx <= 0:
        raise ValueError("Malformed encrypted envelope header.")
    key_id = rest[:sep_idx].decode("ascii")
    payload = rest[sep_idx + 1:]
    if len(payload) <= _NONCE_LEN:
        raise ValueError("Truncated encrypted envelope payload.")
    nonce, ct = payload[:_NONCE_LEN], payload[_NONCE_LEN:]

    active_cfg = cfg or load_crypto_config(require_encryption_key=True, require_blind_key=False)
    key = active_cfg.keyring.get(key_id)
    if not key:
        raise CryptoConfigError(f"Decryption key id {key_id!r} is not present in configured keyring.")
    pt = AESGCM(key).decrypt(nonce, ct, aad.encode("utf-8") if aad else None)
    return pt.decode("utf-8")


def rotate_envelope(
    envelope: bytes,
    *,
    aad: str = "",
    cfg: CryptoConfig | None = None,
) -> bytes:
    """Re-encrypt an existing envelope under the active key ID without exposing plaintext."""
    active_cfg = cfg or load_crypto_config(require_encryption_key=True, require_blind_key=False)
    plaintext = decrypt_field(envelope, aad=aad, cfg=active_cfg)
    return encrypt_field(plaintext, aad=aad, cfg=active_cfg)
