"""Cryptographic primitives, JWT RBAC, Shamir 3-of-5 SSS, and 200-byte offline tokens."""

import base64
import hashlib
import hmac
import os
import random
import struct
from datetime import datetime, timedelta, timezone
from typing import Iterable

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User

settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=True)

# ---------------------------------------------------------------------------
# Password Hashing & JWT RBAC
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 digest."""
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected_dk = base64.b64decode(dk_b64)
        actual_dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def create_access_token(user_id: str, role: str, email: str | None = None) -> str:
    """Mint a signed JWT access token containing subject, role, and optional email."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {"sub": user_id, "role": role, "exp": expire}
    if email:
        payload["email"] = email
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode Bearer JWT and return the active User record."""
    token = credentials.credentials.strip().strip('"').strip("'")
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user_id: str | None = payload.get("sub")
        email: str | None = payload.get("email")
        if not user_id and not email:
            raise ValueError("Missing subject")
    except (JWTError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first() if user_id else None
    if not user and email:
        user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def require_roles(*allowed_roles: str):
    """FastAPI dependency factory enforcing role-based access control."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action",
            )
        return user

    return _checker


# ---------------------------------------------------------------------------
# Key Material & AES-256-GCM
# ---------------------------------------------------------------------------

def get_master_kek() -> bytes:
    """Return 32-byte Master Key Encryption Key."""
    return bytes.fromhex(settings.MASTER_KEK_HEX)


def get_authority_ed25519_private_key() -> ed25519.Ed25519PrivateKey:
    """Return Ed25519 private signing key used for <= 200-byte offline tokens."""
    seed = bytes.fromhex(settings.AUTHORITY_ED25519_SEED_HEX)
    return ed25519.Ed25519PrivateKey.from_private_bytes(seed)


def get_authority_ed25519_public_bytes() -> bytes:
    """Return raw 32-byte Ed25519 public key pinned in offline PWAs."""
    priv = get_authority_ed25519_private_key()
    return priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def aes_gcm_encrypt(key: bytes, plaintext: bytes, aad: bytes | None = None) -> tuple[bytes, bytes]:
    """Encrypt bytes with AES-256-GCM, returning (12-byte nonce, ciphertext_with_tag)."""
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return nonce, ciphertext


def aes_gcm_decrypt(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes | None = None) -> bytes:
    """Decrypt AES-256-GCM ciphertext."""
    return AESGCM(key).decrypt(nonce, ciphertext, aad)


