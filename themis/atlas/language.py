"""Language rules for everything ATLAS writes.

A data break raises the probability that a real case goes unalerted. It never
proves one was missed, because the synthetic labels are planted and a real
bank does not know its misses. So these phrases are refused in agent text.
"""
from __future__ import annotations

import re

FORBIDDEN = [
    (r"\bconfirmed miss", "say 'raised miss probability', not a confirmed miss"),
    (r"\b(was|were|is|are) missed\b", "a break raises miss probability; it does not prove a miss"),
    (r"\bmissed (alert|case|customer)s?\b", "say 'alert lost on the feed', not a missed case"),
    (r"\bdefinitely\b|\bcertainly\b|\bguarantee", "no certainty words"),
    (r"\b(is|are|has been|have been) approved\b|\bfinal decision\b|\bsigned off\b",
     "an agent proposes; only a named person approves"),
    (r"\bno risk\b|\brisk[- ]free\b", "no 'no risk' claims"),
    (r"\b(" + "Indian " + "Overseas" + r"\b|" + "I" + "OB" + r")\b", "synthetic project: no real bank names"),
]
_RX = [(re.compile(p, re.IGNORECASE), why) for p, why in FORBIDDEN]


def check(text: str) -> list[str]:
    return [f"language: '{m.group(0)}' ({why})" for rx, why in _RX for m in [rx.search(text or "")] if m]


SEVERITY_WORDS = {
    "Critical": "high probability that genuine cases go unalerted while the break lasts",
    "High": "raised probability that a genuine case goes unalerted",
    "Medium": "alert volumes shift, with no planted case lost in this test",
    "Low": "no alert change in this test",
}
