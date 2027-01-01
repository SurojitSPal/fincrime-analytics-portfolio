"""Progress bar for loading a file into the ARGUS dashboard: the real stage, percent done and time remaining.

The slow steps (reading the workbook; cleaning and scoring) run in a worker thread while the page updates the bar
every quarter second, so the bar keeps moving even inside one long pandas call. The steps are the dashboard's own
cached functions, called with the same arguments, so caching is unchanged: a reload of the same file is a cache hit
and finishes at once. The bar only shows when a new file (or a new column matching) is loaded, not on every rerun.

Time remaining: each stage's seconds-per-row is measured on every load and kept for this server (a running
average), so later loads estimate from rows x stage rate. On the first load, before any rate is known, it
extrapolates from the time taken so far, and says "estimating..." until there is enough to go on.
Nothing is written to disk.
"""
from __future__ import annotations

import logging
import threading
import time

import streamlit as st

# (key, name shown, weight: rough share of the load time on a first load, before any rate is measured)
STAGES = [
    ("read", "Reading file", 0.34),
    ("sheets", "Finding the data sheet and header row", 0.04),
    ("match", "Matching columns", 0.02),
    ("clean", "Checking columns and dates", 0.20),
    ("trail", "Building transfers", 0.10),
    ("complaints", "Building the complaint table (states, loss, layers)", 0.12),
    ("health", "Field completeness checks", 0.03),
    ("score", "Scoring accounts (fan-in, complaints, pass-through speed)", 0.12),
    ("hub", "Applying the hub rule", 0.03),
]
KEYS = [k for k, _, _ in STAGES]
NAME = {k: n for k, n, _ in STAGES}
WEIGHT = {k: w for k, _, w in STAGES}
RATE: dict[str, float] = {}          # seconds per row, per stage, measured on earlier loads (this server only)
MIN_FOR_ESTIMATE = (0.12, 0.8)       # share done and seconds elapsed before a first-load estimate is shown

# a worker thread has no Streamlit page context; the cached functions it calls log a harmless warning about that
logging.getLogger("streamlit.runtime.scriptrunner_utils.script_run_context").setLevel(logging.ERROR)


def _fmt_secs(s: float) -> str:
    s = max(0, int(round(s)))
    if s < 60:
        return f"about {max(s, 1)} s left"
    return f"about {s // 60} min {s % 60:02d} s left"


