from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from .colour_design_system import C, color
from .session_autolock import autosave, require_open
from .ui_primitives import ask, info, menu_choice, ok, print_header, short_time
from .value_helpers import parse_when

# ═══════════════════════════════════════════════════════════════
# MODULE: ENGAGEMENT LOG
# ═══════════════════════════════════════════════════════════════


_LOG_KIND_CLR = {"op": C.WHITE, "system": C.DIM, "note": C.CYAN, "evidence": C.GREEN,
                 "export": C.ORANGE, "search": C.DIM, "finding": C.RED, "comms": C.MAGENTA}

def render_log(entries: List[Dict[str, Any]], limit: int = 40) -> None:
    if not entries:
        info("Log is empty."); return
    for e in entries[-limit:]:
        k = str(e.get("kind", ""))
        print(f"  {color(short_time(str(e.get('ts',''))), C.DIM)}  "
              f"{color(f'{k:<8}', _LOG_KIND_CLR.get(k, C.WHITE))}  {e.get('msg','')}")
    if len(entries) > limit:
        info(f"showing last {limit} of {len(entries)}")

def module_log() -> None:
    nb = require_open()
    if not nb:
        return
    print_header("Engagement Log")
    ch = menu_choice({"1": "Add operator entry", "2": "Quick-log mode (many entries)",
                      "3": "View log (operator entries)", "4": "View full log (incl. system)",
                      "5": "Filter log by text / date", "6": "Convert log range to timeline note",
                      "0": "Back"}, "Action")
    log = nb.doc.get("log", [])
    if ch == "1":
        kind = ask("Kind (op/finding/comms/evidence)", "op").lower()
        if kind not in _LOG_KIND_CLR:
            kind = "op"
        msg = ask("Entry")
        if msg:
            nb.add_log(msg, kind=kind)
            ok("Logged.")
    elif ch == "2":
        info("Each line is logged with the current time. Blank line ends.")
        n = 0
        while True:
            try:
                ln = input(color(f"  {datetime.now().strftime('%H:%M:%S')} › ", C.CYAN)).strip()
            except EOFError:
                break
            if not ln:
                break
            nb.add_log(ln, kind="op")
            nb.touch()
            n += 1
        ok(f"{n} entr{'y' if n == 1 else 'ies'} logged.")
    elif ch == "3":
        render_log([e for e in log if e.get("kind") not in ("system", "search", "note")], 60)
    elif ch == "4":
        render_log(log, 80)
    elif ch == "5":
        text = ask("Contains (blank = any)").lower()
        since = parse_when(ask("Since (e.g. today, 2d, 2026-10-01; blank = any)"))
        sel = [e for e in log if (not text or text in str(e.get("msg", "")).lower())
               and (not since or (parse_when(str(e.get("ts", ""))) or since) >= since)]
        render_log(sel, 200)
    elif ch == "6":
        since = parse_when(ask("From (e.g. today, 8h, 2026-10-14)", "today"))
        sel = [e for e in log if e.get("kind") not in ("system", "search")
               and (not since or (parse_when(str(e.get("ts", ""))) or since) >= since)]
        if not sel:
            info("No entries in range."); return
        rows = ["| Time | Kind | Event |", "|---|---|---|"]
        for e in sel:
            dt = parse_when(str(e.get("ts", "")))
            t = dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ") if dt else e.get("ts", "")
            rows.append(f"| {t} | {e.get('kind','')} | {str(e.get('msg','')).replace('|', '/')} |")
        note = nb.add_note(f"Timeline from log — {datetime.now():%Y-%m-%d}",
                           "# Timeline (generated from engagement log, UTC)\n\n" + "\n".join(rows) + "\n",
                           ["timeline", "generated"], template="timeline")
        ok(f"Created note #{note['id']} with {len(sel)} events.")
    autosave(nb, quiet=True)
