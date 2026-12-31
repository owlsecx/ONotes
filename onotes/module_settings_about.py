from __future__ import annotations

from pathlib import Path
import os
import re
import sys

from .identity_constants import __author__, __edition__, __version__, __website__
from .colour_design_system import C, color
from .config import CONFIG, _APP_DIR, _CONFIG_FILE, _DEFAULT_CONFIG, _secure_mkdir, safe_exc, save_config
from .crypto_container import CIPHER_NAMES, pick_cipher
from .deps import _AES_AVAILABLE
from .notebook_store import valid_name
from .ui_primitives import ask, ask_int, confirm, err, info, ok, print_header, read_multiline, section, warn, wrap_print

# ═══════════════════════════════════════════════════════════════
# MODULE: SETTINGS & ABOUT
# ═══════════════════════════════════════════════════════════════


def module_settings() -> None:
    while True:
        print_header("Settings")
        info(f"File: {_CONFIG_FILE}")
        keys = list(_DEFAULT_CONFIG)
        for i, k in enumerate(keys, 1):
            v = CONFIG[k]
            vs = ", ".join(v) if isinstance(v, list) else str(v)
            print(f"  {color(f'[{i:>2}]', C.GREEN)} {color(f'{k:<20}', C.WHITE)} {color(vs or '-', C.CYAN)}")
        print(f"  {color('[ R]', C.YELLOW)} {color('Reset to defaults', C.WHITE)}")
        print(f"  {color('[ 0]', C.RED)} {color('Back', C.WHITE)}")
        raw = ask("Setting").upper()
        if raw in ("", "0"):
            return
        if raw == "R":
            if confirm("Reset all settings?"):
                CONFIG.clear(); CONFIG.update(_DEFAULT_CONFIG); save_config(CONFIG); ok("Reset.")
            continue
        if not raw.isdigit() or not 1 <= int(raw) <= len(keys):
            err("Invalid choice."); continue
        k = keys[int(raw) - 1]
        cur = CONFIG[k]
        if isinstance(cur, bool):
            CONFIG[k] = not cur
            ok(f"{k} = {CONFIG[k]}")
        elif isinstance(cur, int):
            lim = {"kdf_iterations": (100000, 5000000), "auto_lock_minutes": (0, 1440),
                   "min_password_len": (6, 128), "keep_backups": (0, 20),
                   "preview_chars": (20, 300)}.get(k, (0, 10 ** 9))
            CONFIG[k] = ask_int(f"{k} ({lim[0]}–{lim[1]})", cur, *lim)
        elif isinstance(cur, list):
            info("Custom regexes (one per line). Current rules are replaced.")
            lines = read_multiline("Patterns:", "\n".join(cur)).splitlines()
            good = []
            for ln in lines:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    re.compile(ln); good.append(ln)
                except re.error:
                    warn(f"invalid regex skipped: {ln[:40]}")
            CONFIG[k] = good
        else:
            v = ask(k, cur)
            if k == "export_dir" and v:
                try:
                    _secure_mkdir(Path(os.path.expanduser(v)))
                    v = str(Path(os.path.expanduser(v)).resolve())
                except OSError as e:
                    err(safe_exc(e)); continue
            if k == "default_notebook" and v and not valid_name(v):
                err("Invalid notebook name."); continue
            CONFIG[k] = v
        if save_config(CONFIG):
            ok("Saved.")

def module_about() -> None:
    print_header("About ONotes")
    rows = [("Version", f"{__version__} — {__edition__}"), ("Author", __author__),
            ("Website", __website__), ("Python", sys.version.split()[0]),
            ("Data dir", str(_APP_DIR)),
            ("AES backend", "PyCryptodome ✔" if _AES_AVAILABLE else "not installed → stdlib HMAC-CTR"),
            ("Default cipher", CIPHER_NAMES[pick_cipher()]),
            ("KDF", f"PBKDF2-HMAC-SHA256 × {CONFIG['kdf_iterations']:,}")]
    for k, v in rows:
        print(f"  {color(f'{k:<15}', C.DIM)} {color(v, C.WHITE)}")
    section("Container format")
    for ln in ("MAGIC 'ONB1' | ver | cipher | kdf | flags | iterations",
               "salt(16) | iv(16) | HMAC-SHA256 tag(32) | ciphertext",
               "Encrypt-then-MAC; tag checked in constant time before decrypting.",
               "Fresh salt + IV on every save. Payload zlib-compressed JSON."):
        print(color(f"    {ln}", C.CYAN))
    section("Threat model")
    for ln in ("Protects notes at rest (stolen disk, backups, synced folders).",
               "Does NOT protect against malware/root on the host while unlocked.",
               "This is NOT a hardware security module. Keys live in RAM while open.",
               "The stdlib HMAC-CTR mode is sound by construction but not audited —",
               "install pycryptodome to use AES-256-CBC.",
               "No password recovery. Redaction is a safety net, not a guarantee."):
        wrap_print(ln, clr=C.ORANGE)
    section("Scope")
    wrap_print("ONotes is an operator notebook & engagement log. Use OVault for "
               "credentials and OCipher/OCrypt for general-purpose encryption.")
    print()
