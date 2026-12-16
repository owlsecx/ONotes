from __future__ import annotations

from pathlib import Path
import os
import secrets as _secrets
import time

from .attachment_metadata import _HASH_CHUNK
from .colour_design_system import C, color
from .config import CONFIG, _BACKUP_DIR, _BOOKS_DIR, _NB_SUFFIX, safe_exc, save_config
from .crypto_container import CIPHER_AES_CBC, CIPHER_NAMES
from .deps import _AES_AVAILABLE
from .errors import CryptoError, NotebookError
from .notebook_store import Notebook, list_notebooks, notebook_path
from .password_input import get_password, new_password
from .session_autolock import SESSION, autosave, close_current, require_open
from .ui_primitives import ask, confirm, err, hint, human_size, info, menu_choice, ok, print_header, read_multiline, section, short_time, table, warn, wrap_print

# ═══════════════════════════════════════════════════════════════
# MODULE: NOTEBOOKS
# ═══════════════════════════════════════════════════════════════


def module_new() -> None:
    print_header("Create Notebook")
    warn("ONotes is software encryption — not an HSM. A compromised host defeats it.")
    if not _AES_AVAILABLE:
        info("PyCryptodome not found → using stdlib HMAC-SHA256-CTR cipher (authenticated).")
        hint("pip install pycryptodome  for AES-256-CBC.")
    name = ask("Notebook name (letters, digits, . _ -)")
    if not name:
        return
    try:
        path = notebook_path(name)
    except NotebookError as e:
        err(str(e)); return
    if path.exists():
        err(f"Notebook '{name}' already exists."); return
    engagement = ask("Engagement / project name", "")
    client = ask("Client (optional)", "")
    pw = new_password()
    if not pw:
        return
    info(f"Deriving key (PBKDF2-SHA256, {CONFIG['kdf_iterations']:,} iterations)…")
    try:
        nb = Notebook.create(name, pw, engagement, client)
    except (NotebookError, CryptoError) as e:
        err(str(e)); return
    close_current()
    SESSION.nb = nb
    ok(f"Created {nb.path}")
    ok(f"Cipher: {CIPHER_NAMES[nb.cipher]}")
    hint("There is no password recovery. Losing the password loses the notebook.")
    if not CONFIG.get("default_notebook") and confirm("Make this the default notebook?", True):
        CONFIG["default_notebook"] = nb.name
        save_config(CONFIG)

def module_open() -> None:
    print_header("Open Notebook")
    books = list_notebooks()
    if books:
        rows = [[color(str(i), C.CYAN), b["name"], b["cipher"], human_size(b["size"]), b["modified"],
                 color("ok", C.GREEN) if b["ok"] else color("unreadable", C.RED)]
                for i, b in enumerate(books, 1)]
        table(["#", "Name", "Cipher", "Size", "Modified", "Header"], rows)
        print()
    else:
        info(f"No notebooks in {_BOOKS_DIR}")
    default = CONFIG.get("default_notebook", "")
    raw = ask("Number, name or path", default)
    if not raw:
        return
    if raw.isdigit() and 1 <= int(raw) <= len(books):
        raw = books[int(raw) - 1]["name"]
    for attempt in range(3):
        pw = get_password(f"Password for '{raw}'")
        if not pw:
            return
        try:
            nb = Notebook.open(raw, pw)
        except CryptoError as e:
            err(str(e)); time.sleep(0.5 * (attempt + 1)); continue
        except NotebookError as e:
            err(str(e)); return
        close_current()
        SESSION.nb = nb
        nb.add_log("notebook opened", kind="system")
        st = nb.stats()
        ok(f"Opened '{nb.name}' — {st['notes']} notes, {st['attachments']} attachments")
        info(f"Cipher: {st['cipher']}")
        if nb.cipher != CIPHER_AES_CBC and _AES_AVAILABLE:
            hint("AES is available now — change password to upgrade the cipher.")
        return
    err("Too many failed attempts.")