def sha256_hex(data: bytes) -> str:
    """Return lowercase 64-char SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Shamir's Secret Sharing over GF(256) (3-of-5 Quorum)
# ---------------------------------------------------------------------------

def _gf256_mul(a: int, b: int) -> int:
    """Multiply two elements in GF(2^8) with AES reducing polynomial 0x11b."""
    res = 0
    while b:
        if b & 1:
            res ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return res


def _gf256_pow(base: int, exp: int) -> int:
    res = 1
    while exp > 0:
        if exp & 1:
            res = _gf256_mul(res, base)
        base = _gf256_mul(base, base)
        exp >>= 1
    return res


def _gf256_inv(a: int) -> int:
    if a == 0:
        raise ZeroDivisionError("Cannot invert 0 in GF(256)")
    return _gf256_pow(a, 254)


def split_secret_shamir(secret: bytes, threshold: int = 3, total_shares: int = 5) -> list[tuple[int, bytes]]:
    """Split a secret byte string into (index, share_bytes) pairs using GF(256) Shamir SSS."""
    if not (2 <= threshold <= total_shares <= 255):
        raise ValueError("Invalid threshold or total_shares")

    shares = [bytearray(len(secret)) for _ in range(total_shares)]
    for byte_idx, secret_byte in enumerate(secret):
        coeffs = [secret_byte] + list(os.urandom(threshold - 1))
        for share_idx in range(1, total_shares + 1):
            val = 0
            x_pow = 1
            for c in coeffs:
                val ^= _gf256_mul(c, x_pow)
                x_pow = _gf256_mul(x_pow, share_idx)
            shares[share_idx - 1][byte_idx] = val

    return [(i + 1, bytes(shares[i])) for i in range(total_shares)]


def reconstruct_secret_shamir(shares: list[tuple[int, bytes]]) -> bytes:
    """Reconstruct secret from >= threshold (index, share_bytes) pairs via Lagrange interpolation."""
    if len(shares) < 2:
        raise ValueError("At least 2 shares are required")
    secret_len = len(shares[0][1])
    xs = [idx for idx, _ in shares]
    if len(set(xs)) != len(xs):
        raise ValueError("Duplicate share indices provided")

    result = bytearray(secret_len)
    for byte_idx in range(secret_len):
        accum = 0
        for i, (xi, share_i) in enumerate(shares):
            num = 1
            den = 1
            for j, (xj, _) in enumerate(shares):
                if i == j:
                    continue
                num = _gf256_mul(num, xj)
                den = _gf256_mul(den, xi ^ xj)
            lagrange_coeff = _gf256_mul(num, _gf256_inv(den))
            accum ^= _gf256_mul(share_i[byte_idx], lagrange_coeff)
        result[byte_idx] = accum
    return bytes(result)


# ---------------------------------------------------------------------------
# Trustee X25519 Share Wrapping
# ---------------------------------------------------------------------------

def generate_x25519_keypair() -> tuple[str, str]:
    """Generate (private_pem, public_pem) X25519 keypair for a Trustee."""
    priv = x25519.X25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return priv_pem, pub_pem


def encrypt_share_for_trustee(share_bytes: bytes, trustee_pub_pem: str) -> bytes:
    """Encrypt a Shamir share using ephemeral X25519 ECDH + HKDF + AES-256-GCM."""
    pub = serialization.load_pem_public_key(trustee_pub_pem.encode("utf-8"))
    if not isinstance(pub, x25519.X25519PublicKey):
        raise ValueError("Trustee public key must be X25519")
    ephemeral_priv = x25519.X25519PrivateKey.generate()
    ephemeral_pub_raw = ephemeral_priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    shared = ephemeral_priv.exchange(pub)
    aes_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"ghost-paper-share").derive(shared)
    nonce, ct = aes_gcm_encrypt(aes_key, share_bytes)
    return ephemeral_pub_raw + nonce + ct  # 32 + 12 + len(ct)


def decrypt_share_for_trustee(encrypted_blob: bytes, trustee_priv_pem: str) -> bytes:
    """Decrypt a Trustee's Shamir share using their X25519 private key."""
    priv = serialization.load_pem_private_key(trustee_priv_pem.encode("utf-8"), password=None)
    if not isinstance(priv, x25519.X25519PrivateKey):
        raise ValueError("Trustee private key must be X25519")
    ephemeral_pub = x25519.X25519PublicKey.from_public_bytes(encrypted_blob[:32])
    nonce = encrypted_blob[32:44]
    ct = encrypted_blob[44:]
    shared = priv.exchange(ephemeral_pub)
    aes_key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"ghost-paper-share").derive(shared)
    return aes_gcm_decrypt(aes_key, nonce, ct)


# ---------------------------------------------------------------------------
# <= 200-Byte Offline Authorization Payload (119 raw bytes / 164 Base64 bytes)
# ---------------------------------------------------------------------------

_OFFLINE_BODY_STRUCT = struct.Struct(">BIHII8s32s")  # 55 bytes
_OFFLINE_PREFIX = "GP1:"


def _derive_centre_mask(centre_key: bytes, nonce: bytes, exam_id: int, centre_id: int) -> bytes:
    info = struct.pack(">IH", exam_id, centre_id)
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce, info=info).derive(centre_key)


def pack_offline_token(
    exam_id: int,
    centre_id: int,
    not_before: int,
    expires_at: int,
    paper_key: bytes,
    centre_key: bytes,
) -> str:
    """Build and sign a 164-byte Base64 offline unlock payload (strictly <= 200 bytes)."""
    if len(paper_key) != 32 or len(centre_key) != 32:
        raise ValueError("paper_key and centre_key must each be 32 bytes")
    nonce = os.urandom(8)
    mask = _derive_centre_mask(centre_key, nonce, exam_id, centre_id)
    wrapped_key = bytes(a ^ b for a, b in zip(paper_key, mask))
    body = _OFFLINE_BODY_STRUCT.pack(1, exam_id, centre_id, not_before, expires_at, nonce, wrapped_key)
    signature = get_authority_ed25519_private_key().sign(body)
    raw_token = body + signature  # 55 + 64 = 119 bytes
    encoded = _OFFLINE_PREFIX + base64.b64encode(raw_token).decode("ascii")
    if len(encoded.encode("ascii")) > settings.MAX_OFFLINE_PAYLOAD_BYTES:
        raise ValueError(f"Offline payload exceeded {settings.MAX_OFFLINE_PAYLOAD_BYTES} bytes")
    return encoded


