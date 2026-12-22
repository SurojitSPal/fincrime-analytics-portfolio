"""ARGUS sanctions screening: name matching.

Plain logic (the part you own, all settings in config/settings.json):
1. Clean both names the same way: drop accents and punctuation, capital letters, remove titles (Mr, Dr, Shri),
   name particles (Al, El, Ul) and, for companies, legal words (Ltd, Pvt, Trading). Spelling families
   (Mohammed / Muhammad / Mohd) are turned into one form, so they count as the same word.
2. Score every pair from 0 to 100:
   - word match (the main score): each word of the shorter name is paired with its closest word in the longer
     name (Jaro-Winkler similarity, 0 to 1). A pair of words below 0.80 counts as no match at all, so "Salma" does
     not half-match "Osama". The average is then lowered when one name has extra words (two of three words
     matching scores at most 90). This catches swapped order ("Saeed Hafiz" = "Hafiz Saeed"), spelling slips
     and dropped middle names. A single initial ("M.") matches a word with the same first letter at 0.9.
   - whole name (a backstop): the letters of both names with spaces removed are compared (edit distance).
     It only counts when 90% or more of the letters line up, which catches joined or split words
     ("Abubakr" = "Abu Bakr"). The higher of the two scores is used.
3. Optional date-of-birth check: when both sides have a birth year and they differ by more than one year,
   the score drops by the penalty in settings (default 15). Same year: no change. Unknown: no change.
4. An alert is raised when the score is at or above the threshold (default 85).

Speed: a full list has tens of thousands of names, so a customer is only scored against list names that share at
least one "sound key" with it (first letter plus the shape of the consonants, a Soundex variant). This is called
blocking. It can miss a match when every word is misspelt from its first letter; the build records any true match
that blocking missed, so you can see the cost.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = HERE / "config" / "settings.json"


def load_settings(path: Path = SETTINGS) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ similarity
def jaro_winkler(a: str, b: str, p: float = 0.1) -> float:
    """Jaro-Winkler similarity 0..1 (1 = identical). Pure Python, no extra packages."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    rng = max(la, lb) // 2 - 1
    if rng < 0:
        rng = 0
    a_m = [False] * la
    b_m = [False] * lb
    m = 0
    for i, ch in enumerate(a):
        lo, hi = max(0, i - rng), min(i + rng + 1, lb)
        for j in range(lo, hi):
            if not b_m[j] and b[j] == ch:
                a_m[i] = b_m[j] = True
                m += 1
                break
    if not m:
        return 0.0
    t = 0
    j = 0
    for i in range(la):
        if a_m[i]:
            while not b_m[j]:
                j += 1
            if a[i] != b[j]:
                t += 1
            j += 1
    t /= 2
    jaro = (m / la + m / lb + (m - t) / m) / 3
    pre = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        pre += 1
    return jaro + pre * p * (1 - jaro)


# ------------------------------------------------------------------ cleaning
_SPLIT = re.compile(r"[^A-Z0-9]+")


class Normaliser:
    def __init__(self, settings: dict):
        self.honorifics = set(settings.get("honorifics", []))
        self.particles = set(settings.get("particles", []))
        self.legal = set(settings.get("legal_suffixes", []))
        self.variant = {}
        for canon, forms in settings.get("name_variants", {}).items():
            self.variant[canon] = canon
            for f in forms:
                self.variant[f] = canon

    @staticmethod
    def ascii_upper(name: str) -> str:
        s = unicodedata.normalize("NFKD", str(name))
        s = "".join(c for c in s if not unicodedata.combining(c)).upper()
        return s.replace("'", "").replace("`", "").replace("\u2019", "")

    def tokens(self, name: str, party_type: str = "individual") -> list[str]:
        raw = [t for t in _SPLIT.split(self.ascii_upper(name)) if t]
        drop = self.honorifics | self.particles | (self.legal if party_type == "entity" else set())
        out = [self.variant.get(t, t) for t in raw if t not in drop]
        return out or [self.variant.get(t, t) for t in raw]  # never empty a name completely

    def clean(self, name: str, party_type: str = "individual") -> str:
        return " ".join(self.tokens(name, party_type))


# ------------------------------------------------------------------ scoring
WORD_CUTOFF = 0.80      # two words less alike than this count as different words
WHOLE_CUTOFF = 0.90     # the whole-name backstop only counts at or above this


def _tok_sim(x: str, y: str) -> float:
    if len(x) == 1 or len(y) == 1:  # an initial matches a word with the same first letter
        return 0.9 if x[0] == y[0] else 0.0
    s = jaro_winkler(x, y)
    return s if s >= WORD_CUTOFF else 0.0


def word_score(c: list[str], l: list[str]) -> float:
    if not c or not l:
        return 0.0
    short, long_ = (c, l) if len(c) <= len(l) else (l, c)
    best = [max(_tok_sim(t, u) for u in long_) for t in short]
    avg = sum(best) / len(best)
    return avg * (0.7 + 0.3 * len(short) / len(long_))


