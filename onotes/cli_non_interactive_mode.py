from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import argparse
import json
import os
import sys

from .identity_constants import __edition__, __version__
from .attachment_metadata import _STATUS_CLR, record_attachment, verify_all
from .colour_design_system import C, color
from .config import CONFIG, _BOOKS_DIR, safe_exc
from .crypto_container import CIPHER_NAMES
from .deps import _AES_AVAILABLE
from .errors import NotebookError
from .export import build_export, write_export
from .module_engagement_log import render_log
from .module_export import confirm_password_for_export
from .module_notes import expand_ranges
from .notebook_store import Notebook, list_notebooks, parse_tags, valid_name
from .password_input import _PW_CACHE, get_password, new_password
from .redaction import redact_preview, scan_secrets
from .rendering import render_note, render_note_list
from .search import search_notes, snippet
from .templates import TEMPLATES, render_template
from .ui_primitives import confirm, err, human_size, info, ok, print_header, table, warn

# ═══════════════════════════════════════════════════════════════
# CLI MODE
# ═══════════════════════════════════════════════════════════════


_EPILOG = """examples:
  ONotes --new op-acme --engagement "ACME ext pentest"
  ONotes --list                                  list notebooks
  ONotes --open op-acme --list                   list notes in a notebook
  ONotes --open op-acme --add --title "nmap" --tags recon,web --body-file scan.md
  echo "found admin panel" | ONotes --open op-acme --add --title "Web" --body -
  ONotes --open op-acme --add --template finding --title "SQLi in /login"
  ONotes --open op-acme --search 'sqli #web since:7d'
  ONotes --open op-acme --show 3
  ONotes --open op-acme --log "started phishing campaign"
  ONotes --open op-acme --attach evidence.pcap --note 3
  ONotes --open op-acme --verify
  ONotes --open op-acme --export md --redact -o report.md
  ONotes --open op-acme --export json -o full.json --yes   (password re-confirm)
  ONotes --open op-acme --passwd

password input:
  interactive no-echo prompt by default; --password-stdin reads the first
  line of stdin; ONOTES_PASSWORD env var for automation (less safe).

security:
  ONotes is software encryption, NOT an HSM. A compromised host while a
  notebook is unlocked defeats it. Plaintext exports are your responsibility.
"""

def _cli_open(args: argparse.Namespace) -> Notebook:
    name = args.open or CONFIG.get("default_notebook") or ""
    if not name:
        raise NotebookError("no notebook selected — use --open NAME (or set default_notebook)")
    pw = get_password(f"Password for '{name}'")
    if not pw:
        raise NotebookError("no password given")
    return Notebook.open(name, pw)

def _read_body_arg(args: argparse.Namespace) -> str:
    if args.body_file:
        if args.body_file == "-":
            return sys.stdin.read()
        p = Path(os.path.expanduser(args.body_file))
        try:
            return p.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            raise NotebookError(f"cannot read body file: {safe_exc(e)}")
    if args.body == "-":
        return sys.stdin.read()
    return args.body or ""

def _print_json(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))

def _note_summary(n: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": n["id"], "title": n["title"], "tags": n["tags"], "pinned": n["pinned"],
            "favorite": n["favorite"], "created": n["created"], "modified": n["modified"],
            "attachments": len(n["attachments"])}

