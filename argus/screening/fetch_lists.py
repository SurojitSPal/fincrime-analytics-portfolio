"""Download the public sanctions and terrorist lists from their official sites and save one dated snapshot.

Run from argus/screening:   python fetch_lists.py
(It needs internet. Nothing about you or your bank is sent: it only downloads public files.)

Sources (official sites only):
- UN Security Council Consolidated List (XML)            https://scsanctions.un.org/resources/xml/en/consolidated.xml
- US Treasury OFAC SDN list (sdn.csv + alt.csv aliases)   https://www.treasury.gov/ofac/downloads/
- US Treasury OFAC Consolidated (non-SDN) list            https://www.treasury.gov/ofac/downloads/consolidated/
- India MHA, UAPA Fourth Schedule individual terrorists   https://www.mha.gov.in/individuals-terrorists-fourth-schedule-unlawful-activities-prevention-act
- India MHA, UAPA First Schedule terrorist organisations  PDF linked from https://www.mha.gov.in/counter-terrorism-counter-radicalization-division

Output:
- data/raw/<date>/...            the files exactly as downloaded (kept on your laptop only, never committed)
- data/watchlist.csv.gz          one row per name (primary names and aliases), all lists together
- data/sources.json              for each source: address, download time (UTC), size, SHA-256 fingerprint,
                                 entries and names read, the list's own date where it gives one, any error, and
                                 what changed since the last snapshot (entries added and removed)
- data/last_update_attempt.json  the latest attempt, also when it was refused

When the lists update: only when this script runs (from Anaconda Prompt, or the "Update lists now" button on the
Lists tab of the screening app). There is no automatic daily update.

Safety rule (never screen on a partial list): the new snapshot replaces the old one only if every list that loaded
last time loads again, UN and OFAC SDN are among them, and no list shrinks by more than 20% of its entries.
Otherwise the old snapshot is kept, nothing is re-screened, and the reason is printed.

The names are real public designations. The customers they are screened against are synthetic (see customers.py).
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RAW = DATA / "raw"
WATCHLIST = DATA / "watchlist.csv.gz"
SOURCES = DATA / "sources.json"
COLUMNS = ["list", "list_ref", "name", "name_kind", "alias_quality", "party_type", "program", "dob", "nationality",
           "listed_on"]
UA = "Mozilla/5.0 (ARGUS screening sandbox; public list download)"

UN_URL = "https://scsanctions.un.org/resources/xml/en/consolidated.xml"
OFAC = {
    "sdn": ["https://www.treasury.gov/ofac/downloads/sdn.csv",
            "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV"],
    "alt": ["https://www.treasury.gov/ofac/downloads/alt.csv",
            "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ALT.CSV"],
    "cons_prim": ["https://www.treasury.gov/ofac/downloads/consolidated/cons_prim.csv",
                  "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONS_PRIM.CSV"],
    "cons_alt": ["https://www.treasury.gov/ofac/downloads/consolidated/cons_alt.csv",
                 "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/CONS_ALT.CSV"],
}
MHA_IND_URL = "https://www.mha.gov.in/individuals-terrorists-fourth-schedule-unlawful-activities-prevention-act"
MHA_ORG_URLS = ["https://www.mha.gov.in/files/documents/List46TerroristOrganisationsWebsite.pdf"]
# Where an official site hands the file to its own file store: the UN site redirects the XML to Azure storage, and
# Treasury's OFAC downloads are served from the Sanctions List Service's Amazon store in the US-government region.
# Only the host name is recorded, never the time-limited access key in the link.
OFFICIAL_HOSTS = ("scsanctions.un.org", "treasury.gov", "ofac.treas.gov", "mha.gov.in")
_OFAC_STORE = ("wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com",)
REDIRECT_OK = {"scsanctions.un.org": ("unsolprodfiles.blob.core.windows.net",),
               "www.treasury.gov": _OFAC_STORE, "treasury.gov": _OFAC_STORE,
               "sanctionslistservice.ofac.treas.gov": _OFAC_STORE}
MAX_SNAPSHOT_MB = 8.0   # a public repo should stay light; the check fails above this


# ------------------------------------------------------------------ download
def download(urls, dest: Path, tries: int = 2) -> dict:
    """Try each official address in turn. Returns a record for sources.json (bytes kept in rec['_bytes'])."""
    urls = [urls] if isinstance(urls, str) else list(urls)
    last = ""
    for url in urls:
        for attempt in range(tries):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=180) as r:
                    body = r.read()
                    final = r.geturl()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(body)
                return {"url": url, "final_host": urllib.parse.urlsplit(final).hostname or "", "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "ok": True, "_bytes": body}
            except Exception as e:  # network or HTTP error: try again, then the next address
                last = f"{url}: {e}"
                time.sleep(2 * (attempt + 1))
    return {"url": urls[0], "ok": False, "error": last, "_bytes": b""}


# ------------------------------------------------------------------ UN
def parse_un(xml_bytes: bytes) -> tuple[list[dict], dict]:
    root = ET.fromstring(xml_bytes)
    meta = {"list_date": root.attrib.get("dateGenerated", "")}

    def txt(el, tag):
        x = el.find(tag)
        return (x.text or "").strip() if x is not None and x.text else ""

    rows = []
    for ind in root.iter("INDIVIDUAL"):
        ref = txt(ind, "REFERENCE_NUMBER") or txt(ind, "DATAID")
        name = " ".join(p for p in (txt(ind, t) for t in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")) if p)
        dobs = []
        for d in ind.iter("INDIVIDUAL_DATE_OF_BIRTH"):
            v = txt(d, "DATE") or txt(d, "YEAR") or " to ".join(p for p in (txt(d, "FROM_YEAR"), txt(d, "TO_YEAR")) if p)
            if v:
                dobs.append(v)
        nats = [(v.text or "").strip() for n in ind.iter("NATIONALITY") for v in n.iter("VALUE") if v.text]
        base = dict(list="UN", list_ref=ref, party_type="individual", program=txt(ind, "UN_LIST_TYPE"),
                    dob="; ".join(dobs), nationality="; ".join(nats), listed_on=txt(ind, "LISTED_ON"))
        if name:
            rows.append({**base, "name": name, "name_kind": "primary", "alias_quality": "good"})
        for a in ind.iter("INDIVIDUAL_ALIAS"):
            an = txt(a, "ALIAS_NAME")
            if an:
                q = "weak" if txt(a, "QUALITY").lower() in ("low", "a.k.a. low") else "good"
                rows.append({**base, "name": an, "name_kind": "alias", "alias_quality": q})
    for ent in root.iter("ENTITY"):
        ref = txt(ent, "REFERENCE_NUMBER") or txt(ent, "DATAID")
        name = txt(ent, "FIRST_NAME")
        base = dict(list="UN", list_ref=ref, party_type="entity", program=txt(ent, "UN_LIST_TYPE"), dob="",
                    nationality="", listed_on=txt(ent, "LISTED_ON"))
        if name:
            rows.append({**base, "name": name, "name_kind": "primary", "alias_quality": "good"})
        for a in ent.iter("ENTITY_ALIAS"):
            an = txt(a, "ALIAS_NAME")
            if an:
                q = "weak" if txt(a, "QUALITY").lower() == "low" else "good"
                rows.append({**base, "name": an, "name_kind": "alias", "alias_quality": q})
    return rows, meta


# ------------------------------------------------------------------ OFAC
_NULL = {"-0-", "-0- ", ""}
_DOB = re.compile(r"\bDOB\s+([^;]+)", re.I)
_NAT = re.compile(r"\bnationality\s+([^;]+)", re.I)


def _clean(v: str) -> str:
    v = (v or "").strip()
    return "" if v in _NULL else v


def parse_ofac(prim: bytes, alt: bytes, list_code: str) -> list[dict]:
    """sdn.csv / cons_prim.csv layout: ent_num, name, type, program, title, call sign, vessel type, tonnage, GRT,
    vessel flag, vessel owner, remarks. alt.csv / cons_alt.csv: ent_num, alt_num, alt_type, alt_name, alt_remarks.
    Vessels and aircraft are left out: customer screening is for people and companies."""
    entries = {}
    for rec in csv.reader(io.StringIO(prim.decode("latin-1"))):
        if len(rec) < 4 or not rec[0].strip().isdigit():
            continue
        typ = _clean(rec[2]).lower()
        if typ in ("vessel", "aircraft"):
            continue
        remarks = _clean(rec[11]) if len(rec) > 11 else ""
        dob = "; ".join(m.strip() for m in _DOB.findall(remarks))
        nat = "; ".join(m.strip().rstrip(".") for m in _NAT.findall(remarks))
        entries[rec[0].strip()] = dict(list=list_code, list_ref=rec[0].strip(), name=_clean(rec[1]), name_kind="primary",
                                       alias_quality="good", party_type="individual" if typ == "individual" else "entity",
                                       program=_clean(rec[3]), dob=dob, nationality=nat, listed_on="")
    rows = [e for e in entries.values() if e["name"]]
    for rec in csv.reader(io.StringIO(alt.decode("latin-1"))):
        if len(rec) < 4 or rec[0].strip() not in entries:
            continue
        name = _clean(rec[3])
        if not name:
            continue
        e = entries[rec[0].strip()]
        weak = "weak" in (_clean(rec[2]) + " " + (_clean(rec[4]) if len(rec) > 4 else "")).lower()
        rows.append({**e, "name": name, "name_kind": "alias", "alias_quality": "weak" if weak else "good"})
    return rows


# ------------------------------------------------------------------ MHA (UAPA)
class _Text(HTMLParser):
    """Collects visible text chunks, with the class of the element they sit in."""
    def __init__(self):
        super().__init__()
        self.chunks: list[tuple[str, str]] = []
        self._cls: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        self._cls.append(dict(attrs).get("class", "") or "")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if self._cls:
            self._cls.pop()

    def handle_data(self, data):
        t = " ".join(data.split())
        if t and not self._skip:
            self.chunks.append((t, " ".join(self._cls[-3:])))


def parse_mha_titles(html: str) -> tuple[list[str], str]:
    """The Fourth Schedule page lists each person as 'Title: <name @ alias @ alias>' with a PDF link.
    Returns the titles and the page's 'Last Updated On' date if shown."""
    p = _Text()
    p.feed(html)
    out, upd = [], ""
    ch = p.chunks
    for i, (t, cls) in enumerate(ch):
        m = re.match(r"^Title\s*:?\s*(.*)$", t, re.I)
        if m:
            val = m.group(1).strip()
            if not val:
                for t2, _ in ch[i + 1:i + 4]:
                    if not re.match(r"^(Type|Size|Type/Size|VIEW|:)", t2, re.I):
                        val = t2
                        break
            if val and not re.match(r"^(Type|Size|VIEW)", val, re.I):
                out.append(val.strip(" :"))
        u = re.search(r"Last Updated On\s*:?\s*([0-9./-]+)", t, re.I)
        if u:
            upd = u.group(1)
    if not out:  # fallback: Drupal views title cells
        out = [t for t, cls in ch if "views-field-title" in cls and "@" in t]
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq, upd


