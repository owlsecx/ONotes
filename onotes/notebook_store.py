from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import getpass
import json
import os
import re
import shutil
import time

from .identity_constants import __version__
from .config import CONFIG, _BACKUP_DIR, _BOOKS_DIR, _NB_SUFFIX, _secure_mkdir, atomic_write, safe_exc
from .crypto_container import CIPHER_AES_CBC, CIPHER_NAMES, KeyRing, _MIN_LEN, open_container, parse_container, pick_cipher, seal
from .errors import CryptoError, NotebookError
from .ui_primitives import iso_now
from .value_helpers import parse_when

# ═══════════════════════════════════════════════════════════════
# NOTEBOOK STORE
# ═══════════════════════════════════════════════════════════════


_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SCHEMA_VERSION = 1

def valid_name(name: str) -> bool:
    return bool(_NAME_RE.match(name or "")) and not name.endswith(_NB_SUFFIX)

def notebook_path(name_or_path: str) -> Path:
    """Resolve a notebook name (in ~/ONotes/notebooks) or explicit path."""
    s = (name_or_path or "").strip()
    if not s:
        raise NotebookError("no notebook given")
    if os.sep in s or s.endswith(_NB_SUFFIX) or s.startswith("~"):
        p = Path(os.path.expanduser(s))
        return p if p.suffix == _NB_SUFFIX else p.with_suffix(_NB_SUFFIX)
    if not valid_name(s):
        raise NotebookError("invalid notebook name (letters, digits, . _ - ; max 64)")
    return _BOOKS_DIR / f"{s}{_NB_SUFFIX}"

def list_notebooks() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    try:
        if not _BOOKS_DIR.is_dir():
            return out
        for p in sorted(_BOOKS_DIR.glob(f"*{_NB_SUFFIX}")):
            row: Dict[str, Any] = {"name": p.stem, "path": str(p), "size": 0,
                                   "modified": "", "cipher": "?", "iterations": 0, "ok": False}
            try:
                st = p.stat()
                row["size"] = st.st_size
                row["modified"] = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                with open(p, "rb") as f:
                    head = f.read(_MIN_LEN)
                c = parse_container(head + b"")
                row["cipher"] = "AES" if c["cipher"] == CIPHER_AES_CBC else "HMAC-CTR"
                row["iterations"] = c["iterations"]
                row["ok"] = True
            except (OSError, CryptoError):
                pass
            out.append(row)
    except OSError:
        pass
    return out

def current_operator() -> str:
    if CONFIG.get("operator"):
        return str(CONFIG["operator"])
    try:
        return getpass.getuser()
    except Exception:
        return ""

def _empty_document(name: str, engagement: str = "", client: str = "") -> Dict[str, Any]:
    now = iso_now()
    return {
        "schema": SCHEMA_VERSION,
        "meta": {
            "name": name, "engagement": engagement, "client": client,
            "operator": current_operator(),
            "created": now, "modified": now, "tool": f"ONotes {__version__}",
            "next_id": 1, "scope": [], "description": "",
        },
        "notes": [],
        "log": [],
    }

def _validate_document(doc: Any) -> Dict[str, Any]:
    """Shape-check a decrypted document and fill missing fields so
    older/hand-edited notebooks never crash the UI."""
    if not isinstance(doc, dict):
        raise NotebookError("decrypted payload is not a notebook document")
    doc.setdefault("schema", SCHEMA_VERSION)
    meta = doc.setdefault("meta", {})
    if not isinstance(meta, dict):
        meta = doc["meta"] = {}
    for k, v in (("name", ""), ("engagement", ""), ("client", ""), ("operator", ""),
                 ("created", iso_now()), ("modified", iso_now()), ("next_id", 1),
                 ("scope", []), ("description", "")):
        meta.setdefault(k, v)
    notes = doc.get("notes")
    if not isinstance(notes, list):
        notes = doc["notes"] = []
    clean: List[Dict[str, Any]] = []
    max_id = 0
    for n in notes:
        if not isinstance(n, dict):
            continue
        try:
            n["id"] = int(n.get("id", 0))
        except (TypeError, ValueError):
            n["id"] = 0
        n["title"] = str(n.get("title", "") or "(untitled)")
        n["body"]  = str(n.get("body", ""))
        tags = n.get("tags", [])
        n["tags"]  = [normalize_tag(t) for t in tags if isinstance(t, str) and normalize_tag(t)] \
            if isinstance(tags, list) else []
        n.setdefault("created", iso_now())
        n.setdefault("modified", n["created"])
        n["pinned"]   = bool(n.get("pinned", False))
        n["favorite"] = bool(n.get("favorite", False))
        n.setdefault("template", "")
        atts = n.get("attachments", [])
        n["attachments"] = [a for a in atts if isinstance(a, dict)] if isinstance(atts, list) else []
        clean.append(n)
        max_id = max(max_id, n["id"])
    # repair duplicate / zero ids
    seen = set()
    for n in clean:
        if n["id"] <= 0 or n["id"] in seen:
            max_id += 1
            n["id"] = max_id
        seen.add(n["id"])
    doc["notes"] = clean
    try:
        meta["next_id"] = max(int(meta.get("next_id", 1)), max_id + 1)
    except (TypeError, ValueError):
        meta["next_id"] = max_id + 1
    if not isinstance(doc.get("log"), list):
        doc["log"] = []
    return doc

