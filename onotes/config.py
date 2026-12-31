from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import json
import os
import tempfile

from .errors import CryptoError, NotebookError
from .ui_primitives import err

# ═══════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════


_APP_DIR      = Path(os.environ.get("ONOTES_HOME") or (Path.home() / "ONotes"))
_CONFIG_FILE  = _APP_DIR / "config.json"
_BOOKS_DIR    = _APP_DIR / "notebooks"
_EXPORT_DIR   = _APP_DIR / "exports"
_BACKUP_DIR   = _APP_DIR / "backups"
_NB_SUFFIX    = ".onb"

_DEFAULT_CONFIG: Dict[str, Any] = {
    "kdf_iterations":     600000,
    "auto_lock_minutes":  10,
    "min_password_len":   10,
    "default_notebook":   "",
    "export_dir":         str(_EXPORT_DIR),
    "keep_backups":       3,
    "redact_emails":      False,
    "redact_ips":         False,
    "redact_hashes":      True,
    "custom_redact":      [],
    "preview_chars":      70,
    "prefer_aes":         True,
    "operator":           "",
}

def load_config() -> Dict[str, Any]:
    cfg = dict(_DEFAULT_CONFIG)
    try:
        if _CONFIG_FILE.exists():
            with open(_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k, v in data.items():
                    if k not in cfg:
                        continue
                    if isinstance(cfg[k], bool):
                        if isinstance(v, bool):
                            cfg[k] = v
                    elif isinstance(cfg[k], int):
                        if isinstance(v, int) and not isinstance(v, bool):
                            cfg[k] = v
                    elif isinstance(v, type(cfg[k])):
                        cfg[k] = v
    except (OSError, ValueError):
        pass
    cfg["kdf_iterations"]    = max(100000, min(int(cfg["kdf_iterations"]), 5000000))
    cfg["auto_lock_minutes"] = max(0, min(int(cfg["auto_lock_minutes"]), 1440))
    cfg["keep_backups"]      = max(0, min(int(cfg["keep_backups"]), 20))
    cfg["custom_redact"]     = [p for p in cfg["custom_redact"] if isinstance(p, str)][:50]
    return cfg

def _secure_mkdir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass

def save_config(cfg: Dict[str, Any]) -> bool:
    try:
        _secure_mkdir(_APP_DIR)
        atomic_write(_CONFIG_FILE, json.dumps(cfg, indent=2).encode("utf-8"))
        return True
    except OSError as e:
        err(f"Could not save config: {safe_exc(e)}")
        return False

def atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Write bytes atomically (temp file + fsync + rename), mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".onotes-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def safe_exc(e: BaseException) -> str:
    """Describe an exception WITHOUT echoing arbitrary payload data.
    Only the type plus well-known OS error fields are reported, so
    secrets that happen to sit in an exception's args never print."""
    if isinstance(e, OSError):
        parts = [type(e).__name__]
        if e.strerror:
            parts.append(e.strerror)
        if e.filename:
            parts.append(str(e.filename))
        return ": ".join(parts)
    if isinstance(e, (NotebookError, CryptoError)):
        return str(e)
    return type(e).__name__

CONFIG: Dict[str, Any] = load_config()
