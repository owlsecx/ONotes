from __future__ import annotations

from typing import Callable, Dict
import sys
import time

from .identity_constants import __website__
from .banner import banner
from .colour_design_system import C, clear, color, no_color, pause, terminal_width
from .config import CONFIG, safe_exc
from .errors import CryptoError, NotebookError
from .module_attachments import module_attachments
from .module_engagement_log import module_log
from .module_export import module_export, module_scan
from .module_import import module_import
from .module_lock import module_close, module_lock, module_passwd
from .module_notebooks import module_info, module_new, module_notebooks_manage, module_open
from .module_notes import module_add, module_list, module_view
from .module_search import module_search, module_tags
from .module_settings_about import module_about, module_settings
from .module_templates import module_templates
from .notebook_store import Notebook, notebook_path
from .password_input import get_password
from .session_autolock import SESSION, autosave, check_autolock, close_current, status_line
from .ui_primitives import confirm, err, info, ok, warn

# ═══════════════════════════════════════════════════════════════
# MAIN MENU
# ═══════════════════════════════════════════════════════════════


_MENU_ITEMS = [
    ("1",  C.GREEN,   "New Notebook",        "create an encrypted notebook"),
    ("2",  C.GREEN,   "Open Notebook",       "unlock an existing notebook"),
    ("3",  C.CYAN,    "Add Note",            "title, tags, markdown-ish body"),
    ("4",  C.CYAN,    "Browse Notes",        "list, sort, filter by tag"),
    ("5",  C.CYAN,    "View / Edit Note",    "edit, pin, favourite, checklist"),
    ("6",  C.CYAN,    "Search",              "full-text, #tag, date, regex"),
    ("7",  C.MAGENTA, "Templates",           "recon, finding, IOC, creds, timeline"),
    ("8",  C.MAGENTA, "Attachments",         "record & verify SHA-256 evidence"),
    ("9",  C.MAGENTA, "Engagement Log",      "timestamped operator activity"),
    ("10", C.BLUE,    "Export",              "MD / TXT / JSON, redacted or full"),
    ("11", C.BLUE,    "Secret Scan",         "find secrets that should not be here"),
    ("12", C.BLUE,    "Tags",                "tag cloud, rename, merge"),
    ("13", C.BLUE,    "Import",              ".md / .txt / ONotes JSON"),
    ("14", C.BLUE,    "Notebook Info",       "stats, scope, engagement details"),
    ("15", C.BLUE,    "Manage Notebooks",    "rename, delete, default, backups"),
    ("L",  C.ORANGE,  "Lock / Unlock",       "drop keys from memory now"),
    ("P",  C.ORANGE,  "Change Password",     "re-encrypt with new key"),
    ("C",  C.ORANGE,  "Close Notebook",      "save, lock and close"),
    ("S",  C.YELLOW,  "Settings",            "auto-lock, KDF, redaction ..."),
    ("A",  C.YELLOW,  "About",               "version & security model"),
    ("X",  C.RED,     "Exit",                ""),
]

_DISPATCH: Dict[str, Callable[[], None]] = {
    "1":  module_new,
    "2":  module_open,
    "3":  module_add,
    "4":  module_list,
    "5":  module_view,
    "6":  module_search,
    "7":  module_templates,
    "8":  module_attachments,
    "9":  module_log,
    "10": module_export,
    "11": module_scan,
    "12": module_tags,
    "13": module_import,
    "14": module_info,
    "15": module_notebooks_manage,
    "L":  module_lock,
    "P":  module_passwd,
    "C":  module_close,
    "S":  module_settings,
    "A":  module_about,
}

def _exit_cleanly() -> None:
    nb = SESSION.nb
    if nb and not nb.locked and nb.dirty:
        info("Saving pending changes…")
        if not autosave(nb):
            if not confirm("Save FAILED — exit anyway and lose changes?", False):
                return
    close_current(save=False)
    print(color(f"\n  [✔] Goodbye! — {__website__}\n", C.GREEN))
    sys.exit(0)

def _open_default_interactive() -> None:
    name = CONFIG.get("default_notebook", "")
    if not name:
        return
    try:
        if not notebook_path(name).exists():
            return
    except NotebookError:
        return
    if confirm(f"Open default notebook '{name}'?", True):
        pw = get_password(f"Password for '{name}'")
        if not pw:
            return
        try:
            SESSION.nb = Notebook.open(name, pw)
            SESSION.nb.add_log("notebook opened", kind="system")
            ok("Unlocked.")
        except (CryptoError, NotebookError) as e:
            err(str(e)); time.sleep(1)

def main_menu() -> None:
    clear(); banner()
    warn("Software encryption only — not an HSM. Keep your host clean.")
    _open_default_interactive()
    while True:
        check_autolock()
        clear(); banner()
        print(status_line())
        print()
        for key, clr, label, desc in _MENU_ITEMS:
            desc_s = color(f"─ {desc}", C.DIM) if desc else ""
            print(f"  {color('['+key+']', clr):<{14 if no_color() else 23}}{color(f'{label:<20}', C.WHITE)} {desc_s}")
        print()
        print(color("─" * min(terminal_width(), 70), C.CYAN))
        try:
            choice = input(color("[»] Select option: ", C.YELLOW)).strip().upper()
        except EOFError:
            _exit_cleanly(); continue
        # idle time spent at the menu prompt counts toward auto-lock
        check_autolock()
        if choice == "X":
            _exit_cleanly()
            continue
        fn = _DISPATCH.get(choice)
        if fn:
            clear()
            try:
                fn()
            except KeyboardInterrupt:
                warn("Operation cancelled.")
            except EOFError:
                print()
            except (NotebookError, CryptoError) as e:
                err(str(e))
            except Exception as e:  # never crash, never dump payloads
                err(f"Unexpected error ({safe_exc(e)}). Your notebook on disk is unchanged "
                    f"unless a save was reported.")
            if SESSION.nb and not SESSION.nb.locked:
                SESSION.nb.touch()
            pause()
        else:
            err(f"Unknown option '{choice}'.")
            time.sleep(1)
