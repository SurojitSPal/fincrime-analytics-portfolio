"""Tests for the ARGUS Hub. Fictional set-up only: they read no data file and use 127.0.0.1 only."""
from __future__ import annotations

import ast
import io
import json
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

HUB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HUB))
import control as C        # noqa: E402
import movepack as M       # noqa: E402
import parts as P          # noqa: E402

REPO = P.REPO


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def local_tmp(tmp_path, monkeypatch):
    """Keep settings and logs out of the real argus/hub/local folder."""
    monkeypatch.setattr(C, "LOCAL", tmp_path / "local")
    monkeypatch.setattr(C, "LOGS", tmp_path / "local" / "logs")
    monkeypatch.setattr(C, "SETTINGS_FILE", tmp_path / "local" / "settings.json")
    yield


# ------------------------------------------------------------------ the list of parts
def test_ports_unique_and_fixed():
    assert P.ports_are_unique()
    want = {"dashboard": 8765, "lab": 8766, "desk": 8767, "screening": 8768, "agent": 8769, "themis": 8770,
            "aegis": 8771, "tm": 8772, "command_center": 8773, "lea": 8774}
    assert {k: P.BY_KEY[k].port for k in want} == want
    assert P.HUB_PORT == 8760


def test_ports_match_command_center_list():
    sys.path.insert(0, str(REPO / "argus" / "command_center"))
    import addons as A
    same = {"dashboard": "dashboard", "tm": "tm", "lab": "lab", "desk": "desk", "screening": "screening",
            "agent": "agent", "lea": "lea", "themis": "themis", "aegis": "aegis"}
    for ours, theirs in same.items():
        assert P.BY_KEY[ours].port == A.BY_KEY[theirs].port, ours


def test_repo_parts_are_found():
    """Everything that ships in the public repo is found by its relative path (no laptop path anywhere)."""
    for k in ("dashboard", "command_center", "screening", "lea", "tm", "desk", "lab", "aegis", "aegis_check",
              "themis", "themis_run", "atlas", "powerbi"):
        assert P.BY_KEY[k].installed(), k
    src = (HUB / "parts.py").read_text(encoding="utf-8") + (HUB / "control.py").read_text(encoding="utf-8")
    assert "C:\\" not in src and "Users\\" not in src and "Documents" not in src


def test_groups_cover_every_part():
    keys = {g[0] for g in P.GROUPS}
    assert all(p.group in keys for p in P.PARTS)
    assert all(p.kind in {"web", "cmd", "file"} for p in P.PARTS)
    assert all(p.commands for p in P.PARTS if p.kind == "cmd")


# ------------------------------------------------------------------ settings
def test_settings_roundtrip_drops_unknown_parts():
    s = C.load_settings()
    assert s["usual"] == ["dashboard"]
    C.save_settings({**s, "usual": ["dashboard", "nope", "atlas", "lea"]})
    assert C.load_settings()["usual"] == ["dashboard", "lea"]       # atlas is a command, not a screen


# ------------------------------------------------------------------ start, stop, commands
def test_start_open_stop_a_real_part():
    p = P.BY_KEY["lea"]
    if C.running(p):
        pytest.skip("port 8774 busy")
    ok, msg = C.start(p, wait_s=60)
    assert ok, msg
    try:
        assert C.running(p)
        ok2, msg2 = C.start(p)
        assert ok2 and "already" in msg2
    finally:
        ok3, msg3 = C.stop(p)
    assert ok3, msg3
    assert not C.running(p)


def test_stop_leaves_other_programs_alone():
    port = free_port()
    fake = replace(P.BY_KEY["lea"], key="fake", port=port)
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            if C.port_open(port):
                break
            time.sleep(0.1)
        ok, msg = C.stop(fake)
        assert not ok and "left it alone" in msg
        assert srv.poll() is None                  # still running
    finally:
        srv.terminate()


def test_database_parts_wait_for_the_database(monkeypatch):
    C.save_settings({**C.DEFAULTS, "db_port": free_port()})
    ok, msg = C.start(P.BY_KEY["themis"])
    assert not ok and "database" in msg
    ok, msg = C.run_command(P.BY_KEY["atlas"], ("atlas.run_atlas",))
    assert not ok and "database" in msg


def test_run_command_shows_output():
    fake = P.Part("t", "Test command", "x", "signoff", "", "cmd", ".", "argus/hub/parts.py",
                  commands=(("Python version", ("platform",)),))
    ok, out = C.run_command(fake, ("platform",), timeout_s=60)
    assert ok and out


def test_not_installed_part_says_so():
    ghost = replace(P.BY_KEY["agent"], target="not_here.py")
    ok, msg = C.start(ghost)
    assert not ok and "Not installed" in msg


def test_health_never_raises():
    h = C.health()
    assert set(h) >= {"python", "streamlit", "ram_free_gb", "disk_free_gb", "db", "lists"}


# ------------------------------------------------------------------ move pack
@pytest.mark.parametrize("rel,ok", [
    ("aegis_data/approvals.sqlite", True),
    ("argus/scenario_lab/dispositions/dispositions.jsonl", True),
    ("argus/screening/data/review_log.csv", True),
    ("argus/hub/local/settings.json", True),
    ("argus/dashboard/excel_cache/abc/sheet1.csv", False),
    ("argus/scenario_lab/qc/upload.xlsx", False),
    ("argus/tm_alerts/exports/ncrp_dump.csv", False),
    ("argus/tm_alerts/exports/real_cases.json", False),
    ("argus/dashboard/app.py", False),
    ("../outside.txt", False),
    ("/etc/passwd", False),
    ("argus/scenario_lab/qc/../../dashboard/app.py", False),
])
def test_move_pack_rules(rel, ok):
    assert M.allowed(rel) is ok