def split_aliases(title: str) -> tuple[str, list[str]]:
    """'Name @ Alias1 @ Alias2' (also 'alias', 'a.k.a.') -> primary, aliases."""
    t = re.sub(r"^\s*\d{1,3}\s*[.)]\s*", "", title)
    parts = re.split(r"\s*@\s*|\s+(?:alias|a\.k\.a\.?|aka)\s+", t, flags=re.I)
    parts = [re.sub(r"\s+", " ", x).strip(" ,.;") for x in parts if x and x.strip(" ,.;")]
    return (parts[0], parts[1:]) if parts else ("", [])


def uapa_individual_rows(titles: list[str]) -> list[dict]:
    rows = []
    for n, title in enumerate(titles, 1):
        primary, aliases = split_aliases(title)
        if not primary:
            continue
        base = dict(list="UAPA-IND", list_ref=f"UAPA4-{n:03d}", party_type="individual",
                    program="UAPA Fourth Schedule", dob="", nationality="", listed_on="")
        rows.append({**base, "name": primary, "name_kind": "primary", "alias_quality": "good"})
        for a in aliases:
            rows.append({**base, "name": a, "name_kind": "alias",
                         "alias_quality": "weak" if len(a.split()) == 1 else "good"})
    return rows


def pdf_text(pdf: bytes) -> str:
    for mod in ("pypdf", "PyPDF2"):
        try:
            lib = __import__(mod)
            reader = lib.PdfReader(io.BytesIO(pdf))
            return "\n".join((pg.extract_text() or "") for pg in reader.pages)
        except ImportError:
            continue
    raise RuntimeError("reading the MHA PDF needs the pypdf package (comes with Anaconda); it is not installed")


