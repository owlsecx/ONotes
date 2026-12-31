from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
import hashlib
import hmac
import re
import secrets as _secrets
import struct
import zlib

from .config import CONFIG
from .deps import AES, _AES_AVAILABLE, aes_pad, aes_unpad
from .errors import CryptoError

# ═══════════════════════════════════════════════════════════════
# CRYPTO CONTAINER
# ═══════════════════════════════════════════════════════════════


#
#   On-disk layout of a notebook file (*.onb), all big-endian:
#
#     offset  size  field
#     ──────  ────  ─────────────────────────────────────────
#        0      4   MAGIC  b"ONB1"
#        4      1   format version (1)
#        5      1   cipher id  (1 = AES-256-CBC, 2 = HMAC-CTR)
#        6      1   kdf id     (1 = PBKDF2-HMAC-SHA256)
#        7      1   flags      (bit0 = payload zlib-compressed)
#        8      4   kdf iterations (uint32)
#       12     16   salt   (random per write)
#       28     16   iv / nonce (random per write)
#       44     32   HMAC-SHA256 tag
#       76      …   ciphertext
#
#   Keys:  PBKDF2-HMAC-SHA256(password, salt, iterations, 64)
#          → enc_key = first 32 bytes, mac_key = last 32 bytes.
#
#   Integrity: encrypt-then-MAC.  tag = HMAC-SHA256(mac_key,
#          header[0:12] ‖ salt ‖ iv ‖ ciphertext).  The tag is
#          verified in constant time BEFORE any decryption, so a
#          wrong password or tampered file is rejected cleanly.
#
#   Cipher 1 (preferred, needs PyCryptodome):
#          AES-256-CBC with PKCS#7 padding.
#
#   Cipher 2 (stdlib-only fallback):
#          keystream block_i = HMAC-SHA256(enc_key, iv ‖ uint64(i))
#          ciphertext = plaintext XOR keystream.  This is a PRF in
#          counter mode (same structure as CTR with HMAC as the
#          PRF).  With a fresh random 128-bit IV per write and an
#          independent MAC key it gives authenticated encryption,
#          but it is a home-grown construction — not a standard
#          AEAD and not externally audited.  Install pycryptodome
#          for AES.  Neither mode is a substitute for an HSM.
# ═══════════════════════════════════════════════════════════════

MAGIC          = b"ONB1"
FORMAT_VERSION = 1
CIPHER_AES_CBC = 1
CIPHER_HMAC_CTR = 2
KDF_PBKDF2     = 1
FLAG_ZLIB      = 0x01
_HDR_FMT       = ">4sBBBBI"
_HDR_LEN       = struct.calcsize(_HDR_FMT)        # 12
_SALT_LEN      = 16
_IV_LEN        = 16
_TAG_LEN       = 32
_MIN_LEN       = _HDR_LEN + _SALT_LEN + _IV_LEN + _TAG_LEN

CIPHER_NAMES = {
    CIPHER_AES_CBC:  "AES-256-CBC + HMAC-SHA256",
    CIPHER_HMAC_CTR: "HMAC-SHA256-CTR + HMAC-SHA256 (stdlib)",
}


def derive_keys(password: str, salt: bytes, iterations: int) -> Tuple[bytes, bytes]:
    if not isinstance(password, str) or not password:
        raise CryptoError("empty password")
    km = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=64)
    return km[:32], km[32:]

def _hmac_ctr_xor(key: bytes, iv: bytes, data: bytes) -> bytes:
    """XOR data with an HMAC-SHA256 counter-mode keystream."""
    out = bytearray(len(data))
    block = 32
    n_blocks = (len(data) + block - 1) // block
    pos = 0
    for i in range(n_blocks):
        ks = hmac.new(key, iv + struct.pack(">Q", i), hashlib.sha256).digest()
        chunk = data[pos:pos + block]
        # int XOR is far faster than a per-byte Python loop
        x = int.from_bytes(chunk, "big") ^ int.from_bytes(ks[:len(chunk)], "big")
        out[pos:pos + len(chunk)] = x.to_bytes(len(chunk), "big")
        pos += block
    return bytes(out)

def pick_cipher() -> int:
    if _AES_AVAILABLE and CONFIG.get("prefer_aes", True):
        return CIPHER_AES_CBC
    return CIPHER_HMAC_CTR

class KeyRing:
    """Holds derived keys for one notebook while it is unlocked."""
    __slots__ = ("salt", "iterations", "enc_key", "mac_key")

    def __init__(self, password: str, salt: Optional[bytes] = None,
                 iterations: Optional[int] = None) -> None:
        self.salt       = salt or _secrets.token_bytes(_SALT_LEN)
        self.iterations = int(iterations or CONFIG["kdf_iterations"])
        self.enc_key, self.mac_key = derive_keys(password, self.salt, self.iterations)

    def wipe(self) -> None:
        # Best effort only — Python bytes are immutable and may be copied.
        self.enc_key = b"\x00" * 32
        self.mac_key = b"\x00" * 32

    def matches(self, password: str) -> bool:
        try:
            e, m = derive_keys(password, self.salt, self.iterations)
        except CryptoError:
            return False
        return hmac.compare_digest(e + m, self.enc_key + self.mac_key)