def levenshtein_ratio(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def whole_score(c: list[str], l: list[str]) -> float:
    if not c or not l:
        return 0.0
    a, b = "".join(c), "".join(l)
    if abs(len(a) - len(b)) > 0.15 * max(len(a), len(b)):
        return levenshtein_ratio(a, b) if min(len(a), len(b)) < 7 else 0.0
    return max(levenshtein_ratio(a, b), levenshtein_ratio("".join(sorted(c)), "".join(sorted(l))))


def score_tokens(c: list[str], l: list[str]) -> tuple[int, int, int]:
    """(score, word score, whole-name score), each 0..100."""
    w, h = word_score(c, l), whole_score(c, l)
    final = max(w, h) if h >= WHOLE_CUTOFF else w
    return round(100 * final), round(100 * w), round(100 * h)


def birth_year(dob) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(dob or ""))
    return int(m.group(0)) if m else None


def birth_years(dob) -> set[int]:
    return {int(y) for y in re.findall(r"(?:19|20)\d{2}", str(dob or ""))}


def dob_check(cust_dob, list_dob) -> str:
    cy, ly = birth_year(cust_dob), birth_years(list_dob)
    if cy is None or not ly:
        return "unknown"
    return "match" if any(abs(cy - y) <= 1 for y in ly) else "mismatch"


def with_dob(score: int, check: str, penalty: int) -> int:
    return max(0, score - penalty) if check == "mismatch" else score


# ------------------------------------------------------------------ blocking
_CODES = {**dict.fromkeys("BFPV", "1"), **dict.fromkeys("CGJKQSXZ", "2"), **dict.fromkeys("DT", "3"),
          "L": "4", **dict.fromkeys("MN", "5"), "R": "6"}
_FIRST = {"C": "K", "Q": "K", "W": "V", "Y": "I", "E": "I", "Z": "S", "J": "G", "O": "U", "P": "F"}


def sound_key(tok: str) -> str:
    if not tok:
        return ""
    head = _FIRST.get(tok[0], tok[0])
    out, last = [], _CODES.get(tok[0], "")
    for ch in tok[1:]:
        code = _CODES.get(ch, "")
        if code and code != last:
            out.append(code)
        if ch not in "HW":
            last = code
    return (head + "".join(out) + "000")[:4]


@dataclass
class ListIndex:
    """All list names, cleaned once, with a sound-key index for fast candidate lookup."""
    rows: list[dict]
    toks: list[list[str]]
    by_key: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))

    @classmethod
    def build(cls, watch, norm: Normaliser, skip_weak: bool = True) -> "ListIndex":
        rows, toks = [], []
        recs = watch.to_dict("records") if hasattr(watch, "to_dict") else list(watch)
        for r in recs:
            if skip_weak and str(r.get("alias_quality", "good")) == "weak":
                continue
            t = norm.tokens(r["name"], r.get("party_type", "individual"))
            if not t:
                continue
            rows.append(r)
            toks.append(t)
        idx = cls(rows, toks)
        for i, t in enumerate(toks):
            for k in {sound_key(x) for x in t if len(x) > 1}:
                idx.by_key[k].append(i)
        return idx

    def candidates(self, ctoks: list[str]) -> set[int]:
        out: set[int] = set()
        for k in {sound_key(x) for x in ctoks if len(x) > 1}:
            out.update(self.by_key.get(k, ()))
        return out


def screen_one(name: str, party_type: str, dob, idx: ListIndex, norm: Normaliser, settings: dict,
               floor: int | None = None) -> list[dict]:
    """Score one customer against the list. One row per list entry (best of its names), score >= floor."""
    floor = settings.get("floor", 70) if floor is None else floor
    ctoks = norm.tokens(name, party_type)
    best: dict[tuple, dict] = {}
    for i in sorted(idx.candidates(ctoks)):   # sorted: same result every run when two names tie
        r = idx.rows[i]
        if party_type != r.get("party_type", "individual") and r.get("party_type") in ("individual", "entity"):
            continue  # a person is not screened against a company name, and the other way round
        s, w, h = score_tokens(ctoks, idx.toks[i])
        if s < floor:
            continue
        key = (r["list"], str(r["list_ref"]))
        if key not in best or s > best[key]["score"]:
            chk = dob_check(dob, r.get("dob", "")) if party_type == "individual" else "unknown"
            best[key] = dict(list=r["list"], list_ref=str(r["list_ref"]), matched_name=r["name"],
                             matched_kind=r.get("name_kind", "primary"), score=s, word_score=w, whole_score=h,
                             dob_check=chk, score_with_dob=with_dob(s, chk, settings.get("dob_mismatch_penalty", 15)))
    return sorted(best.values(), key=lambda d: -d["score"])


def score_against_entry(name: str, party_type: str, dob, entry_rows: list[dict], norm: Normaliser,
                        settings: dict) -> dict:
    """Score one customer against every name of one list entry, with no blocking (used for the answer key)."""
    ctoks = norm.tokens(name, party_type)
    out = None
    for r in entry_rows:
        if settings.get("skip_weak_aliases", True) and r.get("alias_quality") == "weak":
            continue
        s, w, h = score_tokens(ctoks, norm.tokens(r["name"], r.get("party_type", "individual")))
        if out is None or s > out["score"]:
            chk = dob_check(dob, r.get("dob", "")) if party_type == "individual" else "unknown"
            out = dict(matched_name=r["name"], matched_kind=r.get("name_kind", "primary"), score=s, word_score=w,
                       whole_score=h, dob_check=chk,
                       score_with_dob=with_dob(s, chk, settings.get("dob_mismatch_penalty", 15)))
    return out or dict(matched_name="", matched_kind="", score=0, word_score=0, whole_score=0, dob_check="unknown",
                       score_with_dob=0)