def cli_main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ONotes", epilog=_EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="ONotes — encrypted operator notes & engagement log")
    g = parser.add_argument_group("notebooks")
    g.add_argument("--new", metavar="NAME", help="create a new encrypted notebook")
    g.add_argument("--open", metavar="NAME", help="notebook to operate on (name or path)")
    g.add_argument("--engagement", default="", help="engagement name for --new")
    g.add_argument("--client", default="", help="client name for --new")
    g.add_argument("--list", action="store_true", help="list notebooks, or notes when --open is given")
    g.add_argument("--info", action="store_true", help="show notebook statistics")
    g.add_argument("--passwd", action="store_true", help="change password (re-encrypt)")
    n = parser.add_argument_group("notes")
    n.add_argument("--add", action="store_true", help="add a note")
    n.add_argument("--title", help="note title for --add / --edit")
    n.add_argument("--tags", help="comma-separated tags for --add / --edit")
    n.add_argument("--body", help="note body ('-' = stdin)")
    n.add_argument("--body-file", metavar="FILE", help="read note body from FILE ('-' = stdin)")
    n.add_argument("--append", action="store_true", help="with --edit: append body instead of replacing")
    n.add_argument("--template", choices=list(TEMPLATES), help="start the note from a template")
    n.add_argument("--pin", action="store_true", help="pin the note (--add / --edit)")
    n.add_argument("--fav", action="store_true", help="favourite the note (--add / --edit)")
    n.add_argument("--show", metavar="ID", help="print a note")
    n.add_argument("--edit", metavar="ID", help="edit a note (with --title/--tags/--body)")
    n.add_argument("--delete-note", metavar="ID", help="delete a note")
    n.add_argument("--templates", action="store_true", help="list available templates")
    s = parser.add_argument_group("search")
    s.add_argument("--search", metavar="QUERY", help="full-text search (supports #tag, since:, is:pinned …)")
    s.add_argument("--tag", help="filter --search / --list by tag")
    s.add_argument("--since", help="filter by modified date (YYYY-MM-DD, 7d, today)")
    s.add_argument("--until", help="filter by modified date (inclusive day)")
    a = parser.add_argument_group("evidence & log")
    a.add_argument("--attach", metavar="FILE", help="record FILE's path + sha256 on --note ID")
    a.add_argument("--label", default="", help="label for --attach")
    a.add_argument("--note", metavar="ID", help="target note for --attach / --verify")
    a.add_argument("--verify", action="store_true", help="verify recorded attachment hashes")
    a.add_argument("--log", metavar="MSG", help="append an engagement-log entry")
    a.add_argument("--show-log", action="store_true", help="print the engagement log")
    a.add_argument("--scan", action="store_true", help="report notes containing secret-like data")
    e = parser.add_argument_group("export")
    e.add_argument("--export", metavar="FMT", choices=["md", "markdown", "txt", "json"],
                   help="export notebook (md|txt|json)")
    e.add_argument("--redact", action="store_true", help="mask secret-looking values in export")
    e.add_argument("-o", "--output", help="export output path (default ~/ONotes/exports)")
    e.add_argument("--ids", help="export only these note IDs (e.g. 1,3-5)")
    e.add_argument("--no-log", action="store_true", help="omit engagement log from export")
    e.add_argument("--force", action="store_true", help="overwrite existing output file")
    e.add_argument("-y", "--yes", action="store_true",
                   help="accept password re-confirmation from the same non-interactive source")
    m = parser.add_argument_group("misc")
    m.add_argument("--password-stdin", action="store_true", help="read password from first stdin line")
    m.add_argument("--json", action="store_true", help="machine-readable JSON output")
    m.add_argument("--version", action="version", version=f"ONotes {__version__} — {__edition__}")
    args = parser.parse_args(argv)

    if args.password_stdin:
        if args.body == "-" or args.body_file == "-":
            parser.error("--password-stdin cannot be combined with a body read from stdin")
        line = sys.stdin.readline()
        _PW_CACHE["stdin"] = line.rstrip("\r\n")

    if args.templates:
        for k, t in TEMPLATES.items():
            key = f"{k:<10}"
            print(f"  {color(key, C.CYAN)} {color(t['name'], C.WHITE)}  {color('─ ' + t['desc'], C.DIM)}")
        return 0

    # ── create ───────────────────────────────────────────────
    if args.new:
        if not valid_name(args.new) and os.sep not in args.new:
            parser.error("invalid notebook name (letters, digits, . _ - ; max 64)")
        if not _AES_AVAILABLE:
            print(color("  [*] PyCryptodome not found — using stdlib HMAC-SHA256-CTR cipher.", C.YELLOW),
                  file=sys.stderr)
        pw = new_password()
        if not pw:
            return 1
        nb = Notebook.create(args.new, pw, args.engagement, args.client)
        if args.json:
            _print_json({"created": str(nb.path), "cipher": CIPHER_NAMES[nb.cipher],
                         "iterations": nb.keys.iterations})
        else:
            ok(f"Created {nb.path}")
            info(f"Cipher {CIPHER_NAMES[nb.cipher]} · PBKDF2 × {nb.keys.iterations:,}")
            warn("Not an HSM. No password recovery.")
        if not args.open:
            args.open = args.new
        nb.lock()
        if not any((args.add, args.search, args.export, args.log, args.attach, args.list,
                    args.info, args.show, args.verify)):
            return 0

    # ── list notebooks (no --open) ───────────────────────────
    if args.list and not args.open:
        books = list_notebooks()
        if args.json:
            _print_json(books); return 0
        if not books:
            info(f"No notebooks in {_BOOKS_DIR}"); return 0
        table(["Name", "Cipher", "KDF iters", "Size", "Modified"],
              [[b["name"], b["cipher"], f"{b['iterations']:,}", human_size(b["size"]), b["modified"]]
               for b in books])
        return 0

    actions = (args.add, args.search, args.export, args.log, args.attach, args.list, args.info,
               args.show, args.edit, args.delete_note, args.verify, args.show_log, args.scan,
               args.passwd)
    if not any(actions) and not args.open:
        parser.print_help()
        return 0

    nb = _cli_open(args)
    rc = 0
    try:
        if not any(actions):
            args.info = True

        if args.passwd:
            old = get_password("Current password")
            if not nb.verify_password(old):
                err("Current password incorrect."); return 1
            if "stdin" in _PW_CACHE or os.environ.get("ONOTES_PASSWORD"):
                newpw = os.environ.get("ONOTES_NEW_PASSWORD", "")
                if len(newpw) < int(CONFIG["min_password_len"]):
                    err("Non-interactive --passwd needs ONOTES_NEW_PASSWORD "
                        f"(≥ {CONFIG['min_password_len']} chars).")
                    return 1
            else:
                newpw = new_password() or ""
                if not newpw:
                    return 1
            nb.change_password(old, newpw)
            ok("Password changed — notebook re-encrypted.")
            return 0

        if args.add:
            title, body, tags = "", "", []
            if args.template:
                title, body, tags = render_template(args.template, nb)
            extra = _read_body_arg(args)
            if extra:
                body = (body.rstrip() + "\n\n" + extra) if body else extra
            title = args.title or title
            if not title:
                err("--add needs --title (or --template)."); return 2
            tags = list(dict.fromkeys(tags + parse_tags(args.tags or "")))
            note = nb.add_note(title, body, tags, template=args.template or "",
                               pinned=args.pin, favorite=args.fav)
            if args.json:
                _print_json(_note_summary(note))
            else:
                ok(f"Added note #{note['id']}: {note['title']}")
            found = redact_preview(body)[1]
            if found:
                warn("Secret-like content detected: " + ", ".join(f"{k}×{v}" for k, v in found.items()))

        if args.edit:
            note = nb.get(args.edit)
            if not note:
                err(f"No note {args.edit}"); return 2
            body = _read_body_arg(args) if (args.body or args.body_file) else None
            if body is not None and args.append:
                body = note["body"].rstrip() + "\n\n" + body
            nb.update_note(note, title=args.title, body=body,
                           tags=parse_tags(args.tags) if args.tags is not None else None,
                           pinned=True if args.pin else None, favorite=True if args.fav else None)
            ok(f"Updated note #{note['id']}")

        if args.delete_note:
            note = nb.get(args.delete_note)
            if not note:
                err(f"No note {args.delete_note}"); return 2
            if not args.yes and sys.stdin.isatty() and not confirm(f"Delete #{note['id']} '{note['title']}'?"):
                info("Cancelled.")
            else:
                nb.delete_note(note)
                ok(f"Deleted note #{note['id']}")

        if args.log:
            nb.add_log(args.log, kind="op")
            ok("Logged.")

        if args.attach:
            note = nb.get(args.note) if args.note else None
            if not note:
                err("--attach needs --note ID of an existing note"); return 2
            rec = record_attachment(nb, note, args.attach, args.label)
            if args.json:
                _print_json(rec)
            else:
                ok(f"Recorded {rec['name']} sha256 {rec['sha256']}")

        if args.list:
            notes = nb.sorted_notes()
            if args.tag:
                want = parse_tags(args.tag)
                notes = [x for x in notes if all(t in x["tags"] for t in want)]
            if args.json:
                _print_json([_note_summary(x) for x in notes])
            else:
                render_note_list(nb, notes)

        if args.search is not None or (args.tag and not args.list) or args.since or args.until:
            hits, q = search_notes(nb, args.search or "", args.tag, args.since, args.until)
            for m_ in q.errors:
                warn(m_)
            if args.json:
                _print_json([dict(_note_summary(x), snippet=snippet(x["body"], q.highlight_terms()))
                             for x in hits])
            else:
                render_note_list(nb, hits, q.highlight_terms(), show_snippet=True)
            if not hits:
                rc = rc or 1

        if args.show:
            note = nb.get(args.show)
            if not note:
                err(f"No note {args.show}"); return 2
            if args.json:
                _print_json(note)
            else:
                render_note(note, mask_secrets=args.redact)

        if args.verify:
            note = nb.get(args.note) if args.note else None
            results = verify_all(nb, note)
            bad = 0
            for x, rec, status, detail in results:
                bad += status != "ok"
                if not args.json:
                    print(f"  {color(f'[{status.upper():^8}]', _STATUS_CLR.get(status, C.DIM))} "
                          f"#{x['id']} {rec.get('name','?')}  {color(detail, C.DIM)}")
            if args.json:
                _print_json([{"note": x["id"], "path": r.get("path"), "status": s_, "detail": d}
                             for x, r, s_, d in results])
            elif not results:
                info("No attachments recorded.")
            rc = 3 if bad else rc

        if args.scan:
            hits = scan_secrets(nb)
            if args.json:
                _print_json([{"note": x["id"], "title": x["title"], "pattern": p, "count": c}
                             for x, p, c in hits])
            elif hits:
                table(["Note", "Title", "Pattern", "Count"],
                      [[f"#{x['id']}", x["title"][:40], p, str(c)] for x, p, c in hits])
            else:
                ok("No secret-looking material found.")

        if args.show_log:
            log = nb.doc.get("log", [])
            if args.json:
                _print_json(log)
            else:
                render_log(log, 10 ** 6)

        if args.info:
            st = nb.stats()
            meta = nb.doc["meta"]
            if args.json:
                _print_json({"name": nb.name, "path": str(nb.path), **st,
                             "engagement": meta.get("engagement"), "client": meta.get("client")})
            else:
                print_header(f"Notebook — {nb.name}")
                for k, v in (("Path", str(nb.path)), ("Engagement", meta.get("engagement") or "-"),
                             ("Client", meta.get("client") or "-"), ("Notes", st["notes"]),
                             ("Tags", st["tags"]), ("Attachments", st["attachments"]),
                             ("Log entries", st["log_entries"]), ("Cipher", st["cipher"]),
                             ("KDF iters", f"{st['iterations']:,}")):
                    print(f"  {color(f'{k:<12}', C.DIM)} {v}")

        if args.export:
            fmt = "md" if args.export == "markdown" else args.export
            if not args.redact:
                if sys.stdin.isatty() and not ("stdin" in _PW_CACHE or os.environ.get("ONOTES_PASSWORD")):
                    if not confirm_password_for_export(nb):
                        return 1
                elif not args.yes:
                    err("Plaintext export needs password re-confirmation: run interactively, "
                        "or pass --yes to accept the non-interactive password source.")
                    return 1
                print(color("  [!] PLAINTEXT export — handle the output as sensitive.", C.ORANGE),
                      file=sys.stderr)
            ids = expand_ranges(args.ids, 10 ** 6) if args.ids else None
            text, counts = build_export(nb, fmt, args.redact, ids, "", not args.no_log)
            if args.output == "-":
                sys.stdout.write(text)
                nb.add_log(f"export to stdout ({fmt}, {'redacted' if args.redact else 'PLAINTEXT'})",
                           kind="export")
            else:
                p = write_export(nb, text, args.output, fmt, args.redact, args.force)
                ok(f"Exported → {p}")
                if args.redact:
                    info("Masked: " + (", ".join(f"{k}×{v}" for k, v in sorted(counts.items())) or "none"))

        if nb.dirty:
            nb.save()
        return rc
    finally:
        nb.lock()
