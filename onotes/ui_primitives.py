from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional
import textwrap

from .colour_design_system import C, _strip_ansi, color, terminal_width
from .value_helpers import parse_when

# ═══════════════════════════════════════════════════════════════
# UI PRIMITIVES
# ═══════════════════════════════════════════════════════════════


def print_header(title: str) -> None:
    w = min(terminal_width(), 70)
    print()
    print(color("─" * w, C.CYAN))
    print(color(f"  ◈  {title}", C.BOLD + C.CYAN))
    print(color("─" * w, C.CYAN))

def section(title: str) -> None:
    print()
    print(color(f"  ┌─ {title}", C.YELLOW + C.BOLD))

def ok(msg: str)   -> None: print(f"  {color('[✔]', C.GREEN)} {color(msg, C.WHITE)}")
def err(msg: str)  -> None: print(f"  {color('[✘]', C.RED + C.BOLD)} {color(msg, C.WHITE)}")
def warn(msg: str) -> None: print(f"  {color('[!]', C.ORANGE)} {color(msg, C.ORANGE)}")
def info(msg: str) -> None: print(f"  {color('[*]', C.YELLOW)} {color(msg, C.DIM)}")
def hint(msg: str) -> None: print(f"  {color('[→]', C.BLUE)} {color(msg, C.DIM)}")

def stamp(utc: bool = False) -> str:
    dt = datetime.now(timezone.utc) if utc else datetime.now()
    return dt.strftime("%Y-%m-%d %H:%M:%S")

def iso_now() -> str:
    """Timezone-aware local ISO timestamp (seconds precision)."""
    return datetime.now().astimezone().replace(microsecond=0).isoformat()

def progress_bar(current: int, total: int, width: int = 30, label: str = "") -> str:
    pct    = current / max(total, 1)
    filled = int(width * pct)
    bar = "█" * filled + "░" * (width - filled)
    return f"  {color(bar, C.CYAN)} {int(pct*100):3d}%  {color(label, C.DIM)}"

def _pad(s: str, width: int) -> str:
    """Left-justify a possibly-coloured string to a visible width."""
    vis = len(_strip_ansi(s))
    return s + " " * max(0, width - vis)

def table(headers: List[str], rows: List[List[str]], max_col: int = 48) -> None:
    """Render an ANSI-aware table with per-column widths."""
    cells = [[str(c) if len(_strip_ansi(str(c))) <= max_col
              else _strip_ansi(str(c))[:max_col - 1] + "…" for c in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in cells:
        for i, c in enumerate(r):
            if i < len(widths):
                widths[i] = max(widths[i], len(_strip_ansi(c)))
    line = "  " + "  ".join(_pad(color(h, C.BOLD), widths[i]) for i, h in enumerate(headers))
    print(line)
    print(color("  " + "─" * min(sum(widths) + 2 * (len(widths) - 1), terminal_width() - 4), C.DIM))
    for r in cells:
        print("  " + "  ".join(_pad(c, widths[i]) for i, c in enumerate(r) if i < len(widths)))

def wrap_print(text: str, indent: int = 6, clr: str = C.DIM) -> None:
    width = max(40, min(terminal_width(), 100) - indent - 2)
    for ln in textwrap.wrap(text, width=width) or [""]:
        print(" " * indent + color(ln, clr))

def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        v = input(color(f"  [»] {prompt}{suffix}: ", C.CYAN)).strip()
    except EOFError:
        v = ""
    return v or default

def ask_int(prompt: str, default: int, lo: int, hi: int) -> int:
    raw = ask(prompt, str(default))
    try:
        v = int(raw)
    except ValueError:
        warn(f"Not a number — keeping {default}.")
        return default
    if not lo <= v <= hi:
        warn(f"Out of range {lo}–{hi} — keeping {default}.")
        return default
    return v

def confirm(prompt: str, default: bool = False) -> bool:
    d = "Y/n" if default else "y/N"
    try:
        v = input(color(f"  [»] {prompt} [{d}]: ", C.YELLOW)).strip().lower()
    except EOFError:
        v = ""
    if not v:
        return default
    return v in ("y", "yes")

def menu_choice(options: Dict[str, str], prompt: str = "Choose") -> Optional[str]:
    """Display a numbered menu and return the key chosen."""
    for k, v in options.items():
        print(f"  {color('['+k+']', C.GREEN)}  {color(v, C.WHITE)}")
    print()
    try:
        ch = input(color(f"  [»] {prompt}: ", C.CYAN)).strip().upper()
    except EOFError:
        return None
    if ch not in options:
        err("Invalid choice."); return None
    return ch

def read_multiline(prompt: str, initial: str = "") -> str:
    """Read a multi-line body. A single '.' on a line ends input;
    ':cancel' aborts (returns the initial text unchanged)."""
    info(prompt)
    hint("Finish with a single '.' on its own line — ':cancel' to abort.")
    if initial:
        hint("Existing text is kept unless you type something new.")
    lines: List[str] = []
    while True:
        try:
            ln = input(color("   │ ", C.DIM))
        except EOFError:
            break
        if ln.strip() == ".":
            break
        if ln.strip() == ":cancel":
            return initial
        lines.append(ln)
    text = "\n".join(lines)
    return text if text.strip() else initial

def human_size(n: int) -> str:
    f = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if f < 1024 or unit == "TB":
            return f"{f:.0f} {unit}" if unit == "B" else f"{f:.1f} {unit}"
        f /= 1024
    return f"{n} B"

def short_time(iso: str) -> str:
    """Render an ISO timestamp as 'YYYY-MM-DD HH:MM' for tables."""
    dt = parse_when(iso)
    return dt.strftime("%Y-%m-%d %H:%M") if dt else (iso or "-")[:16]
