from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import re

from .notebook_store import Notebook, current_operator
from .ui_primitives import stamp

# ═══════════════════════════════════════════════════════════════
# TEMPLATES
# ═══════════════════════════════════════════════════════════════


def _tpl_ctx(nb: Optional[Notebook]) -> Dict[str, str]:
    meta = nb.doc["meta"] if nb and not nb.locked else {}
    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M"),
        "now": stamp(),
        "utc": stamp(utc=True) + " UTC",
        "operator": meta.get("operator") or current_operator(),
        "engagement": meta.get("engagement", "") or "<engagement>",
        "client": meta.get("client", "") or "<client>",
    }

TEMPLATES: Dict[str, Dict[str, Any]] = {
    "recon": {
        "name": "Recon Log",
        "desc": "passive/active recon session with targets, tools and observations",
        "title": "Recon — {date}",
        "tags": ["recon", "log"],
        "body": """# Recon Log — {engagement}
Operator: {operator}    Started: {now}   ({utc})

## Scope reminder
- In scope   :
- Out of scope:
- Rules of engagement / testing window:

## Targets
| Host / range | Source | Notes |
|--------------|--------|-------|
|              |        |       |

## Passive
- [ ] DNS / subdomain enumeration
- [ ] Certificate transparency
- [ ] Public code / paste search
- [ ] Employee / OSINT footprint

## Active
- [ ] Port / service discovery
- [ ] Service fingerprinting
- [ ] Web content discovery

## Commands run
```
{time}  $
```

## Observations
-

## Follow-ups
-
""",
    },
    "finding": {
        "name": "Finding Write-up",
        "desc": "vulnerability finding: severity, impact, repro, remediation",
        "title": "Finding — <short title>",
        "tags": ["finding"],
        "body": """# Finding: <short descriptive title>
ID: F-XXX     Severity: <Critical|High|Medium|Low|Info>     CVSS: <vector>
Status: <open|confirmed|remediated|risk-accepted>
Discovered: {now} by {operator}
Affected asset(s):

## Summary
<one paragraph, business language>

## Technical details
<root cause>

## Steps to reproduce
1.
2.
3.

## Evidence
- Screenshot / request-response refs (see attachments)

## Impact
<confidentiality / integrity / availability>

## Remediation
- Short term:
- Long term:

## References
- CWE-
- OWASP
""",
    },
    "ioc": {
        "name": "IOC Sheet",
        "desc": "indicators of compromise: hashes, IPs, domains, paths, mutexes",
        "title": "IOCs — {date}",
        "tags": ["ioc", "blue-team"],
        "body": """# Indicators of Compromise — {engagement}
Compiled: {now} by {operator}   TLP: <CLEAR|GREEN|AMBER|RED>

## File hashes (SHA-256)
| SHA-256 | File name | First seen | Verdict |
|---------|-----------|------------|---------|
|         |           |            |         |

## Network
| Type (ip/domain/url) | Value | Port/proto | Context |
|----------------------|-------|------------|---------|
|                      |       |            |         |

## Host artefacts
- Paths       :
- Registry    :
- Services    :
- Scheduled tasks :
- Mutexes / named pipes :

## Detection ideas
- Sigma / YARA / EDR query:

## Sharing
- Shared with:          on:
""",
    },
    "creds": {
        "name": "Credentials-Handled Checklist",
        "desc": "chain-of-custody for any credentials touched (store values in OVault, not here)",
        "title": "Credentials handled — {date}",
        "tags": ["creds", "checklist", "compliance"],
        "body": """# Credentials-Handled Checklist — {engagement}
Operator: {operator}   Date: {date}

> Record THAT a credential was handled and where it now lives.
> Do NOT paste the secret itself — store it in your vault and
> reference it here by ID.  Redacted exports will mask anything
> that looks like a secret, but prevention beats masking.

| # | Account / identity | Type (pwd/hash/key/token) | Source | Vault ref | Used for | Rotated? |
|---|--------------------|---------------------------|--------|-----------|----------|----------|
| 1 |                    |                           |        |           |          |          |

## Handling checklist
- [ ] Credential captured within authorised scope
- [ ] Client point-of-contact informed (if required by RoE)
- [ ] Stored only in approved encrypted storage
- [ ] Not reused outside the engagement
- [ ] Not present in screenshots / reports unredacted
- [ ] Rotation / reset requested at end of engagement
- [ ] Local copies securely deleted at close-out

Close-out confirmed by:            on:
""",
    },
    "timeline": {
        "name": "Engagement Timeline",
        "desc": "chronological attack / incident timeline with UTC stamps",
        "title": "Timeline — {engagement}",
        "tags": ["timeline"],
        "body": """# Timeline — {engagement}   Client: {client}
All times UTC unless noted.  Operator: {operator}

| Time (UTC) | Source host | Target | Action / event | Result | Ref |
|------------|-------------|--------|----------------|--------|-----|
| {utc} |             |        | Engagement start |        |     |

## Key milestones
- Initial access :
- Privilege escalation :
- Lateral movement :
- Objective reached :
- Detection by blue team :

## Notes
-
""",
    },
    "daily": {
        "name": "Daily Operator Log",
        "desc": "end-of-day summary: done, blocked, next",
        "title": "Daily log — {date}",
        "tags": ["daily", "log"],
        "body": """# Daily log — {date}   ({engagement})
Operator: {operator}

## Done
-

## Blocked / risks
-

## Next
-

## Hours: 
""",
    },
}

def render_template(key: str, nb: Optional[Notebook]) -> Tuple[str, str, List[str]]:
    tpl = TEMPLATES[key]
    ctx = _tpl_ctx(nb)
    def fill(s: str) -> str:
        # str.format would choke on literal braces in markdown; substitute names only
        return re.sub(r"\{(\w+)\}", lambda m: ctx.get(m.group(1), m.group(0)), s)
    return fill(tpl["title"]), fill(tpl["body"]), list(tpl["tags"])

def checklist_progress(body: str) -> Tuple[int, int]:
    done = len(re.findall(r"^\s*[-*]\s*\[[xX]\]", body, re.M))
    todo = len(re.findall(r"^\s*[-*]\s*\[ \]", body, re.M))
    return done, done + todo
