from __future__ import annotations

from pathlib import Path
import os
import sys

from .attachment_metadata import _STATUS_CLR, record_attachment, verify_all
from .colour_design_system import C, color
from .errors import NotebookError
from .module_notes import expand_ranges
from .session_autolock import autosave, pick_note, require_open
from .ui_primitives import ask, confirm, err, human_size, info, iso_now, menu_choice, ok, print_header, progress_bar, short_time, table, warn

# ═══════════════════════════════════════════════════════════════
# MODULE: ATTACHMENTS
# ═══════════════════════════════════════════════════════════════


def module_attachments() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Attachment Metadata & Evidence Integrity")
    info("Files are never embedded — only path, size and SHA-256 are stored (encrypted).")
    ch = menu_choice({"1": "Record file on a note", "2": "Record every file in a directory",
                      "3": "List all recorded attachments", "4": "Verify all hashes",
                      "5": "Verify one note", "6": "Find by hash", "7": "Remove a record",
                      "0": "Back"}, "Action")
    if ch in (None, "0"):
        return
    if ch in ("1", "2", "5", "7"):
        note = pick_note(nb)
        if not note:
            return
    if ch == "1":
        p = ask("File path")
        if not p:
            return
        try:
            rec = record_attachment(nb, note, p, ask("Label (optional)"))
            ok(f"{rec['name']}  {human_size(rec['size'])}")
            ok(f"sha256 {rec['sha256']}")
        except NotebookError as e:
            err(str(e))
    elif ch == "2":
        d = Path(os.path.expanduser(ask("Directory"))).resolve()
        if not d.is_dir():
            err("Not a directory."); return
        recursive = confirm("Recurse into sub-directories?", False)
        files = sorted(p for p in (d.rglob("*") if recursive else d.iterdir()) if p.is_file())
        if len(files) > 500 and not confirm(f"{len(files)} files — continue?"):
            return
        added = 0
        for i, f in enumerate(files, 1):
            try:
                record_attachment(nb, note, str(f), show_progress=False)
                added += 1
            except NotebookError:
                pass
            if sys.stdout.isatty():
                print("\r" + progress_bar(i, len(files), label=f.name[:30]), end="", flush=True)
        print()
        ok(f"Recorded {added} file(s).")
    elif ch == "3":
        rows = []
        for n in nb.sorted_notes("id"):
            for a in n["attachments"]:
                st = a.get("last_status", "") or "-"
                rows.append([f"#{n['id']}", a.get("name", "?"), a.get("sha256", "")[:16] + "…",
                             human_size(int(a.get("size", 0))), short_time(a.get("recorded", "")),
                             color(st, _STATUS_CLR.get(st, C.DIM))])
        if rows:
            table(["Note", "File", "SHA-256", "Size", "Recorded", "Last check"], rows)
        else:
            info("No attachments recorded.")
    elif ch in ("4", "5"):
        results = verify_all(nb, note if ch == "5" else None)
        if not results:
            info("Nothing to verify."); return
        for n, rec, status, detail in results:
            print(f"  {color(f'[{status.upper():^8}]', _STATUS_CLR.get(status, C.DIM))} "
                  f"#{n['id']} {rec.get('name','?')}  {color(detail, C.DIM)}")
        bad = [r for r in results if r[2] != "ok"]
        print()
        (warn if bad else ok)(f"{len(results) - len(bad)}/{len(results)} intact")
    elif ch == "6":
        h = ask("SHA-256 (full or prefix ≥ 8 chars)").lower()
        if len(h) < 8:
            err("Prefix too short."); return
        found = [(n, a) for n in nb.notes for a in n["attachments"] if a.get("sha256", "").startswith(h)]
        for n, a in found:
            ok(f"#{n['id']} {n['title']} → {a.get('path')}")
        if not found:
            info("No match.")
    elif ch == "7":
        if not note["attachments"]:
            info("Note has no attachments."); return
        for i, a in enumerate(note["attachments"], 1):
            print(f"  {color(str(i), C.CYAN)}. {a.get('name')}  {color(a.get('sha256','')[:16], C.DIM)}")
        idx = expand_ranges(ask("Record number(s) to remove"), len(note["attachments"]))
        if idx and confirm(f"Remove {len(idx)} record(s)? (files on disk are untouched)"):
            note["attachments"] = [a for i, a in enumerate(note["attachments"], 1) if i not in idx]
            note["modified"] = iso_now()
            nb.add_log(f"note #{note['id']}: {len(idx)} attachment record(s) removed", kind="evidence")
    autosave(nb, quiet=True)
