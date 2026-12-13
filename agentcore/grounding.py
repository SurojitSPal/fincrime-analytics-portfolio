"""Grounding check: every number an agent writes must come from a tool result.

Two checks:
  * structured claims: each {"value", "source"} pair must match a number found
    in the named evidence item;
  * free text: every *figure* in narrative text must appear somewhere in the
    evidence. A figure is a percentage, a decimal, a money amount or any
    number of 100 or more. Small whole numbers (counts such as "14 signals")
    are not checked. Legal references (Article 6(3), Annex III, point 5(b)),
    dates and framework ids (MEASURE 2.7) are not figures and are skipped.
"""
from __future__ import annotations

import re
from typing import Any

_NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)*(?:\.\d+)?")
_SKIP = re.compile(
    r"(Article|Art\.|Annex|point|Recital|Regulation|Reg\.|Rec\.|Recommendation|Sutra|clause|GOVERN|MAP|MEASURE|MANAGE"
    r"|GV|MS|MP|MG|AI|ISO/IEC|ISO|NIST|v|version|Phase|phase|Test|test|step|Step|Week|week|Batch|batch)"
    r"[\s-]*[\w./()-]*\d[\w./()-]*", re.IGNORECASE)
_DATE = re.compile(r"\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4}\b|\b\d{4}-\d{2}-\d{2}\b|\b(19|20)\d{2}\b")


def _norm(tok: str) -> str:
    tok = tok.replace(",", "")
    try:
        f = float(tok)
    except ValueError:
        return tok
    return f"{f:.4f}".rstrip("0").rstrip(".")


def numbers_in(obj: Any) -> set[str]:
    """Every number found anywhere in a JSON value (normalised)."""
    found: set[str] = set()
    if isinstance(obj, bool) or obj is None:
        return found
    if isinstance(obj, (int, float)):
        found.add(_norm(str(obj)))
    elif isinstance(obj, str):
        for m in _NUM.finditer(obj):
            found.add(_norm(m.group()))
    elif isinstance(obj, dict):
        for v in obj.values():
            found |= numbers_in(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            found |= numbers_in(v)
    return found


_MONEY = re.compile(r"(Rs\.?|INR|₹|\$|€|USD|EUR)\s*$", re.IGNORECASE)


def figures_in_text(text: str) -> list[str]:
    """Figures in narrative text (not counts, legal refs or dates)."""
    cleaned = _SKIP.sub(" ", text or "")
    cleaned = _DATE.sub(" ", cleaned)
    out = []
    for m in _NUM.finditer(cleaned):
        tok = m.group()
        after = cleaned[m.end():m.end() + 2]
        before = cleaned[max(0, m.start() - 5):m.start()]
        try:
            big = abs(float(tok.replace(",", ""))) >= 100
        except ValueError:
            big = False
        if "." in tok or after.lstrip().startswith("%") or big or _MONEY.search(before):
            out.append(_norm(tok))
    return out


def check_text(text: str, evidence_numbers: set[str]) -> list[str]:
    return sorted({n for n in figures_in_text(text) if n not in evidence_numbers})


def check_claims(claims: list[dict], evidence: dict[str, Any]) -> list[str]:
    """claims: [{"name", "value", "source"}]; evidence: {source_id: tool_result}."""
    problems = []
    for c in claims:
        src = c.get("source")
        if src not in evidence:
            problems.append(f"{c.get('name')}: source {src!r} is not a tool result from this run")
            continue
        if _norm(str(c.get("value"))) not in numbers_in(evidence[src]):
            problems.append(f"{c.get('name')}: value {c.get('value')} is not in {src}")
    return problems
