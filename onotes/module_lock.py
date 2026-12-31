from __future__ import annotations

from .config import CONFIG, _BACKUP_DIR, _NB_SUFFIX
from .crypto_container import CIPHER_AES_CBC, CIPHER_HMAC_CTR, CIPHER_NAMES
from .deps import _AES_AVAILABLE
from .errors import CryptoError, NotebookError
from .module_notebooks import shred_file
from .password_input import get_password, new_password
from .session_autolock import SESSION, _unlock_interactive, autosave, close_current, require_open
from .ui_primitives import ask_int, confirm, err, hint, info, ok, print_header, warn

# ═══════════════════════════════════════════════════════════════
# MODULE: LOCK / PASSWORD
# ═══════════════════════════════════════════════════════════════


def module_lock() -> None:
    nb = SESSION.nb
    print_header("Lock / Unlock")
    if not nb:
        info("No notebook open."); return
    if nb.locked:
        _unlock_interactive(nb)
        return
    if nb.dirty:
        autosave(nb)
    nb.add_log("notebook locked manually", kind="system")
    autosave(nb, quiet=True)
    nb.lock()
    ok(f"'{nb.name}' locked — keys and decrypted content dropped from this session.")
    hint("Python cannot guarantee memory wiping; close ONotes on shared hosts.")

def module_close() -> None:
    nb = SESSION.nb
    if not nb:
        info("No notebook open."); return
    name = nb.name
    close_current()
    ok(f"Closed '{name}'.")

def module_passwd() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Change Password / Re-encrypt")
    info("The notebook is re-encrypted with a fresh salt, IV and derived keys.")
    old = get_password("Current password")
    if not old or not nb.verify_password(old):
        err("Current password incorrect."); return
    new = new_password()
    if not new:
        return
    iters = ask_int("PBKDF2 iterations", int(CONFIG["kdf_iterations"]), 100000, 5000000)
    cipher = nb.cipher
    if _AES_AVAILABLE and cipher != CIPHER_AES_CBC and confirm("Upgrade cipher to AES-256-CBC?", True):
        cipher = CIPHER_AES_CBC
    elif cipher == CIPHER_AES_CBC and confirm("Switch to stdlib HMAC-CTR (portable without PyCryptodome)?", False):
        cipher = CIPHER_HMAC_CTR
    try:
        nb.change_password(old, new, iters, cipher)
        ok(f"Re-encrypted with {CIPHER_NAMES[nb.cipher]}, {iters:,} iterations.")
        warn("Older backups in ~/ONotes/backups still open with the OLD password.")
        if confirm("Delete this notebook's old backups now?", False):
            n = sum(shred_file(b) for b in _BACKUP_DIR.glob(f"{nb.name}.*{_NB_SUFFIX}"))
            ok(f"{n} backup(s) deleted.")
    except (NotebookError, CryptoError) as e:
        err(str(e))