class Loader:
    """One file load. inactive (same file and matching as the last finished load): runs steps directly, draws nothing."""

    def __init__(self, file_key: str, nbytes: int | None = None, kind: str = ""):
        self.file_key = self.key = file_key
        self.nbytes, self.kind = nbytes, kind or "file"
        self.active = not str(st.session_state.get("lp_key", "")).startswith(file_key + "#")
        self.box = st.empty() if self.active else None
        self.t0 = time.perf_counter()
        self.stage, self.frac = "read", 0.0
        self.stage_t0 = self.tick_t = self.t0
        self.best = 0.0                       # furthest the bar has got inside the current stage (never goes back)
        self.shown = 0.0                      # furthest the whole bar has got
        self.done: dict[str, float] = {}      # stage -> seconds it took
        self.rows: int | None = None
        self.skipped: set[str] = set()
        self.reported: set[str] = set()       # stages the engine itself reported (its code really ran, not a cache hit)
        self.cached = False

    # ---------------------------------------------------------------- reporting
    def progress(self, stage: str, frac: float) -> None:
        """Callback for engine.prepare / score_accounts (runs in the worker thread: only updates numbers)."""
        self.reported.add(stage)
        self._set(stage, frac)

    def _set(self, stage: str, frac: float) -> None:
        now = time.perf_counter()
        if stage != self.stage:
            self._close_stage()
            self.stage, self.stage_t0, self.best = stage, now, 0.0
        frac = max(0.0, min(1.0, frac))
        if frac != self.frac:
            self.tick_t = now
        self.frac = frac

    def _close_stage(self) -> None:
        if self.stage not in self.done:
            self.done[self.stage] = time.perf_counter() - self.stage_t0

    def mark(self, stage: str) -> None:
        """Main-thread step boundary (quick steps that need no worker)."""
        self._set(stage, 0.0)
        self._draw()

    def ensure(self, key: str) -> None:
        """The full key (file + column matching). Same file, new matching: the bar shows again from cleaning onwards."""
        self.key = key
        if not self.active and key != st.session_state.get("lp_key"):
            self.active, self.box = True, st.empty()
            self.t0 = self.stage_t0 = self.tick_t = time.perf_counter()
            self.done.clear()
            self.shown = self.best = 0.0
            self.skip("read", "sheets", "match")

    def skip(self, *stages: str) -> None:
        """Stages that do not apply to this load (for example the sheet steps when the file was already read)."""
        self.skipped.update(stages)

    def _expected(self, stage: str) -> float | None:
        return RATE[stage] * self.rows if self.rows and stage in RATE else None

    def _share(self) -> float:
        todo = [k for k in KEYS if k not in self.skipped]
        # each stage's share of the bar: its measured time once every stage has been timed, else the first-load guess
        rows = self.rows or (self._read_guess() or (0, 0))[1]
        W = {k: RATE[k] for k in todo} if rows and all(k in RATE for k in todo) else WEIGHT
        total = sum(W[k] for k in todo)
        got = sum(W[k] for k in todo if k in self.done)
        if self.stage in todo and self.stage not in self.done:
            now = time.perf_counter()
            exp = self._expected(self.stage)
            if exp:                                   # measured rate: time spent / time expected
                inner = max(self.frac, min(0.95, (now - self.stage_t0) / exp))
            elif self.frac > 0:                       # the engine reported how far it is: creep a little past it
                dt = now - self.tick_t
                inner = self.frac + (1 - self.frac) * 0.5 * dt / (dt + 3.0)
            else:                                     # nothing known yet: keeps moving inside one long call
                el = now - self.stage_t0
                inner = min(0.6, el / (el + 4.0))
            self.best = max(self.best, inner)
            got += W[self.stage] * self.best
        self.shown = max(self.shown, min(0.99, got / total) if total else 0.0)    # the bar never moves backwards
        return self.shown

    def _read_guess(self) -> tuple[float, int] | None:
        """While the file is still being read: (seconds for the whole read, rows) from earlier loads of the same file type."""
        rk, nk = f"read_b{self.kind}", f"rows_b{self.kind}"
        if self.nbytes and rk in RATE and nk in RATE:
            return RATE[rk] * self.nbytes, int(RATE[nk] * self.nbytes)
        return None

    def _eta(self, share: float) -> str:
        now = time.perf_counter()
        if self.stage == "read" and "read" not in self.done:
            g = self._read_guess()
            if not g:
                return "estimating..."
            read_s, rows = g
            rest = [k for k in KEYS if k not in self.skipped and k != "read"]
            if not all(k in RATE for k in rest):
                return "estimating..."
            left = max(0.0, read_s - (now - self.stage_t0)) + sum(RATE[k] * rows for k in rest)
            return _fmt_secs(left) + " (from file size)"
        todo = [k for k in KEYS if k not in self.skipped and k not in self.done]
        if self.rows and todo and all(k in RATE for k in todo):          # measured stage rates x rows
            left = sum(RATE[k] * self.rows for k in todo)
            left -= min(now - self.stage_t0, RATE.get(self.stage, 0) * self.rows) if self.stage in todo else 0
            return _fmt_secs(left)
        elapsed = now - self.t0
        st_el = now - self.stage_t0
        done_w = sum(WEIGHT[k] for k in self.done if k in WEIGHT and k not in self.skipped)
        if self.rows and self.frac >= 0.1 and st_el >= 1.0 and done_w:   # first load, mid-stage: this stage's own pace
            rest_w = sum(WEIGHT[k] for k in todo if k != self.stage)
            per_w = sum(s for k, s in self.done.items() if k in WEIGHT and k not in self.skipped) / done_w
            stage_total = (self.tick_t - self.stage_t0) / self.frac        # pace up to the engine's last report
            return _fmt_secs(max(stage_total - st_el, 1.0) + per_w * rest_w)
        if self.rows and share >= MIN_FOR_ESTIMATE[0] and elapsed >= MIN_FOR_ESTIMATE[1]:  # first load: extrapolate from time so far
            return _fmt_secs(elapsed * (1 - share) / share)
        return "estimating..."

    def _draw(self) -> None:
        if not self.active:
            return
        share = self._share()
        order = [k for k in KEYS if k not in self.skipped]
        step = order.index(self.stage) + 1 if self.stage in order else len(order)
        rows = f" · {self.rows:,} rows" if self.rows else ""
        self.box.progress(share, text=f"**{NAME.get(self.stage, self.stage)}** · step {step} of {len(order)} · "
                                      f"{share:.0%} done{rows} · {self._eta(share)}")

    # ---------------------------------------------------------------- running a step
    def run(self, stage: str, fn, *args, **kwargs):
        """Run fn(*args, **kwargs); when active, in a worker thread while the bar updates. Errors are raised here."""
        if not self.active:
            return fn(*args, **kwargs)
        self.mark(stage)
        out: dict = {}

        def work():
            try:
                out["v"] = fn(*args, **kwargs)
            except BaseException as e:      # handed back to the page, which shows it as before
                out["e"] = e

        th = threading.Thread(target=work, name=f"argus-load-{stage}", daemon=True)
        th.start()
        while th.is_alive():
            th.join(0.25)
            self._draw()
        if "e" in out:
            self.clear()
            raise out["e"]
        if stage == "clean" and not self.reported:      # build returned without running its body: a cache hit
            self.cached = True
            self.skip("trail", "complaints", "health", "score")
        return out["v"]

    @staticmethod
    def _learn(key: str, value: float) -> None:
        RATE[key] = value if key not in RATE else 0.6 * RATE[key] + 0.4 * value

    def set_rows(self, n: int) -> None:
        self.rows = int(n) if n else None

    def clear(self) -> None:
        if self.active and self.box is not None:
            self.box.empty()

    def finish(self, summary: str, level: str = "success") -> None:
        """Close the last stage, learn the stage rates for next time, and replace the bar with the summary line."""
        self._close_stage()
        st.session_state["lp_key"] = self.key if "#" in self.key else self.key + "#"
        st.session_state["lp_summary"] = summary
        if not self.active:
            return
        if self.rows and not self.cached:
            for k, secs in self.done.items():
                # only stages whose code really ran: engine-reported ones, the quick main-thread steps, and a read
                # long enough not to be a cache hit
                real = k in self.reported or k in ("sheets", "match", "hub") or (k == "read" and secs >= 0.25)
                if k in WEIGHT and k not in self.skipped and real:
                    self._learn(k, secs / self.rows)
            if self.nbytes and "read" in self.done and self.done["read"] >= 0.25:     # file-size rates for the read stage
                self._learn(f"read_b{self.kind}", self.done["read"] / self.nbytes)
                self._learn(f"rows_b{self.kind}", self.rows / self.nbytes)
        took = time.perf_counter() - self.t0
        when = "from cache" if self.cached else f"{took:.1f} s"
        (self.box.success if level == "success" else self.box.warning)(f"{summary} · {when}")
