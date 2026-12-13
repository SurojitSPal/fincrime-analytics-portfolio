"""Hash-chained audit trail (append-only JSON Lines file).

Every line holds the hash of the line before it. Changing, deleting or
reordering any earlier line breaks every hash after it, and verify() says
where. This is the same idea as the ARGUS audit chain, kept in a plain file so
it needs no database server.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from typing import Any, Callable

GENESIS = "0" * 64


def canonical(obj: Any) -> str:
    """One fixed text form for any JSON value, so the same data always hashes the same."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_text(canonical(obj))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AuditError(Exception):
    pass


class AuditTrail:
    """Append-only, hash-chained log.

    Each entry: seq, ts, run_id, actor, event, payload, payload_sha256,
    prev_hash, hash. `hash` covers every other field.
    """

    def __init__(self, path: str, clock: Callable[[], str] = utc_now, max_payload_chars: int = 20000):
        self.path = path
        self.clock = clock
        self.max_payload_chars = max_payload_chars
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if not os.path.exists(path):
            open(path, "a", encoding="utf-8").close()

    # ------------------------------------------------------------------ read
    def entries(self) -> list[dict]:
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    def head(self) -> tuple[int, str]:
        rows = self.entries()
        if not rows:
            return 0, GENESIS
        return rows[-1]["seq"], rows[-1]["hash"]

    # ----------------------------------------------------------------- write
    def append(self, actor: str, event: str, payload: dict | None = None, run_id: str | None = None) -> dict:
        payload = payload or {}
        text = canonical(payload)
        if len(text) > self.max_payload_chars:
            # Keep the hash of the full payload, store a cut copy. The full
            # object stays wherever it lives (approval store, output file).
            payload = {"_truncated": True, "_full_sha256": sha256_text(text),
                       "_preview": text[: self.max_payload_chars]}
        with self._lock:
            seq, prev = self.head()
            entry = {
                "seq": seq + 1,
                "ts": self.clock(),
                "run_id": run_id,
                "actor": actor,
                "event": event,
                "payload": payload,
                "payload_sha256": sha256_obj(payload),
                "prev_hash": prev,
            }
            entry["hash"] = sha256_obj(entry)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(canonical(entry) + "\n")
        return entry

    # ---------------------------------------------------------------- verify
    def verify(self) -> dict:
        """Recompute every hash. Returns {'ok', 'entries', 'head', 'problems'}."""
        problems = []
        prev = GENESIS
        rows = []
        with open(self.path, encoding="utf-8") as fh:
            for n, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    problems.append(f"line {n}: not valid JSON")
        for i, e in enumerate(rows, start=1):
            if e.get("seq") != i:
                problems.append(f"entry {i}: sequence number is {e.get('seq')} (a line was removed or moved)")
            if e.get("prev_hash") != prev:
                problems.append(f"entry {i}: does not link to the entry before it")
            body = {k: v for k, v in e.items() if k != "hash"}
            if sha256_obj(body) != e.get("hash"):
                problems.append(f"entry {i}: content changed after it was written")
            if sha256_obj(e.get("payload")) != e.get("payload_sha256"):
                problems.append(f"entry {i}: payload changed after it was written")
            prev = e.get("hash", "")
        return {"ok": not problems, "entries": len(rows), "head": prev if rows else GENESIS, "problems": problems}
