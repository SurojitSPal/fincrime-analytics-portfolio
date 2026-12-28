"""Start, check, open and stop the Argus parts for the ARGUS Hub.

- A part's screen is started the same way the dashboard's add-on buttons already do it: the same Python the Hub runs
  in, "python -m streamlit run <file>" on the part's fixed port, in a minimised window named "ARGUS <part> server".
- Stop only touches a program that is listening on that part's port AND is a Streamlit run of that part's file.
  Anything else on the port is left alone and the Hub says so.
- Commands (THEMIS cycle, ATLAS checks, AEGIS self-check) run, and their printed result is shown in the Hub.
- Nothing here reads a data file, and nothing is sent over the network: every address is 127.0.0.1.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from parts import BY_KEY, HERE, HOST, PARTS, REPO, Part

LOCAL = HERE / "local"                      # this laptop's own settings and logs (git ignores it)
LOGS = LOCAL / "logs"
SETTINGS_FILE = LOCAL / "settings.json"
DEFAULTS = {"usual": ["dashboard"], "db_host": "127.0.0.1", "db_port": 5432, "command_timeout_s": 600}
WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000                      # Windows: run a command without a console window


# ------------------------------------------------------------------ settings
def load_settings() -> dict:
    try:
        s = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {**DEFAULTS, **{k: v for k, v in s.items() if k in DEFAULTS}}
    except Exception:  # first run or a damaged file: start from the defaults
        return dict(DEFAULTS)


def save_settings(s: dict) -> None:
    LOCAL.mkdir(parents=True, exist_ok=True)
    clean = {k: s.get(k, v) for k, v in DEFAULTS.items()}
    clean["usual"] = [k for k in clean["usual"] if k in BY_KEY and BY_KEY[k].kind == "web"]
    SETTINGS_FILE.write_text(json.dumps(clean, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ checks
def port_open(port: int, host: str = HOST, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def running(part: Part) -> bool:
    return part.kind == "web" and bool(part.port) and port_open(part.port)


def db_running(settings: dict | None = None) -> bool:
    s = settings or load_settings()
    return port_open(int(s["db_port"]), s["db_host"])


def health(settings: dict | None = None) -> dict:
    """One line each for the Hub's top bar. Never raises."""
    s = settings or load_settings()
    out: dict = {"python": sys.version.split()[0], "env": os.environ.get("CONDA_DEFAULT_ENV", "")}
    try:
        import streamlit
        out["streamlit"] = streamlit.__version__
    except Exception:
        out["streamlit"] = ""
    try:
        import psutil
        vm = psutil.virtual_memory()
        out["ram_total_gb"], out["ram_free_gb"] = round(vm.total / 2**30, 1), round(vm.available / 2**30, 1)
    except Exception:  # psutil is in Anaconda; Miniconda may not have it
        out["ram_total_gb"] = out["ram_free_gb"] = None
    try:
        du = shutil.disk_usage(REPO)
        out["disk_free_gb"] = round(du.free / 2**30, 1)
    except Exception:
        out["disk_free_gb"] = None
    out["db"] = db_running(s)
    out["lists"] = sanctions_lists_date()
    return out


def sanctions_lists_date() -> str | None:
    try:
        src = json.loads((REPO / "argus/screening/data/sources.json").read_text(encoding="utf-8"))
        return src["snapshot_utc"][:10]
    except Exception:
        return None


def lists_age_days() -> float | None:
    d = sanctions_lists_date()
    if not d:
        return None
    try:
        then = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - then).total_seconds() / 86400
    except ValueError:
        return None


# ------------------------------------------------------------------ start / stop
def _streamlit_args(part: Part) -> list[str]:
    args = ["-m", "streamlit", "run", part.target, "--server.port", str(part.port), "--server.address", HOST,
            "--server.headless", "true", "--browser.gatherUsageStats", "false"]
    if part.app_args:
        args += ["--", *part.app_args]
    return args