_ORG_JUNK = re.compile(r"\b(all its formations and front organi[sz]ations|and all its manifestations|"
                       r"all its manifestations|and its front organi[sz]ations)\b", re.I)


def parse_mha_orgs(text: str) -> list[str]:
    """Numbered lines '1. Babbar Khalsa International' (a name may run onto the next line)."""
    items, cur = [], None
    for line in text.splitlines():
        s = " ".join(line.split())
        if not s:
            continue
        m = re.match(r"^(\d{1,3})\s*[.)]?\s+(.+)$", s)
        if m and int(m.group(1)) == (len(items) + (1 if cur is None else 2)):
            if cur is not None:
                items.append(cur)
            cur = m.group(2)
        elif cur is not None and not re.match(r"^(page|\d+$|sl\.?\s*no|s\.?\s*no|name of)", s, re.I) and len(cur) < 220:
            cur += " " + s
    if cur is not None:
        items.append(cur)
    return [_ORG_JUNK.sub("", x).strip(" ,.;-") for x in items]


def uapa_org_rows(names: list[str], start: int = 1) -> list[dict]:
    rows = []
    for n, full in enumerate(names, start):
        paren = re.findall(r"\(([^)]+)\)", full)
        primary = re.sub(r"\s*\([^)]*\)", "", full).strip()
        parts = [x.strip() for x in re.split(r"\s*/\s*|\s*,\s*(?=[A-Z])", primary) if x.strip()]
        if not parts:
            continue
        base = dict(list="UAPA-ORG", list_ref=f"UAPA1-{n:03d}", party_type="entity",
                    program="UAPA First Schedule", dob="", nationality="", listed_on="")
        rows.append({**base, "name": parts[0], "name_kind": "primary", "alias_quality": "good"})
        for a in parts[1:] + [p.strip() for p in paren]:
            if a and a != parts[0]:
                rows.append({**base, "name": a, "name_kind": "alias",
                             "alias_quality": "weak" if len(a.replace("-", " ").split()) == 1 and len(a) <= 4 else "good"})
    return rows


