from __future__ import annotations

from .colour_design_system import C, color, no_color
from .module_notes import _note_actions
from .notebook_store import normalize_tag
from .rendering import render_note, render_note_list
from .search import search_notes
from .session_autolock import autosave, require_open
from .ui_primitives import ask, confirm, hint, info, menu_choice, ok, print_header, warn

# ═══════════════════════════════════════════════════════════════
# MODULE: SEARCH
# ═══════════════════════════════════════════════════════════════


def module_search() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Search Notes")
    hint('words (AND)  "phrase"  -exclude  #tag  title:x  is:pinned is:fav')
    hint("has:attach  since:7d  until:2026-10-01  re:/regex/i")
    raw = ask("Query")
    if not raw:
        return
    hits, q = search_notes(nb, raw)
    for e in q.errors:
        warn(e)
    print()
    terms = q.highlight_terms()
    render_note_list(nb, hits, terms, show_snippet=True)
    nb.add_log(f"search: {len(hits)} hit(s)", kind="search")
    if hits:
        rid = ask("Open note ID (blank = back)")
        if rid:
            note = nb.get(rid)
            if note:
                render_note(note, terms)
                _note_actions(nb, note)

def module_tags() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Tags")
    tags = nb.all_tags()
    if not tags:
        info("No tags yet."); return
    mx = max(tags.values())
    for t, c in tags.items():
        bar = "█" * max(1, int(20 * c / mx))
        print(f"  {color('#'+t, C.MAGENTA):<{30 if not no_color() else 21}} {color(bar, C.CYAN)} {c}")
    print()
    ch = menu_choice({"1": "Rename / merge tag", "2": "Remove tag from all notes", "0": "Back"}, "Action")
    if ch == "1":
        old = normalize_tag(ask("Tag to rename"))
        new = normalize_tag(ask("New tag"))
        if old in tags and new:
            for n in nb.notes:
                if old in n["tags"]:
                    t = [new if x == old else x for x in n["tags"]]
                    nb.update_note(n, tags=list(dict.fromkeys(t)))
            ok(f"#{old} → #{new}")
    elif ch == "2":
        old = normalize_tag(ask("Tag to remove"))
        if old in tags and confirm(f"Remove #{old} from {tags[old]} note(s)?"):
            for n in nb.notes:
                if old in n["tags"]:
                    nb.update_note(n, tags=[x for x in n["tags"] if x != old])
            ok("Removed.")
    autosave(nb, quiet=True)
