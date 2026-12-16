from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import os
import re

from .config import safe_exc
from .errors import NotebookError
from .module_notebooks import shred_file
from .notebook_store import Notebook, parse_tags
from .session_autolock import autosave, require_open
from .ui_primitives import ask, confirm, err, info, ok, print_header

# ═══════════════════════════════════════════════════════════════
# MODULE: IMPORT
# ═══════════════════════════════════════════════════════════════


def import_text_file(nb: Notebook, path: str, tags: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Import a .md/.txt file as one note, or an ONotes JSON export
    as many notes. Returns the created notes."""
    p = Path(os.path.expanduser(path))
    if not p.is_file():
        raise NotebookError(f"file not found: {p}")
    if p.stat().st_size > 20 * 1024 * 1024:
        raise NotebookError("file larger than 20 MB — refusing to import")
    try:
        raw = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise NotebookError(f"cannot read file: {safe_exc(e)}")
    created: List[Dict[str, Any]] = []
    if p.suffix.lower() == ".json":
        try:
            data = json.loads(raw)
        except ValueError:
            raise NotebookError("invalid JSON")
        items = data.get("notes") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise NotebookError("JSON has no 'notes' list")
        for it in items:
            if not isinstance(it, dict):
                continue
            n = nb.add_note(str(it.get("title", "(imported)")), str(it.get("body", "")),
                            parse_tags(" ".join(it.get("tags", []) if isinstance(it.get("tags"), list) else []))
                            + (tags or []), template=str(it.get("template", "")),
                            pinned=bool(it.get("pinned")), favorite=bool(it.get("favorite")))
            created.append(n)
    else:
        m = re.search(r"^#\s+(.+)$", raw, re.M)
        title = m.group(1).strip() if m else p.stem
        created.append(nb.add_note(title, raw, (tags or []) + ["imported"]))
    nb.add_log(f"imported {len(created)} note(s) from {p.name}", kind="note")
    return created

def module_import() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Import Notes")
    info(".md / .txt → one note   ·   ONotes JSON export → all its notes")
    path = ask("File path")
    if not path:
        return
    tags = parse_tags(ask("Extra tags (optional)"))
    try:
        created = import_text_file(nb, path, tags)
        ok(f"Imported {len(created)} note(s).")
        if confirm("Securely delete the plaintext source file?", False):
            if shred_file(Path(os.path.expanduser(path))):
                ok("Source deleted.")
    except NotebookError as e:
        err(str(e))
    autosave(nb, quiet=True)
