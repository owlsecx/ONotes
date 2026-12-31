from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import json
import os

from .identity_constants import __version__
from .config import CONFIG, _EXPORT_DIR, _secure_mkdir, atomic_write, safe_exc
from .errors import NotebookError
from .notebook_store import Notebook
from .redaction import _compiled_rules, redact_text
from .search import search_notes
from .ui_primitives import human_size, iso_now

# ═══════════════════════════════════════════════════════════════
# EXPORT
# ═══════════════════════════════════════════════════════════════


EXPORT_FORMATS = ("md", "txt", "json")

def _select_for_export(nb: Notebook, ids: Optional[List[int]] = None,
                       query: str = "") -> List[Dict[str, Any]]:
    notes = nb.sorted_notes("id")
    if ids:
        idset = set(ids)
        notes = [n for n in notes if n["id"] in idset]
    if query:
        hits, _q = search_notes(nb, query)
        hid = {n["id"] for n in hits}
        notes = [n for n in notes if n["id"] in hid]
    return notes

def _att_lines(n: Dict[str, Any], md: bool) -> List[str]:
    lines = []
    for a in n["attachments"]:
        lab = f" — {a['label']}" if a.get("label") else ""
        if md:
            lines.append(f"- `{a.get('name','?')}`{lab}  \n  sha256 `{a.get('sha256','')}` · "
                         f"{human_size(int(a.get('size', 0)))} · `{a.get('path','')}`")
        else:
            lines.append(f"  - {a.get('name','?')}{lab}")
            lines.append(f"      sha256 {a.get('sha256','')}  {human_size(int(a.get('size', 0)))}")
            lines.append(f"      {a.get('path','')}")
    return lines

def build_export(nb: Notebook, fmt: str, redacted: bool = False,
                 ids: Optional[List[int]] = None, query: str = "",
                 include_log: bool = True) -> Tuple[str, Dict[str, int]]:
    fmt = fmt.lower().lstrip(".")
    if fmt == "markdown":
        fmt = "md"
    if fmt not in EXPORT_FORMATS:
        raise NotebookError(f"unknown export format '{fmt}' (md, txt, json)")
    notes = _select_for_export(nb, ids, query)
    meta = nb.doc["meta"]
    counts: Dict[str, int] = {}
    rules = _compiled_rules() if redacted else None
    R: Callable[[str], str] = (lambda s: redact_text(s, rules, counts)) if redacted else (lambda s: s)
    log = nb.doc.get("log", []) if include_log else []
    banner_txt = ("REDACTED EXPORT — secret-looking values masked; review before sharing."
                  if redacted else "PLAINTEXT EXPORT — contains decrypted notebook content. Handle as sensitive.")

    if fmt == "json":
        out_notes = []
        for n in notes:
            d = dict(n)
            d["title"] = R(n["title"])
            d["body"] = R(n["body"])
            d["attachments"] = [dict(a) for a in n["attachments"]]
            out_notes.append(d)
        payload = {
            "exported_by": f"ONotes {__version__}", "exported_at": iso_now(),
            "redacted": redacted, "notice": banner_txt,
            "notebook": {k: (R(v) if isinstance(v, str) else v) for k, v in meta.items()},
            "notes": out_notes,
            "log": [{"ts": e.get("ts"), "kind": e.get("kind"), "msg": R(str(e.get("msg", "")))} for e in log],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False), counts

    lines: List[str] = []
    if fmt == "md":
        lines += [f"# ONotes — {R(meta.get('name', nb.name))}", "",
                  f"> {banner_txt}", "",
                  f"- **Engagement:** {R(meta.get('engagement') or '-')}",
                  f"- **Client:** {R(meta.get('client') or '-')}",
                  f"- **Operator:** {R(meta.get('operator') or '-')}",
                  f"- **Created:** {meta.get('created', '-')}",
                  f"- **Exported:** {iso_now()} ({len(notes)} notes)", ""]
        if meta.get("scope"):
            lines += ["**Scope:**", ""] + [f"- {R(s)}" for s in meta["scope"]] + [""]
        for n in notes:
            flags = " ".join(x for x, on in (("📌", n["pinned"]), ("★", n["favorite"])) if on)
            lines += ["---", "", f"## #{n['id']} {R(n['title'])} {flags}".rstrip(), "",
                      f"*Tags:* {' '.join('`#'+t+'`' for t in n['tags']) or '-'}  ",
                      f"*Created:* {n['created']} · *Modified:* {n['modified']}", "",
                      R(n["body"]).rstrip(), ""]
            if n["attachments"]:
                lines += ["**Attachments (metadata only):**", ""] + _att_lines(n, True) + [""]
        if log:
            lines += ["---", "", "## Engagement log", "", "| Time | Kind | Entry |", "|---|---|---|"]
            for e in log:
                msg = R(str(e.get("msg", ""))).replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {e.get('ts','')} | {e.get('kind','')} | {msg} |")
            lines.append("")
    else:  # txt
        bar = "=" * 72
        lines += [bar, f" ONotes — {R(meta.get('name', nb.name))}", f" {banner_txt}", bar,
                  f" Engagement : {R(meta.get('engagement') or '-')}",
                  f" Client     : {R(meta.get('client') or '-')}",
                  f" Operator   : {R(meta.get('operator') or '-')}",
                  f" Exported   : {iso_now()}  ({len(notes)} notes)", bar, ""]
        for n in notes:
            flags = ",".join(x for x, on in (("PINNED", n["pinned"]), ("FAV", n["favorite"])) if on)
            lines += [f"[#{n['id']}] {R(n['title'])}" + (f"  ({flags})" if flags else ""),
                      f"  tags: {', '.join(n['tags']) or '-'}   modified: {n['modified']}",
                      "-" * 72, R(n["body"]).rstrip(), ""]
            if n["attachments"]:
                lines += ["  Attachments:"] + _att_lines(n, False) + [""]
            lines.append("")
        if log:
            lines += [bar, " ENGAGEMENT LOG", bar]
            for e in log:
                lines.append(f" {e.get('ts','')}  [{e.get('kind','')}]  {R(str(e.get('msg','')))}")
    return "\n".join(lines) + "\n", counts

def default_export_path(nb: Notebook, fmt: str, redacted: bool) -> Path:
    d = Path(os.path.expanduser(CONFIG.get("export_dir") or str(_EXPORT_DIR)))
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = "redacted" if redacted else "plain"
    return d / f"{nb.name}-{tag}-{ts}.{fmt}"

def write_export(nb: Notebook, text: str, out: Optional[str], fmt: str, redacted: bool,
                 overwrite: bool = False) -> Path:
    p = Path(os.path.expanduser(out)) if out else default_export_path(nb, fmt, redacted)
    if p.exists() and p.is_dir():
        p = p / default_export_path(nb, fmt, redacted).name
    if p.exists() and not overwrite:
        raise NotebookError(f"output exists: {p} (use --force to overwrite)")
    try:
        if not out:
            _secure_mkdir(p.parent)
        atomic_write(p, text.encode("utf-8"), 0o600)
    except OSError as e:
        raise NotebookError(f"could not write export: {safe_exc(e)}")
    nb.add_log(f"export written ({fmt}, {'redacted' if redacted else 'PLAINTEXT'}): {p.name}", kind="export")
    return p
