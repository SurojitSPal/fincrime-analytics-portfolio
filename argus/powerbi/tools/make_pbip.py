"""Write the ARGUS MI Power BI project (PBIP) as plain text files.

Run from argus/powerbi:   python tools/make_pbip.py
It (re)creates:
    ARGUS_MI.pbip                       double-click to open in Power BI Desktop
    ARGUS_MI.SemanticModel/             the data model: tables, relationships, DAX measures (TMDL text)
    ARGUS_MI.Report/                    the four report pages and their visuals (PBIR JSON)

Everything is text, so GitHub shows every change line by line. The model reads the CSV files in
argus/powerbi/data/ through one parameter, DataFolder. Open_ARGUS_PowerBI.bat sets that parameter
to the right folder on your laptop before it opens the report.
"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
NAME = "ARGUS_MI"
SM = HERE / f"{NAME}.SemanticModel"
RP = HERE / f"{NAME}.Report"
NS = uuid.UUID("6f1c2a52-4a0e-4f63-9a51-1b7c2a9d3e10")
DEFAULT_FOLDER = r"C:\ARGUS\powerbi\data" + "\\"     # replaced by Open_ARGUS_PowerBI.bat on first open


def tag(*parts) -> str:
    """Stable lineage tags, so regenerating the files does not create noisy diffs."""
    return str(uuid.uuid5(NS, "/".join(parts)))


# ============================================================================ model
# column: (name, tmdl dataType, M type, extra properties dict)
T, I, D, B, N = "string", "int64", "dateTime", "boolean", "double"
MTYPE = {T: "type text", I: "Int64.Type", D: "type date", B: "type logical", N: "type number"}

TABLES = {
    "Complaints": {
        "file": "fact_complaints.csv",
        "desc": "One row per NCRP complaint (synthetic). Date, place, fraud type, loss and what happened to the money.",
        "columns": [
            ("ComplaintID", T, {"isKey": True}), ("ReportedDate", D, {"formatString": "dd mmm yyyy"}),
            ("DistrictKey", T, {"isHidden": True}), ("FraudType", T, {}), ("PaymentMode", T, {}),
            ("ModusOperandi", T, {}), ("ReportedLoss", N, {"formatString": "#,0", "summarizeBy": "sum"}),
            ("LayersReached", I, {"formatString": "0"}), ("MoneyMovedOn", B, {}), ("ReachedHub", B, {}),
            ("FinalStage", T, {}), ("AmountHeld", N, {"formatString": "#,0", "summarizeBy": "sum"}),
            ("AmountCashedOut", N, {"formatString": "#,0", "summarizeBy": "sum"}),
            ("FirstResponseMinutes", N, {"formatString": "#,0.0"}), ("FirstResponseRoute", T, {}),
            ("Layer1BranchIFSC", T, {}),
        ],
    },
    "TrailSteps": {
        "file": "fact_trail_steps.csv",
        "desc": "One row per account per layer of a complaint: what the bank did and how fast.",
        "columns": [
            ("StepID", I, {"isKey": True, "isHidden": True}), ("ComplaintID", T, {"isHidden": True}),
            ("Layer", I, {"formatString": "0"}), ("AccountLabel", T, {"isHidden": True}), ("IsHubAccount", B, {}),
            ("Action", T, {}), ("Stage", T, {"sortByColumn": "StageOrder"}),
            ("Amount", N, {"formatString": "#,0", "summarizeBy": "sum"}),
            ("OnwardAmount", N, {"formatString": "#,0", "summarizeBy": "sum"}), ("StepDate", D, {"formatString": "dd mmm yyyy"}),
            ("ResponseMinutes", N, {"formatString": "#,0.0"}), ("ResponseRoute", T, {}), ("BranchIFSC", T, {}),
            ("StageOrder", I, {"isHidden": True}), ("Within60Min", B, {}),
        ],
    },
    "Accounts": {
        "file": "dim_accounts.csv",
        "desc": "One row per account seen in the file, masked (Hub01, Acct0001), with the ARGUS Phase 3 score.",
        "columns": [
            ("AccountLabel", T, {"isKey": True}), ("IsHub", B, {}), ("AccountRole", T, {}),
            ("MuleHubScore", N, {"formatString": "0.0"}), ("RiskBand", T, {"sortByColumn": "RiskBandOrder"}),
            ("RiskBandOrder", I, {"isHidden": True}), ("DistinctComplaints", I, {"formatString": "0"}),
            ("FanInUnique", I, {"formatString": "0"}), ("FastestDrainMinutes", N, {"formatString": "#,0.0"}),
            ("BranchIFSC", T, {}),
        ],
    },
    "Dates": {
        "file": "dim_dates.csv",
        "desc": "Calendar, one row per day. Marked as the model's date table.",
        "dateTable": True,
        "columns": [
            ("Date", D, {"isKey": True, "formatString": "dd mmm yyyy"}), ("Year", I, {"formatString": "0"}),
            ("MonthNumber", I, {"isHidden": True}), ("Month", T, {"sortByColumn": "MonthNumber"}),
            ("YearMonth", T, {}), ("MonthStart", D, {"formatString": "mmm yyyy"}), ("Quarter", T, {}),
            ("WeekStart", D, {"formatString": "dd mmm yyyy"}), ("Weekday", T, {"sortByColumn": "WeekdayNumber"}),
            ("WeekdayNumber", I, {"isHidden": True}),
        ],
    },
    "Districts": {
        "file": "dim_districts.csv",
        "desc": "Victim state and district (synthetic places).",
        "columns": [("DistrictKey", T, {"isKey": True, "isHidden": True}), ("State", T, {}), ("District", T, {})],
    },
}

# (table, measure name, DAX, format, display folder, description)
MEASURES = [
    ("Complaints", "Total complaints", "COUNTROWS ( Complaints )", "#,0", "1 Volume",
     "How many complaints are in the current selection."),
    ("Complaints", "Reported loss (Rs lakh)", "DIVIDE ( SUM ( Complaints[ReportedLoss] ), 100000 )", "#,0.0", "1 Volume",
     "Money the victims reported losing, in lakh rupees (disputed amount at the first layer)."),
    ("Complaints", "Average loss per complaint (Rs)", "DIVIDE ( SUM ( Complaints[ReportedLoss] ), [Total complaints] )", "#,0",
     "1 Volume", "Reported loss divided by the number of complaints."),
    ("Complaints", "Complaints last month", "CALCULATE ( [Total complaints], DATEADD ( Dates[Date], -1, MONTH ) )", "#,0",
     "2 Trend", "Complaints in the month before the one on the row (time intelligence)."),
    ("Complaints", "Complaints MoM %",
     "VAR CurrentMonth = [Total complaints]\nVAR LastMonth = [Complaints last month]\nRETURN\n    IF ( NOT ISBLANK ( LastMonth ), DIVIDE ( CurrentMonth - LastMonth, LastMonth ) )",
     "0.0%", "2 Trend", "Change against the previous month. Use it with a month on the axis or rows."),
    ("Complaints", "Latest month complaints",
     "VAR LastDay = MAX ( Complaints[ReportedDate] )\nRETURN\n    CALCULATE ( [Total complaints], REMOVEFILTERS ( Dates ), DATESBETWEEN ( Dates[Date], EOMONTH ( LastDay, -1 ) + 1, EOMONTH ( LastDay, 0 ) ) )",
     "#,0", "2 Trend", "Complaints in the latest month of the current selection."),
    ("Complaints", "Previous month complaints",
     "VAR LastDay = MAX ( Complaints[ReportedDate] )\nRETURN\n    CALCULATE ( [Total complaints], REMOVEFILTERS ( Dates ), DATESBETWEEN ( Dates[Date], EOMONTH ( LastDay, -2 ) + 1, EOMONTH ( LastDay, -1 ) ) )",
     "#,0", "2 Trend", "Complaints in the month before the latest month of the selection."),
    ("Complaints", "Latest month MoM %",
     "DIVIDE ( [Latest month complaints] - [Previous month complaints], [Previous month complaints] )", "0.0%", "2 Trend",
     "Latest month against the month before it. Positive means more complaints."),
    ("Complaints", "Complaints via hub accounts", "CALCULATE ( [Total complaints], Complaints[ReachedHub] = TRUE () )", "#,0",
     "3 Mule exposure", "Complaints whose money passed through at least one flagged hub account."),
    ("Complaints", "% complaints via hub", "DIVIDE ( [Complaints via hub accounts], [Total complaints] )", "0.0%",
     "3 Mule exposure", "Share of complaints that touched a flagged hub account (KRI)."),
    ("Complaints", "Money frozen (Rs lakh)", "DIVIDE ( SUM ( Complaints[AmountHeld] ), 100000 )", "#,0.0", "4 Money trail",
     "Money put on hold where the trail ended, in lakh rupees."),
    ("Complaints", "Money frozen % of loss", "DIVIDE ( SUM ( Complaints[AmountHeld] ), SUM ( Complaints[ReportedLoss] ) )",
     "0.0%", "4 Money trail", "Money frozen as a share of the reported loss (recovery KRI)."),
    ("Complaints", "Cashed out % of loss", "DIVIDE ( SUM ( Complaints[AmountCashedOut] ), SUM ( Complaints[ReportedLoss] ) )",
     "0.0%", "4 Money trail", "Money taken out as cash (ATM, AePS) as a share of the reported loss."),
    ("Complaints", "% complaints where money moved on",
     "DIVIDE ( CALCULATE ( [Total complaints], Complaints[MoneyMovedOn] = TRUE () ), [Total complaints] )", "0.0%",
     "4 Money trail", "Share of complaints where money left the first account for another one."),
    ("Complaints", "Average layers reached", "AVERAGE ( Complaints[LayersReached] )", "0.00", "4 Money trail",
     "How deep the money went, on average."),
    ("Accounts", "Accounts scored", "COUNTROWS ( Accounts )", "#,0", "Accounts",
     "Accounts that ARGUS scored (masked)."),
    ("Accounts", "Hub accounts flagged", "CALCULATE ( COUNTROWS ( Accounts ), Accounts[IsHub] = TRUE () )", "#,0", "Accounts",
     "Accounts that meet the ARGUS hub rule (score 70+ or 5+ complaints)."),
    ("Accounts", "High-risk accounts", "CALCULATE ( COUNTROWS ( Accounts ), Accounts[RiskBand] = \"High\" )", "#,0", "Accounts",
     "Accounts with a mule hub score of 70 or more."),
    ("Accounts", "Hub share %", "DIVIDE ( [Hub accounts flagged], [Accounts scored] )", "0.0%", "Accounts",
     "Flagged hubs as a share of accounts scored."),
    ("Accounts", "Average mule hub score", "AVERAGE ( Accounts[MuleHubScore] )", "0.0", "Accounts",
     "Average ARGUS score (0 to 100)."),
    ("TrailSteps", "Trail steps", "COUNTROWS ( TrailSteps )", "#,0", "Response",
     "Account-at-a-layer records in the selection."),
    ("TrailSteps", "Money where trail ended (Rs lakh)",
     "DIVIDE ( CALCULATE ( SUM ( TrailSteps[Amount] ), TrailSteps[Stage] <> \"Moved on\" ), 100000 )", "#,0.0", "Response",
     "Money at the last account of each trail, by what happened there (held, cashed out, sent back)."),
    ("TrailSteps", "Median response (min)", "MEDIAN ( TrailSteps[ResponseMinutes] )", "#,0", "Response",
     "Middle time from the complaint reaching the bank to the bank's action, in minutes."),
    ("TrailSteps", "Median API response (min)",
     "CALCULATE ( [Median response (min)], TrailSteps[ResponseRoute] = \"API (automatic)\" )", "#,0", "Response",
     "Median response when the action came through the API."),
    ("TrailSteps", "Median manual response (min)",
     "CALCULATE ( [Median response (min)], TrailSteps[ResponseRoute] = \"Manual\" )", "#,0", "Response",
     "Median response when an officer acted by hand."),
    ("TrailSteps", "Actions within 60 min %",
     "DIVIDE (\n    CALCULATE ( COUNTROWS ( TrailSteps ), TrailSteps[Within60Min] = TRUE () ),\n    CALCULATE ( COUNTROWS ( TrailSteps ), NOT ISBLANK ( TrailSteps[ResponseMinutes] ) )\n)",
     "0.0%", "Response", "Share of actions taken within an hour (golden-hour KRI)."),
    ("TrailSteps", "API share of actions %",
     "DIVIDE (\n    CALCULATE ( COUNTROWS ( TrailSteps ), TrailSteps[ResponseRoute] = \"API (automatic)\" ),\n    CALCULATE ( COUNTROWS ( TrailSteps ), TrailSteps[ResponseRoute] <> \"No action taken\" )\n)",
     "0.0%", "Response", "Share of actions that came through the API rather than by hand."),
    ("TrailSteps", "Sent back without action", "CALCULATE ( COUNTROWS ( TrailSteps ), TrailSteps[Stage] = \"Sent back (reassigned)\" )",
     "#,0", "Response", "Steps returned to the police or another bank with no money action."),
]

RELATIONSHIPS = [  # (from table.column [many side], to table.column [one side])
    ("Complaints", "ReportedDate", "Dates", "Date"),
    ("Complaints", "DistrictKey", "Districts", "DistrictKey"),
    ("TrailSteps", "ComplaintID", "Complaints", "ComplaintID"),
    ("TrailSteps", "AccountLabel", "Accounts", "AccountLabel"),
]


def q(name: str) -> str:
    """TMDL name quoting."""
    return name if name.replace("_", "").isalnum() and not name[0].isdigit() else "'" + name.replace("'", "''") + "'"


def m_query(table: str, spec: dict) -> str:
    types = ", ".join(f'{{"{c}", {MTYPE[t]}}}' for c, t, _ in spec["columns"])
    return (
        "let\n"
        f"    Source = Csv.Document(File.Contents(DataFolder & \"{spec['file']}\"), [Delimiter = \",\", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),\n"
        "    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),\n"
        f"    ChangedTypes = Table.TransformColumnTypes(PromotedHeaders, {{{types}}}, \"en-US\")\n"
        "in\n"
        "    ChangedTypes"
    )


def indent(text: str, tabs: int) -> str:
    return "\n".join("\t" * tabs + line if line else "" for line in text.split("\n"))


def table_tmdl(name: str, spec: dict) -> str:
    out = [f"/// {spec['desc']}", f"table {q(name)}", f"\tlineageTag: {tag('t', name)}"]
    if spec.get("dateTable"):
        out.append("\tdataCategory: Time")
    out.append("")
    for tname, mname, dax, fmt, folder, desc in MEASURES:
        if tname != name:
            continue
        out.append(f"\t/// {desc}")
        if "\n" in dax:
            out.append(f"\tmeasure {q(mname)} =")
            out.append(indent(dax, 3))
        else:
            out.append(f"\tmeasure {q(mname)} = {dax}")
        out += [f"\t\tformatString: {fmt}", f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag('m', name, mname)}", ""]
    for col, dtype, extra in spec["columns"]:
        out.append(f"\tcolumn {q(col)}")
        out.append(f"\t\tdataType: {dtype}")
        if extra.get("isKey"):
            out.append("\t\tisKey")
        if extra.get("isHidden"):
            out.append("\t\tisHidden")
        if "formatString" in extra:
            out.append(f"\t\tformatString: {extra['formatString']}")
        out.append(f"\t\tlineageTag: {tag('c', name, col)}")
        out.append(f"\t\tsummarizeBy: {extra.get('summarizeBy', 'none')}")
        out.append(f"\t\tsourceColumn: {col}")
        if "sortByColumn" in extra:
            out.append(f"\t\tsortByColumn: {q(extra['sortByColumn'])}")
        out.append("")
        out.append("\t\tannotation SummarizationSetBy = Automatic")
        if dtype == D:
            out.append("")
            out.append("\t\tannotation UnderlyingDateTimeDataType = Date")
        out.append("")
    out.append(f"\tpartition {q(name)} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =")
    out.append(indent(m_query(name, spec), 4))
    out.append("")
    out.append("\tannotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)


def write_model() -> None:
    if SM.exists():
        shutil.rmtree(SM)
    (SM / "definition" / "tables").mkdir(parents=True)
    (SM / "definition.pbism").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
    (SM / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": tag("sm-logical")}}, indent=2), encoding="utf-8")
    d = SM / "definition"
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n\n", encoding="utf-8")
    order = json.dumps(["DataFolder"] + list(TABLES))
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-IN", "\tdataAccessOptions",
             "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             f"annotation PBI_QueryOrder = {order}", "", "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {q(t)}" for t in TABLES] + [""]
    (d / "model.tmdl").write_text("\n".join(model), encoding="utf-8")
    (d / "expressions.tmdl").write_text(
        "/// Folder that holds the ARGUS Power BI CSV files. Open_ARGUS_PowerBI.bat sets it for you.\n"
        f"expression DataFolder = \"{DEFAULT_FOLDER}\" meta [IsParameterQuery=true, Type=\"Text\", IsParameterQueryRequired=true]\n"
        f"\tlineageTag: {tag('e', 'DataFolder')}\n\n\tannotation PBI_ResultType = Text\n\n", encoding="utf-8")
    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {tag('r', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(fc)}", f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")
    for name, spec in TABLES.items():
        (d / "tables" / f"{name}.tmdl").write_text(table_tmdl(name, spec), encoding="utf-8")


# ============================================================================ report
VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.1.0/schema.json"
MEASURE_TABLE = {m[1]: m[0] for m in MEASURES}


def lit(v: str) -> dict:
    return {"expr": {"Literal": {"Value": v}}}


def field(ref: str) -> tuple[dict, str, str]:
    """'Table[Column]' -> Column field, '[Measure]' -> Measure field (table looked up)."""
    if ref.startswith("["):
        prop = ref[1:-1]
        ent = MEASURE_TABLE[prop]
        return {"Measure": {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}}, ent, prop
    ent, prop = ref[:-1].split("[")
    return {"Column": {"Expression": {"SourceRef": {"Entity": ent}}, "Property": prop}}, ent, prop


def projections(refs):
    out = []
    for r in refs:
        f, ent, prop = field(r)
        p = {"field": f, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
        if "Column" in f:
            p["active"] = True
        out.append(p)
    return out


def title_objects(text: str) -> dict:
    return {"title": [{"properties": {"show": lit("true"), "text": lit("'" + text.replace("'", "''") + "'")}}]}


class Page:
    def __init__(self, name: str, display: str):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vtype, x, y, w, h, roles: dict | None = None, title: str | None = None, sort: tuple | None = None,
            objects: dict | None = None):
        vname = f"{self.name}_{len(self.visuals) + 1:02d}_{vtype}"[:50]
        visual = {"visualType": vtype}
        if roles:
            visual["query"] = {"queryState": {role: {"projections": projections(refs)} for role, refs in roles.items()}}
            if sort:
                f, _, _ = field(sort[0])
                visual["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": sort[1]}]}
        if objects:
            visual["objects"] = objects
        if title:
            visual["visualContainerObjects"] = title_objects(title)
        visual["drillFilterOtherVisuals"] = True
        self.visuals.append({"$schema": VC, "name": vname,
                             "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h, "width": w,
                                          "tabOrder": len(self.visuals)},
                             "visual": visual})

    def text(self, x, y, w, h, text, size=20, bold=True):
        style = {"fontSize": f"{size}pt", "fontWeight": "bold" if bold else "normal"}
        self.add("textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": text, "textStyle": style}]}]}}]})

    def card(self, x, y, measure, w=196, h=110):
        self.add("card", x, y, w, h, roles={"Values": [measure]}, title=measure.strip("[]"))

    def slicer(self, x, y, column, w=200, h=70, title=None):
        self.add("slicer", x, y, w, h, roles={"Values": [column]}, title=title or column.split("[")[1].strip("]"),
                 objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}]})


def build_pages() -> list[Page]:
    W = 1280
    pages = []

    p = Page("overview", "1 Overview")
    p.text(20, 8, 900, 44, "ARGUS | Mule-network MI (synthetic data)")
    p.text(20, 50, 1000, 28, "Head of FCC view: volume, trend, mule exposure and recovery. Leads, never verdicts.", 11, False)
    p.slicer(860, 10, "Dates[YearMonth]", title="Month")
    p.slicer(1070, 10, "Complaints[FraudType]", title="Fraud type")
    xs = [20 + i * 208 for i in range(6)]
    for x, m in zip(xs, ["[Total complaints]", "[Reported loss (Rs lakh)]", "[Latest month MoM %]",
                         "[% complaints via hub]", "[Money frozen % of loss]", "[Actions within 60 min %]"]):
        p.card(x, 90, m)
    p.add("lineChart", 20, 215, 760, 245, roles={"Category": ["Dates[YearMonth]"], "Y": ["[Total complaints]"]},
          title="Complaints by month", sort=("Dates[YearMonth]", "Ascending"))
    p.add("clusteredBarChart", 800, 215, 460, 490, roles={"Category": ["Districts[District]"], "Y": ["[Total complaints]"]},
          title="Complaints by victim district", sort=("[Total complaints]", "Descending"))
    p.add("clusteredBarChart", 20, 470, 760, 235, roles={"Category": ["Complaints[FraudType]"], "Y": ["[Reported loss (Rs lakh)]"]},
          title="Reported loss by fraud type (Rs lakh)", sort=("[Reported loss (Rs lakh)]", "Descending"))
    pages.append(p)

    p = Page("mule_accounts", "2 Mule accounts")
    p.text(20, 8, 900, 44, "Mule accounts: who ARGUS flagged and why")
    p.text(20, 50, 1100, 28, "Accounts are masked (Hub01, Acct0001). Score = fan-in 40% + complaints 40% + speed 20% (Phase 3).", 11, False)
    p.slicer(1070, 10, "Accounts[AccountRole]", title="Account type")
    for x, m in zip([20 + i * 312 for i in range(4)], ["[Accounts scored]", "[Hub accounts flagged]", "[High-risk accounts]",
                                                         "[Average mule hub score]"]):
        p.card(x, 90, m, w=300)
    p.add("clusteredColumnChart", 20, 215, 420, 490, roles={"Category": ["Accounts[RiskBand]"], "Y": ["[Accounts scored]"]},
          title="Accounts by risk band", sort=("Accounts[RiskBand]", "Ascending"))
    p.add("tableEx", 460, 215, 800, 490, roles={"Values": [
        "Accounts[AccountLabel]", "Accounts[RiskBand]", "Accounts[MuleHubScore]", "Accounts[DistinctComplaints]",
        "Accounts[FanInUnique]", "Accounts[FastestDrainMinutes]", "Accounts[BranchIFSC]"]},
        title="Top accounts by mule hub score", sort=("Accounts[MuleHubScore]", "Descending"))
    pages.append(p)

    p = Page("money_trail", "3 Money trail")
    p.text(20, 8, 900, 44, "Money trail: where the money ended")
    p.text(20, 50, 1000, 28, "What the bank did at the last account of each trail. Recovery = money frozen.", 11, False)
    p.slicer(860, 10, "Dates[YearMonth]", title="Month")
    p.slicer(1070, 10, "Complaints[FraudType]", title="Fraud type")
    for x, m in zip([20 + i * 312 for i in range(4)], ["[Money frozen (Rs lakh)]", "[Money frozen % of loss]",
                                                         "[Cashed out % of loss]", "[% complaints where money moved on]"]):
        p.card(x, 90, m, w=300)
    p.add("clusteredColumnChart", 20, 215, 620, 490, roles={"Category": ["TrailSteps[Stage]"],
                                                             "Y": ["[Money where trail ended (Rs lakh)]"]},
          title="Money where the trail ended (Rs lakh)", sort=("TrailSteps[Stage]", "Ascending"))
    p.add("clusteredColumnChart", 660, 215, 600, 240, roles={"Category": ["Complaints[LayersReached]"], "Y": ["[Total complaints]"]},
          title="Complaints by deepest layer reached", sort=("Complaints[LayersReached]", "Ascending"))
    p.add("clusteredBarChart", 660, 465, 600, 240, roles={"Category": ["Complaints[PaymentMode]"], "Y": ["[Money frozen % of loss]"]},
          title="Money frozen % of loss by payment mode", sort=("[Money frozen % of loss]", "Descending"))
    pages.append(p)

    p = Page("response_time", "4 Response time")
    p.text(20, 8, 900, 44, "Response time: how fast the bank acted")
    p.text(20, 50, 1000, 28, "Minutes from the complaint reaching the bank to the action. API = automatic; Manual = officer.", 11, False)
    p.slicer(860, 10, "Dates[YearMonth]", title="Month")
    p.slicer(1070, 10, "TrailSteps[ResponseRoute]", title="Route")
    for x, m in zip([20 + i * 250 for i in range(5)], ["[Median API response (min)]", "[Median manual response (min)]",
                                                         "[Actions within 60 min %]", "[API share of actions %]",
                                                         "[Sent back without action]"]):
        p.card(x, 90, m, w=238)
    p.add("clusteredColumnChart", 20, 215, 400, 490, roles={"Category": ["TrailSteps[ResponseRoute]"], "Y": ["[Median response (min)]"]},
          title="Median response (min) by route", sort=("[Median response (min)]", "Descending"))
    p.add("lineChart", 440, 215, 820, 240, roles={"Category": ["Dates[YearMonth]"], "Y": ["[Actions within 60 min %]"]},
          title="Actions within 60 minutes, by month", sort=("Dates[YearMonth]", "Ascending"))
    p.add("clusteredBarChart", 440, 465, 820, 240, roles={"Category": ["TrailSteps[Action]"], "Y": ["[Trail steps]"]},
          title="What the bank did (steps by action)", sort=("[Trail steps]", "Descending"))
    pages.append(p)
    assert all(v["position"]["x"] + v["position"]["width"] <= W for pg in pages for v in pg.visuals)
    return pages


def write_report() -> None:
    if RP.exists():
        shutil.rmtree(RP)
    d = RP / "definition"
    (d / "pages").mkdir(parents=True)
    theme_src = HERE / "tools" / "CY24SU10.json"
    theme_dir = RP / "StaticResources" / "SharedResources" / "BaseThemes"
    theme_dir.mkdir(parents=True)
    shutil.copy(theme_src, theme_dir / "CY24SU10.json")
    (RP / "definition.pbir").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2), encoding="utf-8")
    (RP / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": tag("rp-logical")}}, indent=2), encoding="utf-8")
    (d / "version.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0"}, indent=2), encoding="utf-8")
    (d / "report.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/2.1.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.59", "type": "SharedResources"}},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultFilterActionIsDataFilter": True,
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True}}, indent=2), encoding="utf-8")
    pages = build_pages()
    (d / "pages" / "pages.json").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name}, indent=2), encoding="utf-8")
    for p in pages:
        pd_ = d / "pages" / p.name
        (pd_ / "visuals").mkdir(parents=True)
        (pd_ / "page.json").write_text(json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage", "height": 720, "width": 1280},
            indent=2), encoding="utf-8")
        for v in p.visuals:
            (pd_ / "visuals" / v["name"]).mkdir()
            (pd_ / "visuals" / v["name"] / "visual.json").write_text(json.dumps(v, indent=2, ensure_ascii=False), encoding="utf-8")


def write_pbip() -> None:
    (HERE / f"{NAME}.pbip").write_text(json.dumps({
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    write_model()
    write_report()
    write_pbip()
    n = sum(len(p.visuals) for p in build_pages())
    print(f"Wrote {NAME}.pbip, {len(TABLES)} tables, {len(MEASURES)} measures, {len(RELATIONSHIPS)} relationships, "
          f"4 pages, {n} visuals.")
