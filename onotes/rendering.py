from __future__ import annotations

from typing import Any, Dict, List, Optional
import re

from .attachment_metadata import _STATUS_CLR
from .colour_design_system import C, color, no_color, terminal_width
from .config import CONFIG
from .notebook_store import Notebook
from .redaction import redact_text
from .search import highlight, snippet
from .templates import checklist_progress
from .ui_primitives import human_size, info, print_header, progress_bar, section, short_time, table

# ═══════════════════════════════════════════════════════════════
# RENDERING
# ═══════════════════════════════════════════════════════════════


def _flags(n: Dict[str, Any]) -> str:
    f = ""
    f += color("📌", C.ORANGE) if n["pinned"] else "  "
    f += color("★", C.YELLOW) if n["favorite"] else " "
    return f

def render_note_list(nb: Notebook, notes: List[Dict[str, Any]],
                     terms: Optional[List[str]] = None, show_snippet: bool = False) -> None:
    if not notes:
        info("No notes.")
        return
    rows = []
    for n in notes:
        tags = " ".join("#" + t for t in n["tags"][:4]) + (" …" if len(n["tags"]) > 4 else "")
        att = str(len(n["attachments"])) if n["attachments"] else ""
        done, total = checklist_progress(n["body"])
        chk = f"{done}/{total}" if total else ""
        rows.append([color(f"#{n['id']}", C.CYAN), _flags(n),
                     highlight(n["title"][:44], terms or []), color(tags, C.MAGENTA),
                     short_time(n["modified"]), chk, att])
    table(["ID", "  ", "Title", "Tags", "Modified", "☑", "📎"], rows, max_col=60)
    if show_snippet and terms is not None:
        print()
        width = int(CONFIG.get("preview_chars", 70)) + 20
        for n in notes[:20]:
            s = snippet(n["body"], terms, width)
            if s:
                print(f"    {color('#'+str(n['id']), C.CYAN)} {color('…', C.DIM)} {highlight(s, terms)}")
    print()
    info(f"{len(notes)} note(s)")

def _render_md_line(ln: str) -> str:
    """Tiny markdown-ish terminal renderer."""
    if no_color():
        return ln
    s = ln.rstrip()
    if s.startswith("# "):
        return color(s[2:], C.CYAN + C.BOLD + C.UNDER)
    if s.startswith("## "):
        return color(s[3:], C.YELLOW + C.BOLD)
    if s.startswith("### "):
        return color(s[4:], C.WHITE + C.BOLD)
    if s.startswith(">"):
        return color("▌ " + s[1:].lstrip(), C.BLUE)
    m = re.match(r"^(\s*[-*])\s*\[([ xX])\]\s*(.*)$", s)
    if m:
        box = color("☑", C.GREEN) if m.group(2).lower() == "x" else color("☐", C.ORANGE)
        return f"{m.group(1).replace('-', ' ').replace('*', ' ')}{box} {m.group(3)}"
    if re.match(r"^\s*[-*] ", s):
        s = re.sub(r"^(\s*)[-*] ", lambda mm: mm.group(1) + color("• ", C.CYAN), s)
    if s.startswith("|"):
        return color(s, C.DIM) if re.fullmatch(r"\|[\s|:-]+\|?", s) else s
    s = re.sub(r"`([^`]+)`", lambda mm: color(mm.group(1), C.GREEN), s)
    s = re.sub(r"\*\*([^*]+)\*\*", lambda mm: color(mm.group(1), C.BOLD), s)
    s = re.sub(r"\{\{\s*secret\s*:[^}]*\}\}", color("{{secret:••••}}", C.RED), s)
    return s

def render_note(n: Dict[str, Any], terms: Optional[List[str]] = None,
                mask_secrets: bool = False) -> None:
    print_header(f"#{n['id']}  {n['title']}")
    meta = [f"created {short_time(n['created'])}", f"modified {short_time(n['modified'])}"]
    if n.get("template"):
        meta.append(f"template {n['template']}")
    if n["pinned"]:
        meta.append("pinned")
    if n["favorite"]:
        meta.append("favourite")
    print(color("  " + "  ·  ".join(meta), C.DIM))
    if n["tags"]:
        print("  " + " ".join(color("#" + t, C.MAGENTA) for t in n["tags"]))
    done, total = checklist_progress(n["body"])
    if total:
        print("  " + progress_bar(done, total, 20, f"checklist {done}/{total}").strip())
    print(color("  " + "─" * min(terminal_width() - 4, 66), C.DIM))
    body = redact_text(n["body"]) if mask_secrets else n["body"]
    in_code = False
    for ln in body.splitlines() or [""]:
        if ln.strip().startswith("```"):
            in_code = not in_code
            print("  " + color(ln, C.DIM))
            continue
        out = color(ln, C.GREEN) if in_code else _render_md_line(ln)
        print("  " + highlight(out, terms or []))
    if n["attachments"]:
        section("Attachments (metadata only)")
        for i, a in enumerate(n["attachments"], 1):
            st = a.get("last_status", "")
            st_s = color(f" [{st}]", _STATUS_CLR.get(st, C.DIM)) if st else ""
            print(f"  {color(str(i)+'.', C.CYAN)} {a.get('name','?')}{st_s}"
                  + (color(f" — {a['label']}", C.DIM) if a.get("label") else ""))
            print(color(f"      sha256 {a.get('sha256','')}  {human_size(int(a.get('size',0)))}", C.DIM))
            print(color(f"      {a.get('path','')}", C.DIM))
    print()
