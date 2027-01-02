"""ARGUS UAT: one run of every automated check, with a dated results file.

1. Demo-sheet checks against the story cards and answer keys (uat_checks.py)
2. Each add-on's own automated tests (pytest)
3. Each screen opened headless (smoke_screens.py)

Usage (from anywhere): python argus/uat/runner/run_all.py
Writes argus/uat/results/UAT_RUN_<date-time>.txt. Synthetic data only; reads, changes no Argus file.
Database steps (maker-checker, audit chain, THEMIS SQL engine) are separate: see TEST_CASES.md, GOV and TH cases.
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
UAT = HERE.parent
REPO = UAT.parent.parent
PY = sys.executable

SUITES = [  # (test case id, add-on, test folder)
    ("DASH-20", "Dashboard", "argus/dashboard/tests"),
    ("CC-01", "Command Center", "argus/command_center/tests"),
    ("HUB-01", "Hub", "argus/hub/tests"),
    ("SCR-01", "Sanctions screening", "argus/screening/tests"),
    ("LEA-01", "LEA requests desk", "argus/lea_desk/tests"),
    ("TM-01", "TM alerts", "argus/tm_alerts/tests"),
    ("SL-01", "Scenario lab and Review desk", "argus/scenario_lab/tests"),
    ("SM-01", "Scenario MI", "argus/scenario_merge/tests"),
    ("MH-01", "MuleHunter parallel run", "argus/mulehunter_parallel/tests"),
    ("DM-00", "Data check and approval", "argus/data_management/tests"),
    ("TH-01", "THEMIS and ATLAS", "themis/tests"),
    ("AE-01", "AEGIS", "aegis/tests"),
    ("ING-03", "District logic", "argus/tests"),
]
SELF_CHECKS = [
    ("SCR-04", "argus/screening/check_screening.py"),
    ("PBI-01", "argus/powerbi/check_powerbi.py"),
    ("ING-01", "argus/ingest/check_ncrp_loader.py"),
    ("ING-02", "argus/app/check_ncrp_analysis.py"),
    ("ING-02", "argus/app/check_district_map.py"),
    ("ML-01", "argus/ml/check_ai_risk_score.py"),
]
SCREENS = [
    ("DASH-18", "argus/dashboard/app.py"), ("CC-02", "argus/command_center/cc_app.py"),
    ("HUB-02", "argus/hub/hub_app.py"), ("SCR-02", "argus/screening/screening_app.py"),
    ("LEA-02", "argus/lea_desk/lea_app.py"), ("TM-02", "argus/tm_alerts/tm_app.py"),
    ("SL-02", "argus/scenario_lab/lab_app.py"), ("SL-02", "argus/scenario_lab/review_desk_app.py"),
    ("SM-02", "argus/scenario_merge/mi_app.py"), ("MH-02", "argus/mulehunter_parallel/mh_app.py"),
    ("DM-17", "argus/data_management/dm_app.py"),
]


def last_line(text):
    lines = [x for x in text.strip().splitlines() if x.strip()]
    return lines[-1].strip() if lines else "(no output)"


out = [f"ARGUS UAT run {datetime.now():%Y-%m-%d %H:%M}  (synthetic data only)", ""]
print(out[0])

print("\n1. Demo-sheet checks")
r = subprocess.run([PY, str(HERE / "uat_checks.py")], cwd=REPO, capture_output=True, text=True)
out += ["1. Demo-sheet checks (details: results/demo_checks.csv)", r.stdout.strip(), ""]
print(r.stdout.strip())

print("\n1b. Data check and approval flow")
if (REPO / "argus" / "data_management").exists():
    r = subprocess.run([PY, str(HERE / "dm_checks.py")], cwd=REPO, capture_output=True, text=True)
    text = r.stdout.strip() or r.stderr.strip()[-500:]
else:
    text = "NOT FOUND (argus/data_management not in the repository yet)"
out += ["1b. Data check and approval flow (details: results/dm_checks.csv)", text, ""]
print(text)

print("\n2. Add-on automated tests")
out.append("2. Add-on automated tests")
for tid, name, folder in SUITES:
    if not (REPO / folder).exists():
        line = f"{tid:8} {name:30} NOT FOUND ({folder})"
    else:
        r = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", folder], cwd=REPO, capture_output=True, text=True)
        line = f"{tid:8} {name:30} {last_line(r.stdout)}"
    out.append(line); print(line)
for tid, script in SELF_CHECKS:
    p = REPO / script
    r = subprocess.run([PY, p.name], cwd=p.parent, capture_output=True, text=True)
    line = f"{tid:8} {script:45} {last_line(r.stdout)}"
    out.append(line); print(line)

print("\n3. Screens opened headless")
out += ["", "3. Screens opened headless"]
for tid, app in SCREENS:
    if not (REPO / app).exists():
        line = f"{tid:8} {app:45} NOT FOUND"
    else:
        r = subprocess.run([PY, str(HERE / "smoke_screens.py"), str(REPO / app)], cwd=REPO, capture_output=True, text=True)
        line = f"{tid:8} {app:45} {last_line(r.stdout)}"
    out.append(line); print(line)

res = UAT / "results"
res.mkdir(exist_ok=True)
f = res / f"UAT_RUN_{datetime.now():%Y%m%d_%H%M}.txt"
f.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"\nSaved: {f}\nCopy each actual result into the Test cases sheet of ARGUS_UAT_workbook.xlsx.")