def fake_repo(root: Path) -> Path:
    files = {
        "aegis_data/audit.jsonl": "{}",
        "argus/scenario_lab/dispositions/dispositions.jsonl": "{}",
        "argus/scenario_lab/qc/oops.xlsx": "x",
        "argus/dashboard/excel_cache/k/s.csv": "real",
        "argus/hub/local/settings.json": "{}",
        "argus/tm_alerts/state/ncrp_notes.txt": "x",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_make_and_restore_move_pack(tmp_path):
    old = fake_repo(tmp_path / "old")
    path, msg = M.make(old, tmp_path / "packs")
    assert path and path.exists(), msg
    names = set(zipfile.ZipFile(path).namelist())
    assert names == {M.MANIFEST, "aegis_data/audit.jsonl", "argus/scenario_lab/dispositions/dispositions.jsonl",
                     "argus/hub/local/settings.json"}
    assert "left out" in msg                       # the xlsx and the ncrp-named file in kept folders
    new = tmp_path / "new"
    (new / "aegis_data").mkdir(parents=True)
    (new / "aegis_data" / "audit.jsonl").write_text("older", encoding="utf-8")
    out = M.restore(path.read_bytes(), new, tmp_path / "bk")
    assert "Restored 3" in out and "kept" in out
    assert (new / "aegis_data" / "audit.jsonl").read_text(encoding="utf-8") == "{}"
    assert list((tmp_path / "bk").rglob("audit.jsonl"))[0].read_text(encoding="utf-8") == "older"


def test_restore_refuses_bad_entries(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(M.MANIFEST, "{}")
        z.writestr("../evil.txt", "x")
        z.writestr("argus/scenario_lab/qc/data.xlsx", "x")
        z.writestr("argus/dashboard/app.py", "x")
        z.writestr("aegis_data/ok.jsonl", "{}")
    new = tmp_path / "new"
    new.mkdir()
    out = M.restore(buf.getvalue(), new, tmp_path / "bk")
    assert "Restored 1" in out and "Refused 3" in out
    assert not (tmp_path / "evil.txt").exists() and not (new / "argus").exists()


def test_restore_needs_a_move_pack():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("aegis_data/x.jsonl", "{}")
    with pytest.raises(ValueError):
        M.check(buf.getvalue())


# ------------------------------------------------------------------ dashboard link
def _without_block(code: str, name: str) -> str:
    """The add-on strip without one add-on's button block, whatever the button is labelled today."""
    start = code.find(f"\n    if {name}.installed():\n")
    if start < 0:
        return code
    end = code.find("\n    if ", start + 1)
    return (code[:start] + (code[end:] if end >= 0 else "")).rstrip() + "\n"


def _unlink_hub(mod, argus: Path) -> None:
    """Take the Hub's own additions back out of a copied dashboard (no-op on one that was never linked)."""
    strip, addons = argus / "dashboard" / "addon_strip.py", argus / "command_center" / "addons.py"
    s = strip.read_text(encoding="utf-8")
    s = s.replace(mod.STRIP_IMPORT_AFTER + mod.STRIP_IMPORT, mod.STRIP_IMPORT_AFTER).replace(mod.STRIP_ENTRY_NEW, mod.STRIP_ENTRY_OLD)
    strip.write_text(_without_block(s, "HUB"), encoding="utf-8")
    addons.write_text(addons.read_text(encoding="utf-8").replace(mod.ADDON_LINE, ""), encoding="utf-8")
    (argus / "dashboard" / "hub_link.py").unlink(missing_ok=True)


def test_link_and_undo_dashboard(tmp_path):
    sys.path.insert(0, str(HUB / "install"))
    import link_dashboard as L
    argus = tmp_path / "argus"
    shutil.copytree(REPO / "argus" / "dashboard", argus / "dashboard", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    shutil.copytree(REPO / "argus" / "command_center", argus / "command_center", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    _unlink_hub(L, argus)       # the real dashboard may already be linked: test on an unlinked copy
    before = {p: (argus / p).read_bytes() for p in ("dashboard/addon_strip.py", "command_center/addons.py", "dashboard/ARGUS_Dashboard.bat")}
    bk = tmp_path / "bk"
    assert L.link(argus, bk).startswith("Linked")
    strip = (argus / "dashboard/addon_strip.py").read_text(encoding="utf-8")
    ast.parse(strip)
    assert "import hub_link as HUB" in strip and '("ARGUS Hub", HUB.installed())' in strip and '"🧭 ARGUS Hub"' in strip
    ast.parse((argus / "command_center/addons.py").read_text(encoding="utf-8"))
    assert '"hub"' in (argus / "command_center/addons.py").read_text(encoding="utf-8")
    assert (argus / "dashboard/hub_link.py").exists()
    assert (argus / "dashboard/ARGUS_Dashboard.bat").read_bytes() == before["dashboard/ARGUS_Dashboard.bat"]
    assert L.link(argus, bk).startswith("Already linked")
    assert L.undo(argus, bk).startswith("Undone")
    assert {p: (argus / p).read_bytes() for p in before} == before
    assert not (argus / "dashboard/hub_link.py").exists()


# ------------------------------------------------------------------ the Hub screen
def test_hub_screen_loads():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HUB / "hub_app.py"), default_timeout=60).run()
    assert not at.exception
    heads = " ".join(m.value for m in at.markdown)
    for _, title, _ in P.GROUPS:
        assert title in heads
    labels = [b.label for b in at.button]
    assert "▶ Start my usual set" in labels and "Make move pack" in labels
    assert sum(1 for b in at.button if b.label == "Start") >= 8
    assert any(b.label == "Run the tuning cycle" for b in at.button)