# ------------------------------------------------------------------ snapshot
CORE = ("UN", "OFAC-SDN")
MAX_SHRINK = 0.20


def previous_snapshot() -> tuple[dict, dict]:
    """(sources.json of the snapshot in use, {list: set of entry refs}) or ({}, {}) if there is none."""
    if not (SOURCES.exists() and WATCHLIST.exists()):
        return {}, {}
    try:
        prev = json.loads(SOURCES.read_text(encoding="utf-8"))
        refs: dict[str, set] = {}
        with gzip.open(WATCHLIST, "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                refs.setdefault(r["list"], set()).add(r["list_ref"])
        return prev, refs
    except Exception:
        return {}, {}


def safe_to_replace(rows: list[dict], sources: list[dict], prev: dict, prev_refs: dict) -> tuple[bool, list[str]]:
    """The rule in the module note. Returns (ok, reasons it is not)."""
    ok_now = {s["list"] for s in sources if s.get("ok") and s.get("names")}
    reasons = [f"{L} did not load" for L in CORE if L not in ok_now]
    was_ok = {s["list"] for s in prev.get("sources", []) if s.get("ok") and s.get("names")}
    reasons += [f"{L} loaded last time but not now" for L in sorted(was_ok - ok_now) if L not in CORE]
    new_refs: dict[str, set] = {}
    for r in rows:
        new_refs.setdefault(r["list"], set()).add(str(r["list_ref"]))
    for L, old in prev_refs.items():
        if L in ok_now and old and len(new_refs.get(L, ())) < (1 - MAX_SHRINK) * len(old):
            reasons.append(f"{L} shrank from {len(old):,} to {len(new_refs.get(L, ())):,} entries")
    return not reasons, reasons


def note_changes(rows: list[dict], sources: list[dict], prev_refs: dict) -> None:
    """Add to each source the entries added and removed since the snapshot it replaces."""
    new_refs: dict[str, set] = {}
    for r in rows:
        new_refs.setdefault(r["list"], set()).add(str(r["list_ref"]))
    for s in sources:
        L = s["list"]
        if L in prev_refs and s.get("ok"):
            s["changes"] = {"entries_added": len(new_refs.get(L, set()) - prev_refs[L]),
                            "entries_removed": len(prev_refs[L] - new_refs.get(L, set()))}


def write_snapshot(rows: list[dict], sources: list[dict]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    seen, clean = set(), []
    for r in rows:
        key = (r["list"], r["list_ref"], r["name"].upper())
        if key in seen:
            continue
        seen.add(key)
        clean.append({c: str(r.get(c, "") or "") for c in COLUMNS})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS)
    w.writeheader()
    w.writerows(clean)
    tmp = WATCHLIST.with_suffix(".tmp")
    with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
        fh.write(buf.getvalue().encode("utf-8"))
    os.replace(tmp, WATCHLIST)          # swap in one step, so the app never reads a half-written file
    out = {"snapshot_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "names": len(clean), "snapshot_mb": round(WATCHLIST.stat().st_size / 1e6, 2),
           "note": "Public lists from official sites. Names are real designations; customers screened against them are synthetic.",
           "sources": [{k: v for k, v in s.items() if not k.startswith("_")} for s in sources]}
    tmp = SOURCES.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=2), encoding="utf-8")
    os.replace(tmp, SOURCES)