def start(part: Part, wait_s: float = 45.0) -> tuple[bool, str]:
    if part.kind != "web":
        return False, f"{part.name} is not a screen."
    if running(part):
        return True, f"{part.name} is already running."
    if not part.installed():
        return False, part.note or f"{part.name} is not installed on this computer."
    if part.needs_db and not db_running():
        return False, "The THEMIS database is not running. Start PostgreSQL, then try again."
    LOGS.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"{part.key}.log"
    args = _streamlit_args(part)
    if WIN:
        quoted = " ".join(f'"{a}"' if " " in a else a for a in args)
        cmd = f'start "ARGUS {part.name} server" /min cmd /c ""{sys.executable}" {quoted} > "{log}" 2>&1"'
        subprocess.Popen(cmd, shell=True, cwd=str(part.cwd))
    else:
        with open(log, "w", encoding="utf-8") as fh:
            subprocess.Popen([sys.executable, *args], cwd=str(part.cwd), stdout=fh, stderr=subprocess.STDOUT,
                             start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running(part):
            return True, f"{part.name} started."
        time.sleep(0.5)
    return False, f"{part.name} did not start within {int(wait_s)} seconds. " + last_log_line(part)


def last_log_line(part: Part) -> str:
    try:
        lines = [x for x in (LOGS / f"{part.key}.log").read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        return f"Last line of its log: {lines[-1][:200]}" if lines else "Its log is empty."
    except OSError:
        return "No log was written."


def _listener_pid(port: int) -> int | None:
    try:
        import psutil
        for c in psutil.net_connections(kind="tcp"):
            if c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN and c.pid:
                return c.pid
    except Exception:  # no psutil, or not allowed to list: fall back below
        pass
    if WIN:
        try:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
            for line in out.splitlines():
                bits = line.split()
                if len(bits) >= 5 and bits[1].endswith(f":{port}") and bits[3].upper() == "LISTENING":
                    return int(bits[4])
        except Exception:
            return None
    return None


def _cmdline(pid: int) -> str:
    try:
        import psutil
        return " ".join(psutil.Process(pid).cmdline())
    except Exception:
        pass
    if WIN:
        try:
            out = subprocess.run(["wmic", "process", "where", f"ProcessId={pid}", "get", "CommandLine"],
                                 capture_output=True, text=True, creationflags=NO_WINDOW).stdout
            return out
        except Exception:
            return ""
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def stop(part: Part, wait_s: float = 10.0) -> tuple[bool, str]:
    if not running(part):
        return True, f"{part.name} is not running."
    pid = _listener_pid(part.port)
    if pid is None:
        return False, f"Could not find which program runs {part.name}. Close its window, \"ARGUS {part.name} server\", on the taskbar."
    cl = _cmdline(pid).replace("\\", "/")
    if "streamlit" not in cl or Path(part.target).name not in cl:
        return False, f"Something else is using port {part.port}, so the Hub left it alone."
    try:
        if WIN:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
        else:
            os.kill(pid, signal.SIGTERM)
    except Exception as e:
        return False, f"Could not stop {part.name}: {e}"
    end = time.time() + wait_s
    while time.time() < end:
        if not running(part):
            return True, f"{part.name} stopped."
        time.sleep(0.3)
    return False, f"{part.name} is still running. Close its window on the taskbar."


def start_usual(settings: dict | None = None) -> list[tuple[str, bool, str]]:
    s = settings or load_settings()
    out = []
    for key in s["usual"]:
        p = BY_KEY.get(key)
        if p and p.kind == "web" and p.installed():
            ok, msg = start(p)
            out.append((p.name, ok, msg))
    return out


def stop_all() -> list[tuple[str, bool, str]]:
    return [(p.name, *stop(p)) for p in PARTS if p.kind == "web" and running(p)]


# ------------------------------------------------------------------ commands and files
def run_command(part: Part, module_args: tuple[str, ...], timeout_s: int | None = None) -> tuple[bool, str]:
    if part.kind != "cmd":
        return False, f"{part.name} has no commands."
    if not part.installed():
        return False, part.note or f"{part.name} is not installed on this computer."
    if part.needs_db and not db_running():
        return False, "The THEMIS database is not running. Start PostgreSQL, then try again."
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    try:
        r = subprocess.run([sys.executable, "-m", *module_args], cwd=str(part.cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=timeout_s or load_settings()["command_timeout_s"],
                           creationflags=NO_WINDOW if WIN else 0)
    except subprocess.TimeoutExpired:
        return False, "It took too long and was stopped."
    text = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
    return r.returncode == 0, text.strip()[-20000:] or "(no output)"


def open_file(path: Path) -> tuple[bool, str]:
    """Open a file in its own Windows program (Power BI launcher, Excel, a guide)."""
    if not path.exists():
        return False, f"Not found: {path.relative_to(REPO) if path.is_relative_to(REPO) else path.name}"
    if not WIN:
        return False, "This opens on Windows only."
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]  (Windows only)
        return True, f"Opening {path.name}."
    except OSError as e:
        return False, f"Windows could not open {path.name}: {e}"
