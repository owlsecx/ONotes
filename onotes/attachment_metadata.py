from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import hashlib
import hmac
import os
import sys

from .colour_design_system import C
from .config import safe_exc
from .errors import NotebookError
from .notebook_store import Notebook
from .ui_primitives import human_size, iso_now, progress_bar

# ═══════════════════════════════════════════════════════════════
# ATTACHMENT METADATA
# ═══════════════════════════════════════════════════════════════


#   Binaries are never embedded.  ONotes records the absolute
#   path, size, mtime and SHA-256 so evidence can be verified
#   later (chain of custody).  Paths themselves are stored
#   encrypted with the rest of the notebook.

_HASH_CHUNK = 1024 * 1024
_MAX_HASH_BYTES = 64 * 1024 ** 3   # refuse to hash > 64 GB

def sha256_file(path: Path, show_progress: bool = False) -> Tuple[str, int]:
    size = path.stat().st_size
    if size > _MAX_HASH_BYTES:
        raise NotebookError("file larger than 64 GB — refusing to hash")
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(_HASH_CHUNK)
            if not chunk:
                break
            h.update(chunk)
            done += len(chunk)
            if show_progress and size > 32 * _HASH_CHUNK and sys.stdout.isatty():
                print("\r" + progress_bar(done, size, label=path.name[:30]), end="", flush=True)
    if show_progress and size > 32 * _HASH_CHUNK and sys.stdout.isatty():
        print()
    return h.hexdigest(), done

def record_attachment(nb: Notebook, note: Dict[str, Any], raw_path: str,
                      label: str = "", show_progress: bool = True) -> Dict[str, Any]:
    p = Path(os.path.expanduser(raw_path.strip().strip("'\""))).resolve()
    if not p.exists():
        raise NotebookError(f"file not found: {p}")
    if not p.is_file():
        raise NotebookError("not a regular file (directories are not supported)")
    try:
        digest, size = sha256_file(p, show_progress)
        mtime = datetime.fromtimestamp(p.stat().st_mtime).astimezone().replace(microsecond=0).isoformat()
    except OSError as e:
        raise NotebookError(f"cannot read file: {safe_exc(e)}")
    for a in note["attachments"]:
        if a.get("path") == str(p) and a.get("sha256") == digest:
            raise NotebookError("this file (same path and hash) is already recorded")
    rec = {"path": str(p), "name": p.name, "label": label.strip()[:120], "sha256": digest,
           "size": size, "mtime": mtime, "recorded": iso_now(), "last_verified": "", "last_status": ""}
    note["attachments"].append(rec)
    note["modified"] = iso_now()
    nb.dirty = True
    nb.add_log(f"note #{note['id']}: attachment recorded {p.name} sha256={digest[:16]}…", kind="evidence")
    return rec

def verify_attachment(rec: Dict[str, Any]) -> Tuple[str, str]:
    """Return (status, detail). status: ok | modified | missing | error."""
    p = Path(rec.get("path", ""))
    if not p.exists():
        return "missing", "file no longer exists at recorded path"
    if not p.is_file():
        return "error", "path is not a regular file"
    try:
        digest, size = sha256_file(p, show_progress=True)
    except (OSError, NotebookError) as e:
        return "error", safe_exc(e)
    if hmac.compare_digest(digest, str(rec.get("sha256", ""))):
        return "ok", f"sha256 matches ({human_size(size)})"
    return "modified", f"hash changed: now {digest[:16]}…, size {human_size(size)} (was {human_size(int(rec.get('size', 0)))})"

def verify_all(nb: Notebook, note_filter: Optional[Dict[str, Any]] = None) -> List[Tuple[Dict[str, Any], Dict[str, Any], str, str]]:
    results = []
    for n in ([note_filter] if note_filter else nb.notes):
        for rec in n["attachments"]:
            status, detail = verify_attachment(rec)
            rec["last_verified"] = iso_now()
            rec["last_status"] = status
            results.append((n, rec, status, detail))
    if results:
        bad = sum(1 for r in results if r[2] != "ok")
        nb.add_log(f"attachment verification: {len(results) - bad} ok, {bad} problem(s)", kind="evidence")
    return results

_STATUS_CLR = {"ok": C.GREEN, "modified": C.RED + C.BOLD, "missing": C.ORANGE, "error": C.RED}