def main() -> int:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    raw = RAW / day
    rows, sources = [], []

    def note(src, name, rec, entries, names, **extra):
        rec = {k: v for k, v in rec.items() if not k.startswith("_")}
        rec.update(source=src, list=name, entries=entries, names=names, **extra)
        sources.append(rec)
        status = "OK  " if rec.get("ok") and names else "FAIL"
        print(f"{status} {src:<38} entries {entries:>6}  names {names:>6}  {rec.get('error', '')}")

    # UN
    rec = download(UN_URL, raw / "un_consolidated.xml")
    try:
        r, meta = parse_un(rec["_bytes"]) if rec["ok"] else ([], {})
        rows += r
        note("UN Security Council Consolidated List", "UN", rec, len({x["list_ref"] for x in r}), len(r), **meta)
    except Exception as e:
        rec.update(ok=False, error=f"could not read: {e}")
        note("UN Security Council Consolidated List", "UN", rec, 0, 0)

    # OFAC SDN and Consolidated (non-SDN)
    for code, prim_key, alt_key, label in (("OFAC-SDN", "sdn", "alt", "OFAC SDN list"),
                                           ("OFAC-CONS", "cons_prim", "cons_alt", "OFAC Consolidated (non-SDN) list")):
        p = download(OFAC[prim_key], raw / f"ofac_{prim_key}.csv")
        a = download(OFAC[alt_key], raw / f"ofac_{alt_key}.csv")
        try:
            r = parse_ofac(p["_bytes"], a["_bytes"] if a["ok"] else b"", code) if p["ok"] else []
            rows += r
            p["alias_file"] = {k: v for k, v in a.items() if not k.startswith("_")}
            note(label, code, p, len({x["list_ref"] for x in r}), len(r))
        except Exception as e:
            p.update(ok=False, error=f"could not read: {e}")
            note(label, code, p, 0, 0)

    # MHA UAPA Fourth Schedule (individuals): paged HTML list
    titles, upd, first, pages = [], "", None, 0
    for page in range(0, 15):
        rec = download(f"{MHA_IND_URL}?page={page}" if page else MHA_IND_URL, raw / f"mha_individuals_p{page}.html")
        if not rec["ok"]:
            if first is None:
                first = rec
            break
        first = first or rec
        pages += 1
        t, u = parse_mha_titles(rec["_bytes"].decode("utf-8", "replace"))
        upd = upd or u
        new = [x for x in t if x not in titles]
        if not new:
            break
        titles += new
    r = uapa_individual_rows(titles)
    rows += r
    first = first or {"url": MHA_IND_URL, "ok": False, "error": "no page downloaded"}
    if not r:
        first = {**first, "ok": False, "error": first.get("error") or "no names found on the page (layout may have changed)"}
    note("MHA UAPA Fourth Schedule (individuals)", "UAPA-IND", first, len(titles), len(r), list_date=upd, pages=pages)

    # MHA UAPA First Schedule (organisations): PDF
    org_names, org_recs = [], []
    for i, url in enumerate(MHA_ORG_URLS):
        rec = download(url, raw / f"mha_organisations_{i}.pdf")
        if rec["ok"]:
            try:
                names = parse_mha_orgs(pdf_text(rec["_bytes"]))
                rec["entries_in_file"] = len(names)
                key = {re.sub(r"[^A-Z]", "", n.upper()) for n in org_names}
                org_names += [n for n in names if re.sub(r"[^A-Z]", "", n.upper()) not in key]
            except Exception as e:
                rec.update(ok=False, error=f"could not read: {e}")
        org_recs.append({k: v for k, v in rec.items() if not k.startswith("_")})
    r = uapa_org_rows(org_names)
    rows += r
    main_rec = dict(org_recs[0]) if org_recs else {"url": MHA_ORG_URLS[0], "ok": False}
    main_rec["files"] = org_recs
    main_rec["ok"] = bool(r)
    if not r:
        main_rec["error"] = "; ".join(x.get("error", "") for x in org_recs if x.get("error")) or "no organisations read"
    note("MHA UAPA First Schedule (organisations)", "UAPA-ORG", main_rec, len(org_names), len(r))

    attempt = {"attempt_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "sources": [{k: v for k, v in s.items() if not k.startswith("_")} for s in sources]}
    if not rows:
        attempt.update(replaced=False, reasons=["nothing was downloaded"])
        (DATA / "last_update_attempt.json").write_text(json.dumps(attempt, indent=2), encoding="utf-8")
        print("Nothing was downloaded. Check the internet connection and try again. The old snapshot is kept.")
        return 1
    prev, prev_refs = previous_snapshot()
    ok, reasons = safe_to_replace(rows, sources, prev, prev_refs)
    attempt.update(replaced=ok, reasons=reasons)
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "last_update_attempt.json").write_text(json.dumps(attempt, indent=2), encoding="utf-8")
    if not ok:
        print("\nKEPT THE OLD SNAPSHOT (never screen on a partial list): " + "; ".join(reasons))
        return 2
    note_changes(rows, sources, prev_refs)
    for s in sources:
        if s.get("changes"):
            c = s["changes"]
            print(f"     {s['list']:<10} since last snapshot: +{c['entries_added']} entries, -{c['entries_removed']}")
    write_snapshot(rows, sources)
    mb = WATCHLIST.stat().st_size / 1e6
    print(f"\nSnapshot: {len(rows):,} names -> data/watchlist.csv.gz ({mb:.1f} MB); sources -> data/sources.json")
    if mb > MAX_SNAPSHOT_MB:
        print(f"WARNING: snapshot is over {MAX_SNAPSHOT_MB} MB; too heavy for the public repo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
