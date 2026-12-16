from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import re

from .config import CONFIG
from .notebook_store import Notebook

# ═══════════════════════════════════════════════════════════════
# REDACTION ENGINE
# ═══════════════════════════════════════════════════════════════


#   Pattern-based masking for "safe to share" exports.  This is
#   a safety net, not a guarantee: always review redacted output
#   before it leaves your hands.

_REDACT_RULES: List[Tuple[str, str, int, str]] = [
    # (name, regex, group-to-mask (0 = whole), replacement label)
    ("private-key",  r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----", 0, "PRIVATE-KEY"),
    ("inline-secret", r"\{\{\s*secret\s*:\s*([^}]*)\}\}", 0, "SECRET"),
    ("aws-access-key", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA)[0-9A-Z]{16}\b", 0, "AWS-KEY-ID"),
    ("aws-secret",   r"(?i)aws_?secret_?access_?key\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{40})", 1, "AWS-SECRET"),
    ("github-token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})\b", 0, "GITHUB-TOKEN"),
    ("slack-token",  r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b", 0, "SLACK-TOKEN"),
    ("google-key",   r"\bAIza[0-9A-Za-z_-]{35}\b", 0, "GOOGLE-API-KEY"),
    ("stripe-key",   r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{16,}\b", 0, "STRIPE-KEY"),
    ("jwt",          r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b", 0, "JWT"),
    ("bearer",       r"(?i)\b(?:authorization\s*:\s*)?bearer\s+([A-Za-z0-9._~+/=-]{16,})", 1, "BEARER"),
    ("basic-auth",   r"(?i)authorization\s*:\s*basic\s+([A-Za-z0-9+/=]{8,})", 1, "BASIC-AUTH"),
    ("url-creds",    r"\b([a-z][a-z0-9+.-]*://[^\s:/@]+:)([^\s@/]+)(@)", 2, "URL-PASSWORD"),
    ("ntlm-pair",    r"\b[0-9a-fA-F]{32}:[0-9a-fA-F]{32}\b", 0, "LM:NT-HASH"),
    ("shadow-hash",  r"\$(?:1|2[aby]?|5|6|y|argon2id?)\$[^\s:]{8,}", 0, "CRYPT-HASH"),
    ("kv-secret",    r"(?i)\b(pass(?:word|wd|phrase)?|pwd|secret|api[_-]?key|token|client[_-]?secret|"
                     r"access[_-]?key|private[_-]?key)\b(\s*[:=]\s*|\s+is\s+)(['\"]?)([^\s'\",;]{3,})", 4, "SECRET"),
    ("conn-string",  r"(?i)(?:password|pwd)=([^;\s]+)", 1, "SECRET"),
]

_OPTIONAL_RULES: Dict[str, Tuple[str, str, int, str]] = {
    "redact_hashes": ("hex-hash", r"\b(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{40}|[0-9a-fA-F]{32})\b", 0, "HASH"),
    "redact_emails": ("email", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", 0, "EMAIL"),
    "redact_ips":    ("ipv4", r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b", 0, "IP"),
}

def _compiled_rules(cfg: Optional[Dict[str, Any]] = None,
                    keep_hashes_in_attachments: bool = True) -> List[Tuple[str, "re.Pattern[str]", int, str]]:
    cfg = cfg or CONFIG
    rules = list(_REDACT_RULES)
    for key, rule in _OPTIONAL_RULES.items():
        if cfg.get(key):
            rules.append(rule)
    for i, pat in enumerate(cfg.get("custom_redact", []) or []):
        rules.append((f"custom-{i+1}", pat, 0, "CUSTOM"))
    out = []
    for name, pat, grp, label in rules:
        try:
            out.append((name, re.compile(pat), grp, label))
        except re.error:
            continue  # invalid custom rule — skipped (reported in settings)
    return out

def redact_text(text: str, rules: Optional[list] = None,
                counter: Optional[Dict[str, int]] = None) -> str:
    rules = rules if rules is not None else _compiled_rules()
    for name, rx, grp, label in rules:
        def _sub(m: "re.Match[str]", _g: int = grp, _l: str = label, _n: str = name) -> str:
            if counter is not None:
                counter[_n] = counter.get(_n, 0) + 1
            if _g == 0 or _g > (m.re.groups or 0) or m.group(_g) is None:
                return f"[REDACTED:{_l}]"
            s, e = m.span(_g)
            base = m.start(0)
            whole = m.group(0)
            return whole[:s - base] + f"[REDACTED:{_l}]" + whole[e - base:]
        text = rx.sub(_sub, text)
    return text

def redact_preview(text: str) -> Tuple[str, Dict[str, int]]:
    counts: Dict[str, int] = {}
    return redact_text(text, counter=counts), counts

def scan_secrets(nb: Notebook) -> List[Tuple[Dict[str, Any], str, int]]:
    """Report notes that contain secret-looking material."""
    rules = _compiled_rules()
    out = []
    for n in nb.notes:
        counts: Dict[str, int] = {}
        redact_text(n["title"] + "\n" + n["body"], rules, counts)
        for name, cnt in counts.items():
            out.append((n, name, cnt))
    return out
