from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
import re

# ═══════════════════════════════════════════════════════════════
# VALUE HELPERS (when-parsing)
# ═══════════════════════════════════════════════════════════════


def parse_when(s: str) -> Optional[datetime]:
    """Parse ISO timestamps or friendly dates: YYYY-MM-DD, 'today',
    'yesterday', '7d', '12h', '30m'. Returns aware datetime or None."""
    s = (s or "").strip()
    if not s:
        return None
    now = datetime.now().astimezone()
    low = s.lower()
    if low == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if low == "yesterday":
        return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    m = re.fullmatch(r"(\d+)\s*([dhmw])", low)
    if m:
        n, u = int(m.group(1)), m.group(2)
        delta = {"d": timedelta(days=n), "h": timedelta(hours=n),
                 "m": timedelta(minutes=n), "w": timedelta(weeks=n)}[u]
        return now - delta
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(s, "%Y-%m-%d %H:%M")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt
