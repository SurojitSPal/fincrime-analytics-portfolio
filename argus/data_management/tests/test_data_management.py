import csv
import io
import os
import secrets
from dataclasses import replace
from types import SimpleNamespace
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

import core
import dictionary
import approval as A
import fix
import issues
import lineage
import marked
import popup
import quality
from conftest import TODAY

KEY = pd.read_csv(core.SAMPLE / "planted_errors.csv")


def rows(rule):
    return set(KEY.loc[KEY.rule_id == rule, "data_row"] - 1)


def small(records, name="t.csv"):
    return core.load(name, pd.DataFrame(records).to_csv(index=False).encode())


@pytest.mark.parametrize("rule", sorted(KEY.rule_id.unique()))
def test_every_planted_error_is_caught_and_nothing_else(results, rule):
    assert set(results[rule].rows) == rows(rule)


def test_dimensions_and_no_single_score(results):
    t = quality.by_dimension(list(results.values())).set_index("Dimension")
    assert list(t.index) == quality.DIMENSIONS
    assert len(t) == 8 and "Accuracy" not in t.index and (t["Rules run"] > 0).all()   # no card with nothing to run
    for d in ("Completeness", "Uniqueness", "Validity", "Consistency", "Integrity"):
        assert t.loc[d, "Result"] == "FAIL"


def test_what_cannot_be_tested(results):
    assert [w for w, _ in quality.not_testable(list(results.values()))] == ["Accuracy"]
    f = small([{"Complaint ID": "C1", "Account No": "111122223333", "Amount": "500"}])
    rs = quality.run_rules(f)
    listed = dict(quality.not_testable(rs))
    assert set(listed) == {"Accuracy"} | {f"{r.rule_id}: {r.rule}" for r in rs if not r.tests}
    assert len(listed) > 1 and all(listed.values())


def test_reconciliation_counts_each_row_once(messy):
    t = quality.reconcile(messy).set_index("Group")
    assert t.drop("Total in file").Rows.sum() == t.loc["Total in file", "Rows"] == len(messy.df)
    assert t.drop("Total in file").Amount.sum() == pytest.approx(t.loc["Total in file", "Amount"])


def test_split_lines_are_not_errors():
    base = {"Acknowledgement No.": "SYN1", "Account Number": "99990001", "Layers": "1", "Transaction Id / UTR Number": "U1"}
    f = small([{**base, "Transaction Amount": "500", "Money transfer TO Account": "99990002", "Money transfer TO Amount": "200"},
               {**base, "Transaction Amount": "", "Money transfer TO Account": "99990003", "Money transfer TO Amount": "300"}])
    r = {x.rule_id: x for x in quality.run_rules(f, TODAY)}
    assert not r["DQ03"].rows and not r["DQ08"].rows
    assert quality.reconcile(f).set_index("Group").loc["Split line, onward amount only", "Rows"] == 1


def test_missing_column_is_not_tested_not_passed():
    f = small([{"Acknowledgement No.": "SYN1", "Account Number": "1", "Transaction Amount": "5"}])
    r = {x.rule_id: x for x in quality.run_rules(f, TODAY)}
    assert r["DQ13"].verdict == "NOT TESTED"


def test_original_is_never_changed_and_blanks_stay_blank(messy):
    before = messy.df.copy()
    out, changes = fix.apply(messy, list(fix.STEPS))
    pd.testing.assert_frame_equal(messy.df, before)
    acc = messy.mapping["to_account"]
    kept = messy.df.index[~messy.df.astype(str).duplicated()]
    assert all(out.loc[i, acc] == "" or core.is_blank(out.loc[i, acc]) for i in kept if core.is_blank(messy.df.loc[i, acc]))
    assert len(out) == len(messy.df) - len(rows("DQ07"))
    assert set(changes.columns) == {"Data row", "Column", "Before", "After", "Step"}


def test_leading_zeros_are_left_for_a_person(messy):
    out, _ = fix.apply(messy, list(fix.STEPS))
    assert out[messy.mapping["to_account"]].astype(str).str.startswith("000").any()


def test_fixing_spaces_reveals_a_hidden_hub(messy):
    out, _ = fix.apply(messy, list(fix.STEPS))
    ba = fix.before_after(messy, out, TODAY)
    assert "99994000000014" in ba["hubs_new"]
    assert not ba["hubs_gone"]
    assert ba["failed_after"] < ba["failed_before"]


def test_csv_download_cannot_run_formulas():
    assert b"'=1+1" in fix.csv_bytes(pd.DataFrame({"a": ["=1+1"]}))


def test_issue_closes_only_when_rule_passes_with_a_note(messy, results):
    res = list(results.values())
    today = date(2026, 12, 31)
    opened = issues.raise_from(messy, res, today)
    assert opened == sum(r.verdict == "FAIL" for r in res)
    assert issues.raise_from(messy, res, today) == 0
    log = issues.load()
    dq07 = log[log.rule_id == "DQ07"].copy()
    assert dq07.iloc[0].due_date == "2027-01-02"
    dq07["status"] = "Closed"
    dq07["fix_note"] = "duplicates removed at export"
    assert issues.update(dq07, messy, res)          # refused: still failing
    assert issues.load().set_index("rule_id").loc["DQ07", "status"] == "Open"
    out, _ = fix.apply(messy, list(fix.STEPS))
    cleaned = core.load("ARGUS_demo_09_messy_cleaned.csv", fix.csv_bytes(out))
    again = quality.run_rules(cleaned, TODAY)
    no_note = dq07.copy()
    no_note["fix_note"] = ""
    assert issues.update(no_note, cleaned, again)    # refused: nothing written
    assert issues.update(dq07, cleaned, again) == []
    row = issues.load().set_index("rule_id").loc["DQ07"]
    assert row.status == "Closed" and "DQ07 passed" in row.closure_evidence


def test_lineage_ranks_score_defects_first(messy, results):
    _, hubs = core.detection(messy.df, messy.mapping)
    t = lineage.impact(messy, list(results.values()), hubs)
    assert t.iloc[0].Rule == "DQ14"
    assert list(t["Score signals affected"] == "None") == sorted(t["Score signals affected"] == "None")


def test_dictionary_marks_critical_elements_and_keeps_edits(messy):
    t = dictionary.build(messy, quality.load_rules())
    assert len(t) == len(messy.df.columns)
    crit = set(t[t.critical == "Yes"].field)
    assert {"to_account", "amount", "timestamp", "complaint_id"} <= crit
    t.loc[t.field == "ifsc", "critical"] = "Yes"
    dictionary.save(t)
    assert dictionary.build(messy, quality.load_rules()).set_index("field").loc["ifsc", "critical"] == "Yes"
    assert dictionary.excel(t)[:2] == b"PK"


def test_screen_values_are_masked(messy):
    prof = quality.profile(messy).set_index("Column")
    assert prof.loc[messy.mapping["to_account"], "Most common"].startswith("••••")


def test_demo_sheet_is_synthetic(messy):
    acc = messy.col("to_account").map(core.text)
    assert acc[acc != ""].str.replace(" ", "").str.lstrip("0").str.startswith("9999").all()
    assert messy.col("complaint_id").map(core.text).str.startswith("SYN").all()


def test_every_cell_address_points_at_the_value_in_the_csv(messy, results):
    raw = list(csv.reader((core.SAMPLE / "ARGUS_demo_09_messy.csv").open(encoding="utf-8-sig", newline="")))
    loc = quality.locations(messy, list(results.values()))
    assert len(loc) > 20
    within = set(loc[loc["Control result"] == "within pass mark"].Control)
    assert {"DQ05", "DQ13", "DQ19"} <= within          # exceptions under a passing control are listed too
    for r in loc[loc["Column name"] != "(whole row)"].to_dict("records"):
        row, col = coordinate_from_string(r["Cell"])[1], column_index_from_string(coordinate_from_string(r["Cell"])[0])
        value = raw[row - 1][col - 1]
        assert (value or "(blank)") == r["Value"] or (not value.strip() and r["Value"] == "(blank)"), r
    repeats = loc[loc.Control == "DQ07"]
    for r in repeats.to_dict("records"):
        first = int(r["Value"].split()[-1])
        assert raw[r["Row"] - 1] == raw[first - 1]


def test_addresses_survive_blank_lines_offset_headers_and_other_sheets():
    header = ["Acknowledgement No.", "Account Number", "Transaction Amount"]
    text = "Report title,,\n\n" + ",".join(header) + "\nSYN1,99990001,5\n\n,,\nSYN2,,7\n"
    f = core.load("t.csv", text.encode())
    loc = quality.locations(f, quality.run_rules(f, TODAY))
    assert "B7" in set(loc[loc.Control == "DQ02"].Cell)          # line 7 of the file, as Excel shows it
    wb = Workbook()
    wb.active.title = "About"
    ws = wb.create_sheet("Data")
    ws.append(["Some title"])
    ws.append([])
    ws.append([None] + header)
    ws.append([None, "SYN1", "99990001", 5])
    ws.append([])
    ws.append([None, "SYN2", None, 7])
    buf = io.BytesIO()
    wb.save(buf)
    g = core.load("t.xlsx", buf.getvalue())
    loc = quality.locations(g, quality.run_rules(g, TODAY))
    cell = loc[loc.Control == "DQ02"].Cell.iloc[0]
    assert (g.sheet, cell) == ("Data", "C6") and ws[cell].value is None and ws["B6"].value == "SYN2"


def test_control_table_gap_and_rows_to_fix(results):
    t = quality.control_table(list(results.values())).set_index("Control")
    r = t.loc["DQ02"]
    assert r["Result"] == "FAIL" and r["Gap (points)"] == pytest.approx(round(99 - results["DQ02"].pass_pct, 1))
    assert r["Rows to fix to pass"] == 4 - int(results["DQ02"].tests * 0.01)
    assert t.loc["DQ07", "Rows to fix to pass"] == t.loc["DQ07", "Rows failed"]
    assert t.loc["DQ05", "Gap (points)"] == 0 and t.loc["DQ05", "Rows to fix to pass"] == 0


def test_failed_boxes_list_their_controls(results):
    rs = list(results.values())
    html_ = popup.band_html(rs)
    assert "\n" not in html_                                    # Markdown must pass it through as one HTML block
    boxes = html_.split('<div class="kb-i fh"')[1:]
    assert len(boxes) == 3
    for box, severity in zip(boxes, ("high", "medium", "low")):
        mine = [r for r in rs if r.severity == severity]
        tested = [r for r in mine if r.verdict != "NOT TESTED"]
        line = f"{sum(r.verdict == 'PASS' for r in tested)} of {len(tested)} passed"
        assert popup.passed_line(rs, severity).startswith(line) and box.count(line) == 2      # on the box and the pop-up
        assert f'<div class="kb-v">{sum(r.verdict == "FAIL" for r in mine)}</div>' in box    # big number stays failures
        for r in rs:
            assert box.count(f"<span>{r.rule_id}</span>") == (r.severity == severity)


def test_failed_box_escapes_text_and_counts_not_tested_apart():
    bad = quality.Result("DQ99", "<script>x</script>\n\nsecond & line", "Validity", ["a"], "high", 100.0, "", tests=0)
    out = popup.band_html([bad])
    assert "<script>" not in out and "&lt;script&gt;x&lt;/script&gt; second &amp; line" in out and "\n" not in out
    assert popup.passed_line([bad], "high") == "none tested, 1 not tested"


def test_marked_copy_colours_and_links_the_failing_cells(messy, results):
    res = list(results.values())
    loc = quality.locations(messy, res)
    wb = load_workbook(io.BytesIO(marked.workbook(messy, loc, quality.control_table(res))))
    assert wb.sheetnames == ["Failures", "Controls", "Data"]
    first = loc[loc["Column name"] != "(whole row)"].iloc[0]
    assert wb["Data"][first.Cell].fill.fgColor.rgb.endswith(("FF9A9A", "FFD97A", "D9D9D9"))
    assert wb["Failures"]["D2"].hyperlink.location == f"'Data'!{wb['Failures']['D2'].value}"


def test_marked_copy_keeps_formula_text_as_text():
    f = small([{"Acknowledgement No.": "SYN1", "Account Number": "=1+1", "Transaction Amount": "x"}])
    res = quality.run_rules(f, TODAY)
    wb = load_workbook(io.BytesIO(marked.workbook(f, quality.locations(f, res), quality.control_table(res))))
    assert wb["Data"]["B2"].data_type == "s"


def linked_copy(tmp_path):
    """A copy of the dashboard and this pane, with the data check linked in, as on the laptop."""
    skip = shutil.ignore_patterns("tests", "__pycache__", "state", ".pytest_cache")
    shutil.copytree(core.HERE.parent / "dashboard", tmp_path / "dashboard", ignore=skip)
    shutil.copytree(core.HERE, tmp_path / "data_management", ignore=skip)
    sys.path.insert(0, str(core.HERE / "install"))
    import link_dashboard as L
    L.undo(tmp_path / "dashboard")                 # the copy starts unlinked, also after Link_Dashboard has been run
    return L, tmp_path / "dashboard"


def test_dashboard_link_and_undo(tmp_path):
    L, dash = linked_copy(tmp_path)
    original = (dash / "app.py").read_text(encoding="utf-8")
    assert L.link(dash, tmp_path / "backup").startswith("Linked")
    text = (dash / "app.py").read_text(encoding="utf-8")
    assert text.index("data_gate_link.run(") < text.index("mapping_json = json.dumps(")
    assert L.link(dash, tmp_path / "backup").startswith("Already")
    L.undo(dash)
    assert (dash / "app.py").read_text(encoding="utf-8") == original


def test_flow_maker_checker_then_dashboard(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    L, dash = linked_copy(tmp_path)
    L.link(dash, tmp_path / "backup")
    monkeypatch.delenv("ARGUS_SKIP_DATA_CHECK", raising=False)
    monkeypatch.setenv("ARGUS_TEST_FILE", str(core.SAMPLE / "ARGUS_demo_09_messy.csv"))
    monkeypatch.syspath_prepend(str(dash))
    at = AppTest.from_file(str(dash / "app.py"), default_timeout=300).run()
    tile = lambda: any("Probable hubs in view" in m.value for m in at.markdown)
    button = lambda key: next(b for b in at.button if b.key == key)
    has = lambda key: any(b.key == key for b in at.button)
    stage = lambda: at.session_state["dg_gate"]["stage"]
    codes = {u: secrets.token_hex(8) for u in A.users()}          # throwaway, made for this run only

    def sign_in(user):
        if has("dm_out"):
            button("dm_out").click().run()
        at.selectbox(key="dm_uid").set_value(user).run()
        at.text_input(key=f"dm_code_{user}").input(codes[user])
        assert at.text_input(key=f"dm_code_{user}").form_id == button("dm_in").form_id != ""   # Enter signs in
        button("dm_in").click().run()
        assert not at.exception and at.session_state["dm_user"] == user

    assert not at.exception and stage() == 1 and not tile()
    button("dg_to_2").click().run()
    assert not at.exception and stage() == 2 and len(at.tabs) == 5 and not tile()
    assert button("dg_to_3").disabled and not has("dm_send_fix")          # nobody signed in

    sign_in("analyst1")
    at.text_input(key="dm_why_fix").input("Standard cleaning checked against the source file")
    button("dm_send_fix").click().run()
    at.text_area(key="dg_reason").input("Source cannot supply these")
    button("dg_ask").click().run()                                          # too short: nothing is sent
    assert any("at least 50 characters. This one has 26." in e.value for e in at.error)
    assert any(c.value.startswith("26 of 50 characters: 24 more needed") for c in at.caption)
    assert not any(r["kind"] == "continue" for r in A.requests()) and button("dg_to_3").disabled
    at.text_area(key="dg_reason").input("Source cannot supply these fields this week; raised with the source team")
    button("dg_ask").click().run()
    reqs = A.requests()
    fixes = [r for r in reqs if r["kind"] == "fix"]
    go = next(r for r in reqs if r["kind"] == "continue")
    assert len(fixes) > 2 and all(r["status"] == "Pending" for r in reqs) and button("dg_to_3").disabled
    assert not any(has(f"dm_yes_{r['id']}") for r in reqs)                  # no deciding your own

    sign_in("supervisor1")
    assert not has(f"dm_yes_{go['id']}")
    button(f"dm_no_{fixes[0]['id']}").click().run()                        # rejecting needs a comment
    assert any("why" in e.value for e in at.error) and A.requests()[0]["status"] == "Pending"
    at.text_input(key=f"dm_c_{fixes[0]['id']}").input("Check these with the branch first")
    button(f"dm_no_{fixes[0]['id']}").click().run()
    at.text_input(key=f"dm_c_{fixes[1]['id']}").input("Redo this one against the latest statement")
    button(f"dm_back_{fixes[1]['id']}").click().run()
    for r in fixes[2:]:
        button(f"dm_yes_{r['id']}").click().run()
        assert not at.exception
    assert [r["status"] for r in A.requests() if r["kind"] == "fix"] == ["Rejected", "Returned"] + ["Approved"] * (len(fixes) - 2)
    assert not any(b.key in ("dg_to_2", "dg_to_3", "dm_send_fix", "dm_send_cell") for b in at.button)  # approval screen only
    sign_in("senior1")
    assert has(f"dm_yes_{go['id']}")
    button(f"dm_yes_{go['id']}").click().run()
    assert not at.exception
    assert any("Summary for the second line" in m.value for m in at.markdown)
    button("dm_draw").click().run()
    drawn = next(b.key for b in at.button if str(b.key).startswith("dm_ok_"))
    button(drawn).click().run()
    assert not at.exception and any(e["event"] == "SAMPLE TESTED" for e in A.read_log())

    button("dm_out").click().run()                                   # back on the analyst's screen
    assert stage() == 2 and not button("dg_to_3").disabled
    button("dg_to_3").click().run()
    assert not at.exception and stage() == 3 and tile()
    assert any("Modified data" in w.value and "approved by Supervisor" in w.value for w in at.warning)
    assert any("modified data, approved by supervisor1" in m.value for m in at.markdown)
    log = pd.read_csv(Path(os.environ["ARGUS_DM_STATE"]) / "issues.csv", keep_default_na=False)
    assert len(log) and log[log.continue_reason != ""].continue_reason.str.startswith("Source cannot supply").all()
    assert not A.verify()
    button("dg_back").click().run()
    assert stage() == 1


def test_demo_button_goes_through_the_check(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    L, dash = linked_copy(tmp_path)
    shutil.copytree(core.HERE.parent / "data", tmp_path / "data")
    L.link(dash, tmp_path / "backup")
    monkeypatch.delenv("ARGUS_SKIP_DATA_CHECK", raising=False)
    monkeypatch.delenv("ARGUS_TEST_FILE", raising=False)
    monkeypatch.syspath_prepend(str(dash))
    at = AppTest.from_file(str(dash / "app.py"), default_timeout=180).run()
    next(b for b in at.button if b.label == "Demo").click().run()
    assert not at.exception and at.session_state["dg_gate"]["stage"] == 1


# ------------------------------------------------------------------ maker and checker

@pytest.mark.parametrize("severity", ["low", "high"])
def test_going_on_needs_a_reason_of_50_characters(messy, severity):
    people()
    failing = [fake("DQ21" if severity == "low" else "DQ02", severity)]
    send = A.log_reason if severity == "low" else A.propose_continue
    for short in ("", "Known export problem", "x" * 49, "   " + "x" * 49 + "   ", "short" + " " * 60 + "padded"):
        with pytest.raises(A.Refused, match="at least 50 characters"):
            send("analyst1", messy, failing, short)
    assert A.noted(messy, failing) is None and A.requests() == []
    assert not any(e["event"] == "REASON LOGGED" for e in A.read_log())
    send("analyst1", messy, failing, "  " + "x" * 50 + "  ")
    stored = [e for e in A.read_log() if e["event"] in ("REASON LOGGED", "PROPOSED")]
    assert len(stored) == 1


def test_other_reasons_keep_their_own_minimum(messy):
    people()
    i, column, _ = a_cell(messy)
    assert A.propose_cell("analyst1", messy, i, column, "1", "Branch mail on file")


PDF = b"%PDF-1.4\nmade-up branch letter for the demo\n"


def test_supporting_document_is_kept_named_and_fingerprinted(messy):
    people()
    i, column, _ = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "1", "Branch mail on file", ("C:\\mail\\=branch letter.PDF", PDF))
    r = A.requests()[0]
    assert r["evidence"]["name"] == "branch letter.pdf" and r["evidence"]["size"] == len(PDF)
    assert A.evidence_bytes(rid, r["evidence"]) == PDF and (core.STATE / "evidence" / f"{rid}.pdf").exists()
    assert "branch letter.pdf (SHA-256 " in " ".join(A.trace()["Supporting document"])
    A.decide("supervisor1", rid, True, copy=messy)
    assert A.current(messy)[1][0]["evidence"] == r["evidence"] and not A.verify()


def test_changed_or_removed_document_cannot_be_accepted(messy):
    people()
    i, column, _ = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "1", "Branch mail on file", ("letter.pdf", PDF))
    path = core.STATE / "evidence" / f"{rid}.pdf"
    path.write_bytes(PDF + b"edited later")
    r = A.requests()[0]
    assert A.evidence_bytes(rid, r["evidence"]) is None and "CHANGED" in A.evidence_state(rid, r["evidence"])
    with pytest.raises(A.Refused, match="supporting document"):
        A.decide("supervisor1", rid, True, copy=messy)
    path.unlink()
    with pytest.raises(A.Refused, match="supporting document"):
        A.decide("supervisor1", rid, True, copy=messy)
    A.decide("supervisor1", rid, False, "Attach the letter again", send_back=True)
    assert A.requests()[0]["status"] == "Returned" and A.current(messy)[1] == []


@pytest.mark.parametrize("doc", [("run.exe", b"MZ"), ("noext", PDF), ("empty.pdf", b""), ("fake.pdf", b"MZ\x90\x00"),
                                 ("bin.txt", b"a\x00b"), ("big.txt", b"a" * (A.MAX_EVIDENCE + 1))])
def test_wrong_type_or_size_of_document_is_refused(messy, doc):
    people()
    i, column, _ = a_cell(messy)
    with pytest.raises(A.Refused):
        A.propose_cell("analyst1", messy, i, column, "1", "Branch mail on file", doc)
    assert A.requests() == [] and not (core.STATE / "evidence").exists()


def test_document_goes_with_every_grouped_request(messy):
    people()
    _, fixes = fix.apply(messy, list(fix.STEPS))
    ids = A.propose_fixes("analyst1", messy, fixes, "Standard cleaning checked against source", ("check.csv", b"a,b\n1,2\n"))
    assert all(A.evidence_bytes(r["id"], r["evidence"]) == b"a,b\n1,2\n" for r in A.requests())
    assert len(list((core.STATE / "evidence").iterdir())) == len(ids)


def people():
    for u in A.users():
        A.set_passcode(u, secrets.token_hex(8))


def fake(rule_id, severity, exceptions=1, verdict="FAIL"):
    return SimpleNamespace(rule_id=rule_id, severity=severity, exceptions=exceptions, verdict=verdict)


def a_cell(f):
    column = f.mapping["to_account"]
    return 0, column, core.text(f.df[column].iloc[0])


def test_passcodes_are_scrambled_and_set_once():
    code = secrets.token_hex(8)
    A.set_passcode("analyst1", code)
    kept = (core.STATE / "passcodes.json").read_text()
    assert code not in kept and A.check_passcode("analyst1", code) and not A.check_passcode("analyst1", code + "x")
    for bad in (("analyst1", secrets.token_hex(8)), ("supervisor1", "abc"), ("nobody", code)):
        with pytest.raises(A.Refused):
            A.set_passcode(*bad)


def test_pending_changes_nothing_and_only_the_right_person_decides(messy):
    people()
    before = messy.df.copy()
    i, column, old = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "99990000000001", "Branch confirmed the account number")
    assert A.current(messy)[1] == []
    for who in ("analyst1", "senior1", "nobody", None):
        with pytest.raises(A.Refused):
            A.decide(who, rid, True, copy=messy)
    with pytest.raises(A.Refused):
        A.propose_cell("supervisor1", messy, i + 1, column, "1", "A supervisor does not propose")
    with pytest.raises(A.Refused):
        A.propose_cell("analyst1", messy, i, column, "2", "Second request on the same cell")
    with pytest.raises(A.Refused):
        A.decide("supervisor1", rid, False, "")
    A.decide("supervisor1", rid, True, copy=messy)
    copy, applied = A.current(messy)
    assert core.text(copy.df[column].iloc[i]) == "99990000000001" and applied[0]["before"] == old
    assert applied[0]["made_by"] == "analyst1" and applied[0]["decided_by"] == "supervisor1"
    pd.testing.assert_frame_equal(messy.df, before)
    with pytest.raises(A.Refused):
        A.decide("supervisor1", rid, False, "Changed my mind")


def test_rejected_change_is_never_applied(messy):
    people()
    i, column, _ = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "1", "Branch confirmed the account number")
    A.decide("supervisor1", rid, False, "No evidence attached")
    assert A.current(messy)[1] == [] and A.requests()[0]["comment"] == "No evidence attached"


def test_fixes_are_grouped_and_reach_the_dashboard_rows(messy):
    people()
    _, fixes = fix.apply(messy, list(fix.STEPS))
    ids = A.propose_fixes("analyst1", messy, fixes, "Standard cleaning checked against source")
    assert len(ids) > 2
    for rid in ids:
        A.decide("supervisor1", rid, True, copy=A.current(messy)[0])
    copy, applied = A.current(messy)
    cleaned, _ = fix.apply(messy, list(fix.STEPS))
    assert copy.df.fillna("").astype(str).values.tolist() == cleaned.reset_index(drop=True).fillna("").astype(str).values.tolist()
    assert all(copy.row_no(n) == messy.row_no(o) for n, o in enumerate(copy.orig))
    # the same changes on a table that still has a blank row in it, as the dashboard reads one
    raw = pd.concat([messy.df.iloc[:1], pd.DataFrame([{c: None for c in messy.df.columns}]), messy.df.iloc[1:]], ignore_index=True)
    with_blank = replace(messy, positions=(0,) + tuple(range(2, len(messy.df) + 1)), full_rows=len(raw))
    out = A.onto(raw, with_blank, applied)
    assert out.dropna(how="all").fillna("").astype(str).values.tolist() == copy.df.fillna("").astype(str).values.tolist()
    assert A.onto(raw.iloc[:5], with_blank, applied) is None


def test_high_needs_second_line_and_lower_needs_only_a_logged_reason(messy):
    people()
    lower_only = [fake("DQ08", "medium", 3), fake("DQ11", "low", 2)]
    with pytest.raises(A.Refused):
        A.propose_continue("analyst1", messy, lower_only, "Nothing high here at all")
    assert A.noted(messy, lower_only) is None
    A.log_reason("analyst1", messy, lower_only, "Known export problem, raised with the source team today")
    assert A.noted(messy, lower_only)["made_by"] == "analyst1"
    assert A.noted(messy, lower_only + [fake("DQ12", "medium")]) is None          # a new failure needs a new reason
    results = lower_only + [fake("DQ02", "high", 5)]
    with pytest.raises(A.Refused):
        A.log_reason("analyst1", messy, results, "Trying to log past a high failure")
    rid = A.propose_continue("analyst1", messy, results, "Source cannot supply these fields this week; raised with them")
    assert A.cover(messy, results) is None
    with pytest.raises(A.Refused):
        A.decide("supervisor1", rid, True)
    A.decide("senior1", rid, True)
    assert A.cover(messy, results)["decided_by"] == "senior1"
    assert A.cover(messy, results[:2] + [fake("DQ02", "high", 6)]) is None       # more rows failing than approved


