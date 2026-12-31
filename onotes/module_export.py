from __future__ import annotations

from pathlib import Path
from typing import List, Optional
import os

from .colour_design_system import C, color
from .errors import NotebookError
from .export import build_export, default_export_path, write_export
from .module_notes import expand_ranges
from .notebook_store import Notebook
from .password_input import get_password
from .redaction import scan_secrets
from .rendering import render_note
from .session_autolock import autosave, require_open
from .ui_primitives import ask, confirm, err, hint, human_size, info, menu_choice, ok, print_header, table, warn

# ═══════════════════════════════════════════════════════════════
# MODULE: EXPORT & SECRET SCAN
# ═══════════════════════════════════════════════════════════════


def confirm_password_for_export(nb: Notebook) -> bool:
    warn("Plaintext export writes DECRYPTED content to disk.")
    pw = get_password("Re-enter notebook password to confirm")
    if not pw or not nb.verify_password(pw):
        err("Password confirmation failed — export aborted.")
        nb.add_log("plaintext export refused (password confirm failed)", kind="system")
        return False
    return True

def module_export() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Export Notebook")
    ch = menu_choice({"1": "Markdown (.md)", "2": "Plain text (.txt)", "3": "JSON (.json)"}, "Format")
    if ch is None:
        return
    fmt = {"1": "md", "2": "txt", "3": "json"}[ch]
    mode = menu_choice({"1": "Redacted — mask secret-looking values (shareable)",
                        "2": "Full plaintext — requires password confirmation"}, "Mode")
    if mode is None:
        return
    redacted = mode == "1"
    scope = menu_choice({"1": "All notes", "2": "Selected IDs", "3": "Notes matching a search"}, "Scope")
    ids: Optional[List[int]] = None
    query = ""
    if scope == "2":
        ids = expand_ranges(ask("Note IDs (e.g. 1,4-7)"), 10 ** 6)
    elif scope == "3":
        query = ask("Search query")
    include_log = confirm("Include engagement log?", True)
    if not redacted and not confirm_password_for_export(nb):
        return
    try:
        text, counts = build_export(nb, fmt, redacted, ids, query, include_log)
    except NotebookError as e:
        err(str(e)); return
    if redacted:
        if counts:
            info("Masked: " + ", ".join(f"{k}×{v}" for k, v in sorted(counts.items())))
        else:
            info("No secret patterns matched — review the output anyway.")
    default = str(default_export_path(nb, fmt, redacted))
    out = ask("Output path", default)
    try:
        p = write_export(nb, text, out, fmt, redacted,
                         overwrite=Path(os.path.expanduser(out)).exists() and confirm("Overwrite existing file?"))
        ok(f"Wrote {p}  ({human_size(p.stat().st_size)}, mode 0600)")
        if not redacted:
            warn("Plaintext on disk — delete it when done (it is not covered by ONotes encryption).")
    except NotebookError as e:
        err(str(e))
    autosave(nb, quiet=True)

def module_scan() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Secret Exposure Scan")
    info("Finds notes containing values that redacted export would mask.")
    hits = scan_secrets(nb)
    if not hits:
        ok("No secret-looking material found."); return
    rows = [[f"#{n['id']}", n["title"][:40], color(rule, C.ORANGE), str(cnt)] for n, rule, cnt in hits]
    table(["Note", "Title", "Pattern", "Count"], rows)
    print()
    warn(f"{len({n['id'] for n, _, _ in hits})} note(s) hold secret-like data.")
    hint("Move real credentials to OVault and keep only a reference here.")
    hint("Wrap unavoidable inline secrets as {{secret:value}} so they are always masked.")
    raw = ask("Preview a note redacted (ID, blank = back)")
    if raw:
        note = nb.get(raw)
        if note:
            render_note(note, mask_secrets=True)
