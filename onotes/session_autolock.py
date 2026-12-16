from __future__ import annotations

from typing import Any, Dict, Optional
import time

from .colour_design_system import C, color
from .config import CONFIG
from .errors import CryptoError, NotebookError
from .notebook_store import Notebook
from .password_input import get_password
from .rendering import render_note_list
from .ui_primitives import ask, confirm, err, info, ok, warn

# ═══════════════════════════════════════════════════════════════
# SESSION / AUTO-LOCK
# ═══════════════════════════════════════════════════════════════


class Session:
    """Interactive session state — at most one open notebook."""
    nb: Optional[Notebook] = None

SESSION = Session()

def _autolock_due(nb: Notebook) -> bool:
    mins = int(CONFIG.get("auto_lock_minutes", 0))
    return bool(mins) and not nb.locked and nb.idle_seconds() >= mins * 60

def check_autolock() -> None:
    nb = SESSION.nb
    if nb and _autolock_due(nb):
        if nb.dirty:
            try:
                nb.add_log("auto-lock (pending changes saved)", kind="system")
                nb.save()
            except NotebookError as e:
                err(f"Auto-save before lock failed: {e}")
                return  # do not drop unsaved data
        nb.lock()
        warn(f"Notebook '{nb.name}' auto-locked after {CONFIG['auto_lock_minutes']} min idle.")

def status_line() -> str:
    nb = SESSION.nb
    if not nb:
        return color("  No notebook open", C.DIM)
    if nb.locked:
        return color(f"  🔒 {nb.name}  (locked)", C.ORANGE)
    dirty = color("  ● unsaved", C.ORANGE) if nb.dirty else ""
    mins = int(CONFIG.get("auto_lock_minutes", 0))
    left = ""
    if mins:
        rem = max(0, mins * 60 - nb.idle_seconds())
        left = color(f"  auto-lock in {int(rem // 60)}m", C.DIM)
    return (color("  🔓 ", C.GREEN) + color(nb.name, C.WHITE + C.BOLD) +
            color(f"  {len(nb.notes)} notes", C.DIM) + dirty + left)

def require_open() -> Optional[Notebook]:
    """Return the unlocked current notebook, prompting to open/unlock."""
    nb = SESSION.nb
    if nb is None:
        warn("No notebook open.")
        if confirm("Open one now?", True):
            from .module_notebooks import module_open  # local import avoids import cycle
            module_open()
        nb = SESSION.nb
        if nb is None:
            return None
    if nb.locked:
        info(f"Notebook '{nb.name}' is locked.")
        if not _unlock_interactive(nb):
            return None
    nb.touch()
    return nb

def _unlock_interactive(nb: Notebook) -> bool:
    for attempt in range(3):
        pw = get_password(f"Password for '{nb.name}'")
        if not pw:
            return False
        try:
            nb.unlock(pw)
            ok("Unlocked.")
            return True
        except (CryptoError, NotebookError) as e:
            err(str(e))
            time.sleep(0.5 * (attempt + 1))   # slow down guessing
    return False

def autosave(nb: Notebook, quiet: bool = False) -> bool:
    if not nb.dirty:
        return True
    try:
        nb.save()
        if not quiet:
            ok("Saved (encrypted).")
        return True
    except NotebookError as e:
        err(str(e))
        return False

def close_current(save: bool = True) -> None:
    nb = SESSION.nb
    if not nb:
        return
    if save and not nb.locked and nb.dirty:
        autosave(nb)
    nb.lock()
    SESSION.nb = None

def pick_note(nb: Notebook, prompt: str = "Note ID") -> Optional[Dict[str, Any]]:
    raw = ask(prompt + " (blank = list)")
    if not raw:
        render_note_list(nb, nb.sorted_notes())
        raw = ask(prompt)
        if not raw:
            return None
    note = nb.get(raw)
    if not note:
        err(f"No note with ID {raw}.")
    return note