def module_info() -> None:
    nb = require_open()
    if not nb:
        return
    print_header(f"Notebook — {nb.name}")
    meta = nb.doc["meta"]
    st = nb.stats()
    rows = [
        ["Path", str(nb.path)], ["Engagement", meta.get("engagement") or "-"],
        ["Client", meta.get("client") or "-"], ["Operator", meta.get("operator") or "-"],
        ["Created", short_time(meta.get("created", ""))], ["Modified", short_time(meta.get("modified", ""))],
        ["Notes", str(st["notes"])], ["Pinned / fav", f"{st['pinned']} / {st['favorites']}"],
        ["Tags", str(st["tags"])], ["Attachments", str(st["attachments"])],
        ["Words", f"{st['words']:,}"], ["Log entries", str(st["log_entries"])],
        ["Cipher", st["cipher"]], ["KDF", f"PBKDF2-HMAC-SHA256 × {st['iterations']:,}"],
    ]
    for k, v in rows:
        print(f"  {color(f'{k:<14}', C.DIM)} {color(v, C.WHITE)}")
    if meta.get("scope"):
        section("Scope")
        for s in meta["scope"]:
            print(f"    {color('•', C.CYAN)} {s}")
    if meta.get("description"):
        section("Description")
        wrap_print(meta["description"])
    tags = nb.all_tags()
    if tags:
        section("Tag cloud")
        wrap_print("  ".join(f"#{t}({c})" for t, c in list(tags.items())[:40]), clr=C.MAGENTA)
    print()
    ch = menu_choice({"1": "Edit engagement / client / operator", "2": "Edit scope list",
                      "3": "Edit description", "0": "Back"}, "Action")
    if ch == "1":
        meta["engagement"] = ask("Engagement", meta.get("engagement", ""))
        meta["client"] = ask("Client", meta.get("client", ""))
        meta["operator"] = ask("Operator", meta.get("operator", ""))
        nb.dirty = True
    elif ch == "2":
        info("Current scope: " + (", ".join(meta.get("scope", [])) or "(empty)"))
        raw = ask("New scope (comma-separated; '-' to clear)", "")
        if raw == "-":
            meta["scope"] = []
        elif raw:
            meta["scope"] = [s.strip() for s in raw.split(",") if s.strip()][:200]
        nb.dirty = True
    elif ch == "3":
        meta["description"] = read_multiline("Description:", meta.get("description", ""))
        nb.dirty = True
    if nb.dirty:
        autosave(nb)

def module_notebooks_manage() -> None:
    print_header("Manage Notebooks")
    books = list_notebooks()
    if not books:
        info("No notebooks yet."); return
    rows = [[color(str(i), C.CYAN), b["name"], b["cipher"], f"{b['iterations']:,}",
             human_size(b["size"]), b["modified"]] for i, b in enumerate(books, 1)]
    table(["#", "Name", "Cipher", "KDF iters", "Size", "Modified"], rows)
    print()
    ch = menu_choice({"1": "Rename notebook", "2": "Delete notebook (secure-ish overwrite)",
                      "3": "Set default notebook", "4": "List backups", "0": "Back"}, "Action")
    if ch in (None, "0"):
        return
    raw = ask("Notebook number or name")
    if raw.isdigit() and 1 <= int(raw) <= len(books):
        raw = books[int(raw) - 1]["name"]
    try:
        path = notebook_path(raw)
    except NotebookError as e:
        err(str(e)); return
    if ch != "4" and not path.exists():
        err("Notebook not found."); return
    if ch == "1":
        new = ask("New name")
        try:
            dst = notebook_path(new)
        except NotebookError as e:
            err(str(e)); return
        if dst.exists():
            err("Target name exists."); return
        if SESSION.nb and SESSION.nb.path == path:
            close_current()
        try:
            os.replace(path, dst)
            ok(f"Renamed to {dst.name}")
        except OSError as e:
            err(safe_exc(e))
    elif ch == "2":
        warn("Deletion overwrites the file once with random bytes, then unlinks it.")
        warn("On SSDs / copy-on-write filesystems this is NOT a guaranteed wipe.")
        if ask(f"Type the notebook name '{path.stem}' to confirm") != path.stem:
            info("Cancelled."); return
        pw = get_password("Notebook password (proves ownership)")
        try:
            Notebook.open(str(path), pw).lock()
        except (CryptoError, NotebookError) as e:
            err(str(e)); return
        if SESSION.nb and SESSION.nb.path == path:
            close_current(save=False)
        if shred_file(path):
            ok("Notebook deleted.")
            if CONFIG.get("default_notebook") == path.stem:
                CONFIG["default_notebook"] = ""
                save_config(CONFIG)
            if confirm("Also delete its backups?", True):
                n = sum(shred_file(b) for b in _BACKUP_DIR.glob(f"{path.stem}.*{_NB_SUFFIX}"))
                ok(f"{n} backup(s) deleted.")
    elif ch == "3":
        CONFIG["default_notebook"] = path.stem
        if save_config(CONFIG):
            ok(f"Default notebook: {path.stem}")
    elif ch == "4":
        bks = sorted(_BACKUP_DIR.glob(f"{path.stem}.*{_NB_SUFFIX}")) if _BACKUP_DIR.is_dir() else []
        if not bks:
            info("No backups."); return
        for b in bks:
            print(f"    {color('•', C.CYAN)} {b.name}  {color(human_size(b.stat().st_size), C.DIM)}")
        hint("A backup is a full encrypted notebook — open it by path with the password it had then.")

def shred_file(path: Path) -> bool:
    try:
        size = path.stat().st_size
        with open(path, "r+b") as f:
            remaining = size
            while remaining > 0:
                n = min(remaining, _HASH_CHUNK)
                f.write(_secrets.token_bytes(n))
                remaining -= n
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        path.unlink()
        return True
    except OSError as e:
        err(f"Could not delete {path.name}: {safe_exc(e)}")
        return False
