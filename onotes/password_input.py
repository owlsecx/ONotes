from __future__ import annotations

from typing import Dict, Optional
import getpass
import hmac
import os
import sys

from .colour_design_system import C, color
from .config import CONFIG
from .crypto_container import password_strength
from .errors import NotebookError
from .ui_primitives import confirm, err

# ═══════════════════════════════════════════════════════════════
# PASSWORD INPUT
# ═══════════════════════════════════════════════════════════════


_PW_CACHE: Dict[str, str] = {}   # only populated from --password-stdin in CLI

def get_password(prompt: str = "Notebook password", allow_env: bool = True) -> str:
    """Obtain a password: --password-stdin cache, ONOTES_PASSWORD env
    (automation; warned), else an interactive no-echo prompt."""
    if allow_env and "stdin" in _PW_CACHE:
        return _PW_CACHE["stdin"]
    if allow_env:
        env = os.environ.get("ONOTES_PASSWORD")
        if env:
            if not _PW_CACHE.get("_env_warned"):
                print(color("  [!] Using ONOTES_PASSWORD from the environment — "
                            "visible to other processes of this user.", C.ORANGE), file=sys.stderr)
                _PW_CACHE["_env_warned"] = "1"
            return env
    if not sys.stdin.isatty():
        raise NotebookError("no TTY for password prompt — use --password-stdin or ONOTES_PASSWORD")
    try:
        return getpass.getpass(color(f"  [»] {prompt}: ", C.CYAN))
    except EOFError:
        return ""

def new_password(min_len: Optional[int] = None) -> Optional[str]:
    """Ask for a new password twice with strength feedback."""
    min_len = int(min_len if min_len is not None else CONFIG["min_password_len"])
    env_or_stdin = "stdin" in _PW_CACHE or bool(os.environ.get("ONOTES_PASSWORD"))
    if env_or_stdin:
        pw = get_password()
        if len(pw) < min_len:
            err(f"Password shorter than {min_len} characters.")
            return None
        return pw
    for _ in range(3):
        pw = get_password("New password", allow_env=False)
        if len(pw) < min_len:
            err(f"Password must be at least {min_len} characters.")
            continue
        score, label = password_strength(pw)
        clr = [C.RED, C.RED, C.ORANGE, C.YELLOW, C.GREEN][score]
        print(f"  {color('[*]', C.YELLOW)} Strength: {color(label, clr)}")
        if score <= 1 and not confirm("Weak password — use it anyway?"):
            continue
        pw2 = get_password("Repeat password", allow_env=False)
        if not hmac.compare_digest(pw.encode(), pw2.encode()):
            err("Passwords do not match.")
            continue
        return pw
    err("Too many attempts.")
    return None