def test_changed_or_cut_record_is_noticed_and_nothing_applies(messy):
    people()
    i, column, _ = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "1", "Branch confirmed the account number")
    A.decide("supervisor1", rid, True, copy=messy)
    assert not A.verify() and A.current(messy)[1]
    path = core.STATE / "approval_log.jsonl"
    good = path.read_text(encoding="utf-8")
    path.write_text(good.replace("Branch confirmed", "Head office confirmed"), encoding="utf-8")
    assert A.verify() and A.current(messy)[1] == []
    with pytest.raises(A.Refused):
        A.propose_cell("analyst1", messy, i + 1, column, "2", "Should not be written now")
    path.write_text("\n".join(good.split("\n")[:-2]) + "\n", encoding="utf-8")       # last line cut off
    assert "missing" in A.verify() and A.current(messy)[1] == []


def test_second_line_tests_a_sample_and_the_export_marks_changes(messy):
    people()
    i, column, old = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "99990000000001", "Branch confirmed the account number")
    A.decide("supervisor1", rid, True, copy=messy)
    copy, applied = A.current(messy)
    drawn = A.sample(applied, 5)
    with pytest.raises(A.Refused):
        A.record_test("supervisor1", drawn[0], True)
    with pytest.raises(A.Refused):
        A.record_test("senior1", drawn[0], False, "")
    A.record_test("senior1", drawn[0], False, "No branch mail on file")
    assert A.sample(applied, 5) == [] and A.current(messy)[1]                  # a finding reverses nothing
    res = quality.run_rules(copy, TODAY)
    wb = load_workbook(io.BytesIO(marked.workbook(copy, quality.locations(copy, res), quality.control_table(res), messy, applied)))
    cell = wb["Data"][applied[0]["cell"]]
    assert str(cell.value) == "99990000000001" and "Modified" in cell.comment.text
    assert [c.value for c in wb["Changes"][2]][:5] == [rid, applied[0]["cell"], column, old, "99990000000001"]
    assert "FAIL. No branch mail on file" in set(A.trace()["Reason or comment"])


def test_supervisor_can_return_and_senior_sees_the_control(messy):
    people()
    i, column, _ = a_cell(messy)
    rid = A.propose_cell("analyst1", messy, i, column, "1", "Branch confirmed the account number")
    with pytest.raises(A.Refused):
        A.decide("supervisor1", rid, False, "", send_back=True)
    A.decide("supervisor1", rid, False, "Attach the branch mail", send_back=True)
    assert A.requests()[0]["status"] == "Returned" and A.current(messy)[1] == []
    A.propose_cell("analyst1", messy, i, column, "2", "Branch mail now on file")          # the cell is free again
    lower_only = [fake("DQ08", "medium", 3)]
    A.log_reason("analyst1", messy, lower_only, "Known export problem, raised with the source team today")
    A.log_reason("analyst1", messy, lower_only, "Same export problem again this week, source team is chasing it")
    go = A.propose_continue("analyst1", messy, [fake("DQ02", "high")], "Source cannot supply these fields this week; raised with them")
    with pytest.raises(A.Refused):
        A.decide("senior1", go, False, "Not good enough", send_back=True)
    s = A.control_summary(now=datetime.now() + timedelta(hours=2))
    assert s["counts"]["pending"] == 2 and s["counts"]["returned"] == 1 and s["counts"]["oldest"].startswith("2 h")
    row = s["by_analyst"].iloc[0]
    assert row["Returned"] == 1 and row["High overrides asked"] == 1 and row["Reasons logged (medium, low)"] == 2
    assert s["repeat"].to_dict("records") == [{"Control": "DQ08", "Times gone past with a reason": 2, "Files it failed on": 0}]