def normalize_tag(t: str) -> str:
    t = (t or "").strip().lower().lstrip("#")
    t = re.sub(r"\s+", "-", t)
    return re.sub(r"[^a-z0-9._:/-]", "", t)[:40]

def parse_tags(raw: str) -> List[str]:
    out: List[str] = []
    for part in re.split(r"[,\s]+", raw or ""):
        t = normalize_tag(part)
        if t and t not in out:
            out.append(t)
    return out

class Notebook:
    """An unlocked notebook: decrypted document + keys + file path."""

    def __init__(self, path: Path, doc: Dict[str, Any], keys: KeyRing, cipher: int) -> None:
        self.path     = path
        self.doc      = doc
        self.keys     = keys
        self.cipher   = cipher
        self.dirty    = False
        self.locked   = False
        self.touched  = time.monotonic()

    # ── lifecycle ────────────────────────────────────────────
    @classmethod
    def create(cls, name_or_path: str, password: str, engagement: str = "",
               client: str = "", overwrite: bool = False) -> "Notebook":
        path = notebook_path(name_or_path)
        if path.exists() and not overwrite:
            raise NotebookError(f"notebook already exists: {path}")
        _secure_mkdir(path.parent)
        doc = _empty_document(path.stem, engagement, client)
        nb = cls(path, doc, KeyRing(password), pick_cipher())
        nb.add_log("notebook created", kind="system")
        nb.save()
        return nb

    @classmethod
    def open(cls, name_or_path: str, password: str) -> "Notebook":
        path = notebook_path(name_or_path)
        if not path.is_file():
            raise NotebookError(f"notebook not found: {path}")
        try:
            blob = path.read_bytes()
        except OSError as e:
            raise NotebookError(f"cannot read notebook: {safe_exc(e)}")
        plain, keys, cipher = open_container(blob, password)
        try:
            doc = json.loads(plain.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            keys.wipe()
            raise NotebookError("notebook payload is not valid JSON")
        nb = cls(path, _validate_document(doc), keys, cipher)
        return nb

    @property
    def name(self) -> str:
        return self.path.stem

    def touch(self) -> None:
        self.touched = time.monotonic()

    def idle_seconds(self) -> float:
        return time.monotonic() - self.touched

    def _backup(self) -> None:
        keep = int(CONFIG.get("keep_backups", 3))
        if keep <= 0 or not self.path.exists():
            return
        try:
            _secure_mkdir(_BACKUP_DIR)
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            dst = _BACKUP_DIR / f"{self.name}.{ts}{_NB_SUFFIX}"
            shutil.copy2(self.path, dst)
            os.chmod(dst, 0o600)
            olds = sorted(_BACKUP_DIR.glob(f"{self.name}.*{_NB_SUFFIX}"))
            for old in olds[:-keep]:
                try:
                    old.unlink()
                except OSError:
                    pass
        except OSError:
            pass  # backups are best-effort; the main write still happens

    def save(self, backup: bool = True) -> None:
        if self.locked:
            raise NotebookError("notebook is locked")
        self.doc["meta"]["modified"] = iso_now()
        plain = json.dumps(self.doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        blob = seal(plain, self.keys, self.cipher)
        if backup:
            self._backup()
        try:
            atomic_write(self.path, blob)
        except OSError as e:
            raise NotebookError(f"could not write notebook: {safe_exc(e)}")
        self.dirty = False

    def lock(self) -> None:
        """Drop decrypted content and keys from this object."""
        if self.locked:
            return
        self.keys.wipe()
        self.doc = {"meta": {"name": self.name}, "notes": [], "log": []}
        self.locked = True

    def unlock(self, password: str) -> None:
        fresh = Notebook.open(str(self.path), password)
        self.doc, self.keys, self.cipher = fresh.doc, fresh.keys, fresh.cipher
        self.locked = False
        self.dirty = False
        self.touch()

    def change_password(self, old: str, new: str, iterations: Optional[int] = None,
                        cipher: Optional[int] = None) -> None:
        if not self.keys.matches(old):
            raise NotebookError("current password is incorrect")
        self.keys.wipe()
        self.keys = KeyRing(new, None, iterations or CONFIG["kdf_iterations"])
        if cipher:
            self.cipher = cipher
        self.add_log("password changed / notebook re-encrypted", kind="system")
        self.save()

    def verify_password(self, password: str) -> bool:
        return self.keys.matches(password)

    # ── notes ────────────────────────────────────────────────
    @property
    def notes(self) -> List[Dict[str, Any]]:
        return self.doc.get("notes", [])

    def get(self, note_id: Any) -> Optional[Dict[str, Any]]:
        try:
            nid = int(str(note_id).lstrip("#"))
        except (TypeError, ValueError):
            return None
        for n in self.notes:
            if n["id"] == nid:
                return n
        return None

    def add_note(self, title: str, body: str = "", tags: Optional[List[str]] = None,
                 template: str = "", pinned: bool = False, favorite: bool = False) -> Dict[str, Any]:
        meta = self.doc["meta"]
        nid = int(meta.get("next_id", 1))
        meta["next_id"] = nid + 1
        now = iso_now()
        note = {"id": nid, "title": (title or "").strip()[:200] or "(untitled)",
                "body": body or "", "tags": list(dict.fromkeys(tags or [])),
                "created": now, "modified": now, "pinned": pinned, "favorite": favorite,
                "template": template, "attachments": []}
        self.notes.append(note)
        self.dirty = True
        self.add_log(f"note #{nid} created: {note['title'][:60]}", kind="note")
        return note

    def update_note(self, note: Dict[str, Any], **fields: Any) -> None:
        changed = []
        for k in ("title", "body", "tags", "pinned", "favorite"):
            if k in fields and fields[k] is not None and fields[k] != note.get(k):
                note[k] = fields[k]
                changed.append(k)
        if changed:
            note["modified"] = iso_now()
            self.dirty = True
            self.add_log(f"note #{note['id']} updated ({', '.join(changed)})", kind="note")

    def delete_note(self, note: Dict[str, Any]) -> None:
        self.doc["notes"] = [n for n in self.notes if n["id"] != note["id"]]
        self.dirty = True
        self.add_log(f"note #{note['id']} deleted: {note['title'][:60]}", kind="note")

    def all_tags(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for n in self.notes:
            for t in n["tags"]:
                counts[t] = counts.get(t, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    def sorted_notes(self, order: str = "pinned") -> List[Dict[str, Any]]:
        ns = list(self.notes)
        if order == "id":
            return sorted(ns, key=lambda n: n["id"])
        if order == "title":
            return sorted(ns, key=lambda n: n["title"].lower())
        if order == "created":
            return sorted(ns, key=lambda n: n["created"], reverse=True)
        # default: pinned first, then favourites, then most recently modified
        return sorted(ns, key=lambda n: (not n["pinned"], not n["favorite"],
                                         _neg_time(n["modified"])))

    # ── engagement log ───────────────────────────────────────
    def add_log(self, message: str, kind: str = "op") -> Dict[str, Any]:
        entry = {"ts": iso_now(), "kind": kind, "msg": str(message)[:2000]}
        self.doc.setdefault("log", []).append(entry)
        if len(self.doc["log"]) > 20000:
            self.doc["log"] = self.doc["log"][-20000:]
        self.dirty = True
        return entry

    def stats(self) -> Dict[str, Any]:
        ns = self.notes
        return {
            "notes": len(ns),
            "pinned": sum(n["pinned"] for n in ns),
            "favorites": sum(n["favorite"] for n in ns),
            "tags": len(self.all_tags()),
            "attachments": sum(len(n["attachments"]) for n in ns),
            "log_entries": len(self.doc.get("log", [])),
            "words": sum(len(n["body"].split()) for n in ns),
            "cipher": CIPHER_NAMES.get(self.cipher, "?"),
            "iterations": self.keys.iterations,
        }

def _neg_time(iso: str) -> float:
    dt = parse_when(iso)
    return -(dt.timestamp() if dt else 0.0)


