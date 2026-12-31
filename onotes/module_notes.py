from __future__ import annotations

from typing import Any, Dict, List
import re

from .attachment_metadata import record_attachment
from .colour_design_system import C, color
from .errors import NotebookError
from .notebook_store import Notebook, normalize_tag, parse_tags
from .redaction import redact_preview
from .rendering import _render_md_line, render_note, render_note_list
from .session_autolock import autosave, pick_note, require_open
from .templates import TEMPLATES, checklist_progress, render_template
from .ui_primitives import ask, confirm, err, hint, info, menu_choice, ok, print_header, read_multiline, stamp, warn, wrap_print

# ═══════════════════════════════════════════════════════════════
# MODULE: NOTES
# ═══════════════════════════════════════════════════════════════


def module_add(template_key: str = "") -> None:
    nb = require_open()
    if not nb:
        return
    print_header("New Note" + (f" — {TEMPLATES[template_key]['name']}" if template_key else ""))
    title, body, tags = ("", "", [])
    if template_key:
        title, body, tags = render_template(template_key, nb)
    title = ask("Title", title)
    if not title:
        info("Cancelled."); return
    extra = ask("Tags (comma/space separated)", " ".join(tags))
    tags = parse_tags(extra)
    if template_key:
        info("Template body loaded. Type additional lines to append, or '.' to keep as-is.")
        add = read_multiline("Append to body:")
        if add:
            body = body.rstrip() + "\n\n" + add + "\n"
    else:
        body = read_multiline("Body (markdown-ish; {{secret:...}} marks inline secrets):")
    pinned = confirm("Pin this note?", False)
    note = nb.add_note(title, body, tags, template=template_key, pinned=pinned)
    secrets_found = redact_preview(body)[1]
    if secrets_found:
        warn("Body contains secret-looking material: " +
             ", ".join(f"{k}×{v}" for k, v in secrets_found.items()))
        hint("Consider storing secrets in OVault and referencing them here.")
    if autosave(nb, quiet=True):
        ok(f"Note #{note['id']} saved (encrypted).")

def module_list() -> None:
    nb = require_open()
    if not nb:
        return
    print_header(f"Notes — {nb.name}")
    ch = menu_choice({"1": "Pinned / favourites first", "2": "By ID", "3": "By title",
                      "4": "Newest created", "5": "Filter by tag"}, "Order")
    if ch is None:
        return
    if ch == "5":
        tags = nb.all_tags()
        if not tags:
            info("No tags."); return
        wrap_print("  ".join(f"#{t}({c})" for t, c in tags.items()), clr=C.MAGENTA)
        t = normalize_tag(ask("Tag"))
        notes = [n for n in nb.sorted_notes() if t in n["tags"]]
    else:
        notes = nb.sorted_notes({"1": "pinned", "2": "id", "3": "title", "4": "created"}[ch])
    print()
    render_note_list(nb, notes)
    raw = ask("Open note ID (blank = back)")
    if raw:
        note = nb.get(raw)
        if note:
            render_note(note, mask_secrets=False)
            _note_actions(nb, note)
        else:
            err("No such note.")

def module_view() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("View / Edit Note")
    note = pick_note(nb)
    if not note:
        return
    mask = confirm("Mask secrets on screen (shoulder-surfing protection)?", False)
    render_note(note, mask_secrets=mask)
    _note_actions(nb, note)

def _note_actions(nb: Notebook, note: Dict[str, Any]) -> None:
    while True:
        nb.touch()
        ch = menu_choice({
            "1": "Edit title", "2": "Replace body", "3": "Append to body",
            "4": "Edit tags", "5": "Toggle pin", "6": "Toggle favourite",
            "7": "Tick checklist item", "8": "Record attachment",
            "9": "Duplicate note", "D": "Delete note", "0": "Done"}, "Note action")
        if ch in (None, "0"):
            break
        if ch == "1":
            t = ask("New title", note["title"])
            nb.update_note(note, title=t[:200])
        elif ch == "2":
            if confirm("Replace the entire body?", False):
                b = read_multiline("New body:")
                if b:
                    nb.update_note(note, body=b)
        elif ch == "3":
            add = read_multiline("Text to append:")
            if add:
                stamp_line = f"\n\n<!-- {stamp()} -->\n" if confirm("Prefix with timestamp?", True) else "\n\n"
                nb.update_note(note, body=note["body"].rstrip() + stamp_line + add + "\n")
        elif ch == "4":
            raw = ask("Tags (+tag adds, -tag removes, or full list)", " ".join(note["tags"]))
            parts = raw.split()
            if parts and all(p[0] in "+-" for p in parts):
                tags = list(note["tags"])
                for p in parts:
                    t = normalize_tag(p[1:])
                    if p[0] == "+" and t and t not in tags:
                        tags.append(t)
                    elif p[0] == "-" and t in tags:
                        tags.remove(t)
            else:
                tags = parse_tags(raw)
            nb.update_note(note, tags=tags)
        elif ch == "5":
            nb.update_note(note, pinned=not note["pinned"])
            ok("Pinned." if note["pinned"] else "Unpinned.")
        elif ch == "6":
            nb.update_note(note, favorite=not note["favorite"])
            ok("Favourited." if note["favorite"] else "Unfavourited.")
        elif ch == "7":
            _tick_checklist(nb, note)
        elif ch == "8":
            p = ask("File path")
            if p:
                try:
                    rec = record_attachment(nb, note, p, ask("Label (optional)"))
                    ok(f"Recorded {rec['name']}  sha256 {rec['sha256']}")
                except NotebookError as e:
                    err(str(e))
        elif ch == "9":
            dup = nb.add_note(note["title"] + " (copy)", note["body"], list(note["tags"]),
                              template=note.get("template", ""))
            ok(f"Duplicated as #{dup['id']}")
        elif ch == "D":
            if confirm(f"Delete note #{note['id']} '{note['title']}'?", False):
                nb.delete_note(note)
                autosave(nb)
                return
        autosave(nb, quiet=True)

def _tick_checklist(nb: Notebook, note: Dict[str, Any]) -> None:
    lines = note["body"].splitlines()
    idx = [i for i, ln in enumerate(lines) if re.match(r"^\s*[-*]\s*\[[ xX]\]", ln)]
    if not idx:
        info("This note has no checklist items ('- [ ] item')."); return
    for k, i in enumerate(idx, 1):
        print(f"  {color(str(k).rjust(2), C.CYAN)} {_render_md_line(lines[i])}")
    raw = ask("Item numbers to toggle (e.g. 1,3-5)")
    picks = expand_ranges(raw, len(idx))
    for k in picks:
        i = idx[k - 1]
        if re.search(r"\[[xX]\]", lines[i]):
            lines[i] = re.sub(r"\[[xX]\]", "[ ]", lines[i], count=1)
        else:
            lines[i] = re.sub(r"\[ \]", "[x]", lines[i], count=1)
    if picks:
        nb.update_note(note, body="\n".join(lines) + ("\n" if note["body"].endswith("\n") else ""))
        d, t = checklist_progress(note["body"])
        ok(f"Checklist {d}/{t}")

def expand_ranges(raw: str, hi: int) -> List[int]:
    out: List[int] = []
    for part in re.split(r"[,\s]+", raw or ""):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", part)
        try:
            if m:
                a, b = int(m.group(1)), int(m.group(2))
                rng = range(min(a, b), max(a, b) + 1)
            else:
                rng = range(int(part), int(part) + 1)
        except ValueError:
            continue
        for v in rng:
            if 1 <= v <= hi and v not in out:
                out.append(v)
    return out
