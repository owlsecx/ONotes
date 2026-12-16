# ═══════════════════════════════════════════════════════════════
# OPTIONAL THIRD-PARTY  (PyCryptodome — graceful fallback)
# ═══════════════════════════════════════════════════════════════
from __future__ import annotations

try:
    from Crypto.Cipher import AES  # PyCryptodome (optional)
    from Crypto.Util.Padding import pad as aes_pad, unpad as aes_unpad
    _AES_AVAILABLE = True
except Exception:  # ImportError or a broken install
    AES = None  # type: ignore[assignment]
    aes_pad = aes_unpad = None  # type: ignore[assignment]
    _AES_AVAILABLE = False
