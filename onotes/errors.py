from __future__ import annotations

# ═══════════════════════════════════════════════════════════════
# ERRORS
# ═══════════════════════════════════════════════════════════════


class CryptoError(Exception):
    """Raised for any container/crypto failure. Messages are generic
    on purpose and never include key material or plaintext."""


class NotebookError(Exception):
    """User-facing notebook failure (safe to print)."""
