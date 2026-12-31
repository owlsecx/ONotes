from __future__ import annotations

from .colour_design_system import C, color
from .module_notes import module_add
from .rendering import render_note
from .session_autolock import SESSION
from .templates import TEMPLATES, render_template
from .ui_primitives import ask, iso_now, print_header

# ═══════════════════════════════════════════════════════════════
# MODULE: TEMPLATES
# ═══════════════════════════════════════════════════════════════


def module_templates() -> None:
    print_header("Engagement Templates")
    keys = list(TEMPLATES)
    for i, k in enumerate(keys, 1):
        t = TEMPLATES[k]
        label = f"{t['name']:<30}"
        print(f"  {color('['+str(i)+']', C.GREEN)}  {color(label, C.WHITE)} {color('─ ' + t['desc'], C.DIM)}")
    print(f"  {color('[P]', C.BLUE)}  {color('Preview a template', C.WHITE)}")
    print(f"  {color('[0]', C.RED)}  {color('Back', C.WHITE)}")
    print()
    raw = ask("Template").upper()
    if raw == "P":
        r2 = ask("Template number")
        if r2.isdigit() and 1 <= int(r2) <= len(keys):
            title, body, tags = render_template(keys[int(r2) - 1], SESSION.nb)
            render_note({"id": 0, "title": title, "body": body, "tags": tags, "created": iso_now(),
                         "modified": iso_now(), "pinned": False, "favorite": False,
                         "template": keys[int(r2) - 1], "attachments": []})
        return
    if raw.isdigit() and 1 <= int(raw) <= len(keys):
        module_add(keys[int(raw) - 1])