def seal(plaintext: bytes, keys: KeyRing, cipher: Optional[int] = None) -> bytes:
    cipher = cipher or pick_cipher()
    if cipher == CIPHER_AES_CBC and not _AES_AVAILABLE:
        cipher = CIPHER_HMAC_CTR
    flags = 0
    body = zlib.compress(plaintext, 9)
    if len(body) < len(plaintext):
        flags |= FLAG_ZLIB
    else:
        body = plaintext
    iv = _secrets.token_bytes(_IV_LEN)
    if cipher == CIPHER_AES_CBC:
        ct = AES.new(keys.enc_key, AES.MODE_CBC, iv).encrypt(aes_pad(body, 16))
    else:
        ct = _hmac_ctr_xor(keys.enc_key, iv, body)
    hdr = struct.pack(_HDR_FMT, MAGIC, FORMAT_VERSION, cipher, KDF_PBKDF2, flags, keys.iterations)
    tag = hmac.new(keys.mac_key, hdr + keys.salt + iv + ct, hashlib.sha256).digest()
    return hdr + keys.salt + iv + tag + ct

def parse_container(blob: bytes) -> Dict[str, Any]:
    if len(blob) < _MIN_LEN:
        raise CryptoError("file too short to be an ONotes notebook")
    magic, ver, cipher, kdf, flags, iters = struct.unpack(_HDR_FMT, blob[:_HDR_LEN])
    if magic != MAGIC:
        raise CryptoError("not an ONotes notebook (bad magic)")
    if ver != FORMAT_VERSION:
        raise CryptoError(f"unsupported format version {ver}")
    if cipher not in CIPHER_NAMES:
        raise CryptoError(f"unknown cipher id {cipher}")
    if kdf != KDF_PBKDF2:
        raise CryptoError(f"unknown kdf id {kdf}")
    if not 1000 <= iters <= 50_000_000:
        raise CryptoError("implausible KDF iteration count")
    p = _HDR_LEN
    salt = blob[p:p + _SALT_LEN]; p += _SALT_LEN
    iv   = blob[p:p + _IV_LEN];   p += _IV_LEN
    tag  = blob[p:p + _TAG_LEN];  p += _TAG_LEN
    return {"header": blob[:_HDR_LEN], "version": ver, "cipher": cipher, "kdf": kdf,
            "flags": flags, "iterations": iters, "salt": salt, "iv": iv,
            "tag": tag, "ciphertext": blob[p:]}

def open_container(blob: bytes, password: str) -> Tuple[bytes, KeyRing, int]:
    """Verify + decrypt. Returns (plaintext, keyring, cipher id)."""
    c = parse_container(blob)
    if c["cipher"] == CIPHER_AES_CBC and not _AES_AVAILABLE:
        raise CryptoError("notebook uses AES but PyCryptodome is not installed "
                          "(pip install pycryptodome)")
    keys = KeyRing(password, c["salt"], c["iterations"])
    expect = hmac.new(keys.mac_key, c["header"] + c["salt"] + c["iv"] + c["ciphertext"],
                      hashlib.sha256).digest()
    if not hmac.compare_digest(expect, c["tag"]):
        keys.wipe()
        raise CryptoError("authentication failed — wrong password or tampered file")
    try:
        if c["cipher"] == CIPHER_AES_CBC:
            body = aes_unpad(AES.new(keys.enc_key, AES.MODE_CBC, c["iv"]).decrypt(c["ciphertext"]), 16)
        else:
            body = _hmac_ctr_xor(keys.enc_key, c["iv"], c["ciphertext"])
        if c["flags"] & FLAG_ZLIB:
            body = zlib.decompress(body)
    except Exception:
        keys.wipe()
        raise CryptoError("decryption failed after successful MAC — corrupt payload")
    return body, keys, c["cipher"]

def password_strength(pw: str) -> Tuple[int, str]:
    """Rough 0–4 score and label. Purely advisory."""
    if not pw:
        return 0, "empty"
    classes = sum(bool(re.search(p, pw)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    pool = {1: 26, 2: 52, 3: 62, 4: 94}.get(classes, 26)
    import math as _m
    bits = len(pw) * _m.log2(pool)
    if re.fullmatch(r"(.)\1+", pw) or pw.lower() in ("password", "passw0rd", "letmein", "changeme"):
        bits = min(bits, 10)
    if bits < 40:   return 1, f"weak (~{bits:.0f} bits)"
    if bits < 60:   return 2, f"fair (~{bits:.0f} bits)"
    if bits < 80:   return 3, f"good (~{bits:.0f} bits)"
    return 4, f"strong (~{bits:.0f} bits)"
