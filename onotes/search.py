from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
import re

from .colour_design_system import C, no_color
from .notebook_store import Notebook, _neg_time, normalize_tag, parse_tags
from .value_helpers import parse_when

# ═══════════════════════════════════════════════════════════════
# SEARCH
# ═══════════════════════════════════════════════════════════════


class Query:
    """Parsed search query.

    Syntax:  word word          all words must appear (AND)
             "exact phrase"     phrase match
             -word              exclude notes containing word
             tag:web  #web      require tag
             title:foo          match in title only
             is:pinned is:fav   flag filters
             has:attach         notes with attachment records
             since:7d until:2026-10-01   date filters (modified)
             re:/regex/         regular expression on title+body
    """

    def __init__(self, raw: str = "") -> None:
        self.raw      = raw or ""
        self.terms:   List[str] = []
        self.phrases: List[str] = []
        self.exclude: List[str] = []
        self.tags:    List[str] = []
        self.title:   List[str] = []
        self.flags:   List[str] = []
        self.since:   Optional[datetime] = None
        self.until:   Optional[datetime] = None
        self.regex:   Optional["re.Pattern[str]"] = None
        self.errors:  List[str] = []
        self._parse()

    def _parse(self) -> None:
        tokens = re.findall(r'"[^"]*"|re:/(?:\\/|[^/])*/[i]?|\S+', self.raw)
        for tok in tokens:
            low = tok.lower()
            if tok.startswith('"') and tok.endswith('"') and len(tok) >= 2:
                if tok[1:-1].strip():
                    self.phrases.append(tok[1:-1].lower())
            elif low.startswith("re:/"):
                body = tok[4:]
                flags = re.IGNORECASE
                if body.endswith("/i"):
                    body = body[:-2]
                elif body.endswith("/"):
                    body = body[:-1]
                try:
                    self.regex = re.compile(body.replace("\\/", "/"), flags)
                except re.error:
                    self.errors.append("invalid regular expression")
            elif low.startswith("tag:") or (tok.startswith("#") and len(tok) > 1):
                t = normalize_tag(tok[4:] if low.startswith("tag:") else tok[1:])
                if t:
                    self.tags.append(t)
            elif low.startswith("title:"):
                if tok[6:]:
                    self.title.append(tok[6:].lower())
            elif low.startswith("is:") or low.startswith("has:"):
                self.flags.append(low)
            elif low.startswith("since:") or low.startswith("after:"):
                self.since = parse_when(tok.split(":", 1)[1])
                if self.since is None:
                    self.errors.append(f"bad date in {tok}")
            elif low.startswith("until:") or low.startswith("before:"):
                self.until = parse_when(tok.split(":", 1)[1])
                if self.until is None:
                    self.errors.append(f"bad date in {tok}")
                elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", tok.split(":", 1)[1]):
                    self.until = self.until + timedelta(days=1)  # inclusive day
            elif tok.startswith("-") and len(tok) > 1:
                self.exclude.append(low[1:])
            else:
                self.terms.append(low)

    def empty(self) -> bool:
        return not any((self.terms, self.phrases, self.exclude, self.tags, self.title,
                        self.flags, self.since, self.until, self.regex))

    def match(self, note: Dict[str, Any]) -> bool:
        hay = (note["title"] + "\n" + note["body"] + "\n" + " ".join(note["tags"]) + "\n" +
               " ".join(a.get("path", "") + " " + a.get("sha256", "") for a in note["attachments"])).lower()
        if any(t not in hay for t in self.terms):
            return False
        if any(p not in hay for p in self.phrases):
            return False
        if any(x in hay for x in self.exclude):
            return False
        if any(t not in note["tags"] for t in self.tags):
            return False
        tl = note["title"].lower()
        if any(t not in tl for t in self.title):
            return False
        for f in self.flags:
            if f in ("is:pinned", "is:pin") and not note["pinned"]:
                return False
            if f in ("is:fav", "is:favorite", "is:favourite", "is:star") and not note["favorite"]:
                return False
            if f in ("has:attach", "has:attachment", "has:file") and not note["attachments"]:
                return False
            if f.startswith("is:template") and not note.get("template"):
                return False
        if self.since or self.until:
            dt = parse_when(note["modified"])
            if dt is None:
                return False
            if self.since and dt < self.since:
                return False
            if self.until and dt >= self.until:
                return False
        if self.regex and not self.regex.search(note["title"] + "\n" + note["body"]):
            return False
        return True

    def score(self, note: Dict[str, Any]) -> float:
        """Simple relevance: title hits weigh more than body hits."""
        tl, bl = note["title"].lower(), note["body"].lower()
        s = 0.0
        for t in self.terms + self.phrases:
            s += 5 * tl.count(t) + bl.count(t)
        s += 3 * len(self.tags)
        if note["pinned"]:
            s += 0.5
        return s

    def highlight_terms(self) -> List[str]:
        return [t for t in self.terms + self.phrases + self.title if t]

def search_notes(nb: Notebook, raw: str, tag: Optional[str] = None,
                 since: Optional[str] = None, until: Optional[str] = None) -> Tuple[List[Dict[str, Any]], Query]:
    q = Query(raw)
    if tag:
        q.tags.extend(parse_tags(tag))
    if since:
        q.since = parse_when(since)
        if q.since is None:
            q.errors.append("bad --since date")
    if until:
        q.until = parse_when(until)
        if q.until is None:
            q.errors.append("bad --until date")
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", until.strip()):
            q.until += timedelta(days=1)
    hits = [n for n in nb.notes if q.match(n)]
    if q.terms or q.phrases:
        hits.sort(key=lambda n: (-q.score(n), _neg_time(n["modified"])))
    else:
        hits.sort(key=lambda n: (not n["pinned"], _neg_time(n["modified"])))
    return hits, q

def snippet(text: str, terms: List[str], width: int = 90) -> str:
    """Return a one-line context window around the first term hit."""
    flat = re.sub(r"\s+", " ", text or "").strip()
    if not flat:
        return ""
    low = flat.lower()
    pos = -1
    for t in terms:
        pos = low.find(t)
        if pos >= 0:
            break
    if pos < 0:
        return flat[:width] + ("…" if len(flat) > width else "")
    start = max(0, pos - width // 3)
    end = min(len(flat), start + width)
    out = ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")
    return out

def highlight(text: str, terms: List[str]) -> str:
    if no_color() or not terms:
        return text
    for t in sorted(set(terms), key=len, reverse=True):
        text = re.sub(re.escape(t), lambda m: C.YELLOW + C.BOLD + m.group(0) + C.RESET,
                      text, flags=re.IGNORECASE)
    return text