def unpack_and_verify_offline_token(
    token_str: str,
    centre_key: bytes,
    expected_centre_id: int,
    authority_pubkey_bytes: bytes | None = None,
    now_ts: int | None = None,
) -> tuple[int, bytes]:
    """Verify Ed25519 signature, centre binding, and time window; return (exam_id, paper_key)."""
    if not token_str.startswith(_OFFLINE_PREFIX):
        raise ValueError("Invalid token prefix")
    raw = base64.b64decode(token_str[len(_OFFLINE_PREFIX):])
    if len(raw) != _OFFLINE_BODY_STRUCT.size + 64:
        raise ValueError("Malformed token length")

    body, signature = raw[: _OFFLINE_BODY_STRUCT.size], raw[_OFFLINE_BODY_STRUCT.size :]
    pubkey_bytes = authority_pubkey_bytes or get_authority_ed25519_public_bytes()
    ed25519.Ed25519PublicKey.from_public_bytes(pubkey_bytes).verify(signature, body)

    version, exam_id, centre_id, not_before, expires_at, nonce, wrapped_key = _OFFLINE_BODY_STRUCT.unpack(body)
    if version != 1:
        raise ValueError("Unsupported token version")
    if centre_id != 0 and centre_id != expected_centre_id:
        raise ValueError("Token is not valid for this centre")
    ts = now_ts if now_ts is not None else int(datetime.now(timezone.utc).timestamp())
    if not (not_before <= ts <= expires_at):
        raise ValueError("Token is outside its authorized time window")

    mask = _derive_centre_mask(centre_key, nonce, exam_id, centre_id)
    paper_key = bytes(a ^ b for a, b in zip(wrapped_key, mask))
    return exam_id, paper_key


# ---------------------------------------------------------------------------
# Centre Watermarking & Merkle Tree
# ---------------------------------------------------------------------------

def compute_centre_permutation(paper_id: str, centre_id: int, num_questions: int = 90) -> dict:
    """Deterministically derive per-centre question & option permutations for leak tracing."""
    master = bytes.fromhex(settings.WATERMARK_MASTER_KEY_HEX)
    seed = hmac.new(master, f"{paper_id}:{centre_id}".encode("utf-8"), hashlib.sha256).digest()
    rng = random.Random(seed)
    question_order = list(range(num_questions))
    rng.shuffle(question_order)
    option_orders = []
    for _ in range(num_questions):
        opts = [0, 1, 2, 3]
        rng.shuffle(opts)
        option_orders.append(opts)
    return {
        "seed_hash": sha256_hex(seed),
        "question_order": question_order,
        "option_orders": option_orders,
    }


def apply_invisible_watermark(text: str, centre_id: int) -> str:
    """Embed 12-bit centre_id + 4-bit checksum using zero-width Unicode markers."""
    checksum = (centre_id ^ (centre_id >> 4) ^ (centre_id >> 8)) & 0xF
    packed = ((centre_id & 0xFFF) << 4) | checksum
    bits = f"{packed:016b}"
    zw = "".join("\u200c" if b == "1" else "\u200b" for b in bits)
    return f"{text}\u200d{zw}\u200d"


def extract_invisible_watermark(text: str) -> int | None:
    """Extract and verify centre_id from zero-width Unicode markers if present."""
    parts = text.split("\u200d")
    for idx in range(1, len(parts) - 1):
        candidate = parts[idx]
        if len(candidate) == 16 and all(ch in ("\u200b", "\u200c") for ch in candidate):
            bits = "".join("1" if ch == "\u200c" else "0" for ch in candidate)
            packed = int(bits, 2)
            centre_id = (packed >> 4) & 0xFFF
            checksum = packed & 0xF
            expected = (centre_id ^ (centre_id >> 4) ^ (centre_id >> 8)) & 0xF
            if checksum == expected and 1 <= centre_id <= settings.TOTAL_CENTRES:
                return centre_id
    return None


def compute_merkle_root(hex_digests: Iterable[str]) -> str:
    """Compute SHA-256 Merkle root from hex digests; returns empty hash if no leaves."""
    leaves = [bytes.fromhex(h) for h in hex_digests]
    if not leaves:
        return sha256_hex(b"EMPTY_MERKLE_TREE")
    layer = leaves
    while len(layer) > 1:
        next_layer = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            next_layer.append(hashlib.sha256(left + right).digest())
        layer = next_layer
    return layer[0].hex()
