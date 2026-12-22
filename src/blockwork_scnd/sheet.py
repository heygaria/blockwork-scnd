"""The Excel sheet a human checks: estimates in, corrections out.

Each row is one number for one hub, truck or category. A human can type a real number, ignore the row, or leave the
estimate. Ignoring sets the number to the value the function treats as 'nothing happens', which the row spells out.
"""

import json
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation

from blockwork_scnd.contract import ContractError
from blockwork_scnd.model import EVENT_LEVELS

APART = 0.15  # two sources further apart than this need a person first
HUBS, NUMBERS, EVENTS, READ = "Hubs and trucks", "Numbers", "Disruptions", "Read me"
HEAD = {
    HUBS: ["key", "Kind", "Name", "Belt", "Region", "Use", "Note"],
    NUMBERS: ["key", "Number", "For", "Unit", "Low", "Expected", "High", "Your number", "Use", "Ignoring it means", "Source", "Grade", "Checked by"],
    EVENTS: ["key", "Disruption", "What happens", "Use", "Setting", "Chance: off", "Chance: good", "Chance: mid", "Chance: worst",
             "Best ending", "Expected ending", "Worst ending", "Source", "Grade"],
}
SECOND = ["Second source: low", "Second source: high", "Gap", "Look first", "Second source"]  # added when a market rate sits beside an estimate
WIDTH = {
    HUBS: [2, 10, 30, 22, 16, 10, 48], NUMBERS: [2, 40, 28, 20, 13, 13, 13, 15, 10, 28, 44, 8, 16],
    EVENTS: [2, 34, 56, 10, 12, 12, 13, 12, 13, 13, 16, 13, 40, 8],
}
YELLOW, GREY, AMBER = (PatternFill("solid", fgColor=c) for c in ("FFF7D6", "F1F1EF", "F9D9A8"))
WORDS = {"off": "Off", "good": "Good", "mid": "Mid", "worst": "Worst", "test": "Test all"}
BACK = {v: k for k, v in WORDS.items()}


def item_name(case: dict, variable: dict, item: str) -> str:
    table = {"category": "categories", "hub": "hubs", "truck": "trucks", "node": "nodes"}.get(variable["scope"])
    if not table:
        return "Whole network"
    row = next(r for r in case[table] if r["id"] == item)
    return row["name"] if "name" in row else f"{row.get('belt', '')}, {row['sub_belt']}" if row.get("sub_belt") else row.get("belt", item)


def gap(row: dict) -> float | None:
    """How far the second source sits from the estimate, at whichever end is further. Plus means the second source is dearer."""
    other = row.get("other")
    if not other:
        return None
    ends = [(other[k] - row[k]) / row[k] for k in ("low", "high") if row[k]]
    return max(ends, key=abs) if ends else None


def usual_endings(event: dict) -> dict:
    """Where a disruption stands in each named ending: its mildest level that can happen, its likeliest, and its worst."""
    chance = event["likelihood"]
    can = [x for x in EVENT_LEVELS if chance[x] > 0] or ["off"]
    return {"best": can[0], "expected": max(can, key=chance.get), "worst": can[-1]}


def look_first(row: dict) -> bool:
    apart = gap(row)
    return apart is not None and abs(apart) > APART


def first_rows(case: dict, variables: dict, names: list, world, suggested: dict | None = None) -> list[dict]:
    """One row per number. The best known fact fills it: a human's, then the case's own band, then the library's estimate.

    A market rate fills a row the brief left empty. Beside a brief's own number it is only a second source, for a person to weigh."""
    rows = []
    zone = set((suggested or {}).get("hubs", [])) | set(case.get("must_keep", []))
    picks = {a["hub"] for a in (suggested or {}).get("anchors", [])}
    strong = set((suggested or {}).get("strong", []))
    for hub in case["hubs"]:
        inside = suggested is None or hub["id"] in zone
        note = "" if suggested is None else "Must stay" if hub["id"] in case.get("must_keep", []) else "Suggested by the engine" if hub["id"] in picks \
            else "In one of the ten best networks" if hub["id"] in strong else "Inside a suggested zone" if inside else "Outside every suggested zone"
        rows.append({"variable": "hub", "item": hub["id"], "use": "Use" if inside else "Ignore", "yours": None, "note": note})
    rows += [{"variable": "truck", "item": t["id"], "use": "Use", "yours": None, "note": ""} for t in case["trucks"]]
    tables = {"category": case["categories"], "hub": case["hubs"], "node": case["nodes"]}
    for name in names:
        spec = variables[name]
        if spec["scope"] == "truck":
            items = [t for t in case["trucks"] if t["job"] == spec["job"]]
        else:
            items = tables.get(spec["scope"], [{"id": "all", "numbers": case.get("numbers", {})}])
        for item in items:
            band = {k: spec[k] for k in ("low", "expected", "high", "source", "grade")}
            own = item.get("numbers", {}).get(name)
            if own is not None:
                own = own if isinstance(own, dict) else {"band": own}
                low, expected, high = own["band"] if isinstance(own["band"], list) else [own["band"]] * 3
                band = {"low": low, "expected": expected, "high": high, "source": own.get("source", case.get("numbers_source", "The brief")),
                        "grade": own.get("grade", case.get("numbers_grade", "C"))}
            fact = world.fact(name, item["id"]) if world else None
            if fact and (fact["origin"] == "human" or fact["grade"] <= band["grade"]):
                band = {k: fact[k] for k in ("low", "expected", "high", "grade")} | {"source": f"{fact['source']} ({fact['seen_on']})"}
            other = world.market(name, item["id"]) if world and not (fact and fact["origin"] == "human") else None
            if other:
                other = {k: other[k] for k in ("low", "expected", "high", "grade")} | {"source": f"{other['source']} ({other['seen_on']})"}
                if own is None and not fact:
                    band, other = other, None
            rows.append({"variable": name, "item": item["id"], "use": "Use", "yours": None, "checked_by": "", **band} | ({"other": other} if other else {}))
    return rows


def write(path: Path, case: dict, variables: dict, rows: list, events: list, engine_id: str) -> None:
    book = Workbook()
    read = book.active
    read.title = READ
    for line in (
        ["Numbers to check", None], [case["title"], None], ["Engine", engine_id], [None, None],
        ["1", "Yellow cells are yours. Everything else is the engine's estimate."],
        ["2", "Your number: type the real figure and it replaces the estimate. It is saved as a known fact for later studies."],
        ["3", "Use: choose Ignore to leave a row out of this simulation. The column beside it says what that means."],
        ["4", "Leave a row alone when the estimate is good enough. Low and High then get tested."],
        ["5", "Disruptions: hold one at a level, or choose Test all. The four chances must add to 1."],
        ["6", "Look first marks a number whose second source sits more than 15% away. Settle those rows at the top before the rest."],
        ["7", "Save the file and upload it on the desk. The exact number of scenarios and the time show there."],
    ):
        read.append(line)
    read["A1"].font = Font(bold=True, size=16)
    read["A2"].font = Font(size=12)
    read.column_dimensions["A"].width, read.column_dimensions["B"].width = 34, 100
    names = {**{h["id"]: h for h in case["hubs"]}, **{t["id"]: t for t in case["trucks"]}}
    hubs, numbers, world = (book.create_sheet(n) for n in (HUBS, NUMBERS, EVENTS))
    second = SECOND if any(row.get("other") for row in rows) else []
    heads = HEAD | {NUMBERS: HEAD[NUMBERS] + second}
    for sheet in (hubs, numbers, world):
        sheet.append(heads[sheet.title])
    for row in sorted(rows, key=lambda r: not look_first(r)):  # the numbers a person should settle come first
        key = f"{row['variable']}|{row['item']}"
        if row["variable"] in ("hub", "truck"):
            about = names[row["item"]]
            kind = "Hub" if row["variable"] == "hub" else "Truck in" if about["job"] == "in" else "Truck out"
            hubs.append([key, kind, about.get("name") or about.get("sub_belt") or row["item"], about.get("belt", ""), about.get("region", ""), row["use"], row.get("note", "")])
        else:
            spec = variables[row["variable"]]
            numbers.append([key, spec["label"], item_name(case, spec, row["item"]), spec["unit"], row["low"], row["expected"], row["high"], row["yours"], row["use"],
                            f"{spec['ignore']:g}: {spec['ignore_means']}", row["source"], row["grade"], row.get("checked_by", ""),
                            *([row["other"]["low"], row["other"]["high"], gap(row), "Look first" if look_first(row) else "", row["other"]["source"]] if row.get("other") else [None] * len(second))])
    for event in events:
        ends = event.get("endings", {})
        world.append([event["id"], event["name"], event["story"], event.get("use", "Use"), WORDS[event.get("setting", "test")],
                      *[event["likelihood"][x] for x in EVENT_LEVELS], *[WORDS[level] for level in (usual_endings(event) | ends).values()],
                      event["source"], event["grade"]])
    yours = {HUBS: ["Use"], NUMBERS: ["Your number", "Use", "Checked by"], EVENTS: HEAD[EVENTS][3:12]}
    for sheet in (hubs, numbers, world):
        for k, width in enumerate(WIDTH[sheet.title] + ([13, 13, 10, 12, 44] if sheet is numbers and second else []), 1):
            sheet.column_dimensions[sheet.cell(1, k).column_letter].width = width
        sheet.column_dimensions["A"].hidden = True
        for cell in sheet[1]:
            cell.font, cell.fill, cell.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
        for row in sheet.iter_rows(min_row=2):
            for cell, title in zip(row, heads[sheet.title], strict=True):
                cell.alignment = Alignment(wrap_text=title in ("What happens", "Source", "Note", "Number", "Second source"), vertical="top")
                if title == "Gap":
                    cell.number_format = "+0%;-0%;0%"
                if title == "Look first" and cell.value:
                    cell.fill, cell.font = AMBER, Font(bold=True)
                if title in yours[sheet.title]:
                    cell.fill, cell.protection = YELLOW, Protection(locked=False)
        sheet.freeze_panes = "D2"
        last = max(sheet.max_row, 2)
        for title, choices in (("Use", "Use,Ignore"), ("Setting", "Test all,Off,Good,Mid,Worst"), ("Best ending", "Off,Good,Mid,Worst"),
                               ("Expected ending", "Off,Good,Mid,Worst"), ("Worst ending", "Off,Good,Mid,Worst")):
            if title in HEAD[sheet.title]:
                letter = sheet.cell(1, HEAD[sheet.title].index(title) + 1).column_letter
                rule = DataValidation(type="list", formula1=f'"{choices}"', allow_blank=False)
                sheet.add_data_validation(rule)
                rule.add(f"{letter}2:{letter}{last}")
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


def _number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError
    if isinstance(value, str):
        value = value.replace(",", "").replace("₹", "").strip()
    return float(value)


def read(path: Path, variables: dict, rows: list, events: list) -> tuple[list, list, list]:
    """The checked sheet, or every problem at once, each with its sheet and row."""
    try:
        book = load_workbook(path, data_only=True)
    except Exception:
        raise ContractError("This file does not open as an Excel workbook. Upload the .xlsx you downloaded here.") from None
    problems = [f"The sheet '{name}' is missing." for name in HEAD if name not in book.sheetnames]
    if problems:
        raise ContractError(" ".join(problems))
    known = {f"{r['variable']}|{r['item']}": dict(r) for r in rows}
    seen, notes = set(), []
    for name in (HUBS, NUMBERS):
        sheet, head = book[name], HEAD[name]
        if [c.value for c in sheet[1]][:len(head)] != head:
            problems.append(f"{name}: the headings have changed. Download a fresh sheet and copy your numbers across.")
            continue
        for number, cells in enumerate(sheet.iter_rows(min_row=2, max_col=len(head), values_only=True), 2):
            line = dict(zip(head, cells, strict=True))
            key, spot = line["key"], f"{name}, row {number}"
            if key is None and all(v in (None, "") for v in cells):
                continue
            if key not in known:
                problems.append(f"{spot}: this row was added by hand, so the engine cannot tell what it is. Remove it.")
                continue
            if key in seen:
                problems.append(f"{spot}: this row appears twice.")
                continue
            seen.add(key)
            row = known[key]
            if line["Use"] not in ("Use", "Ignore"):
                problems.append(f"{spot}: Use must say Use or Ignore.")
                continue
            row["use"] = line["Use"]
            if name == NUMBERS:
                try:
                    row["low"], row["expected"], row["high"] = (_number(line[k]) for k in ("Low", "Expected", "High"))
                    row["yours"] = _number(line["Your number"])
                except ValueError:
                    problems.append(f"{spot}: {line['Number']} holds text where a number belongs.")
                    continue
                if None in (row["low"], row["expected"], row["high"]) or not row["low"] <= row["expected"] <= row["high"]:
                    problems.append(f"{spot}: Low, Expected and High must be filled and rise in that order.")
                    continue
                if row["yours"] is not None and row["yours"] < 0:
                    problems.append(f"{spot}: your number for {line['Number']} is below zero.")
                    continue
                if row["yours"] is not None and row["expected"] and not 0.1 <= (row["yours"] / row["expected"] if row["expected"] else 1) <= 10:
                    notes.append(f"{spot}: {line['Number']} is {row['yours']:g} against an estimate of {row['expected']:g} {line['Unit']}. Check the unit.")
                row["source"], row["grade"] = str(line["Source"] or "").strip(), str(line["Grade"] or "").strip().upper()
                row["checked_by"] = str(line["Checked by"] or "").strip()
                if row["yours"] is None and (not row["source"] or row["grade"] not in ("A", "B", "C", "D")):
                    problems.append(f"{spot}: an estimate needs a source and a grade from A to D.")
    for key in sorted(set(known) - seen):
        variable, item = key.split("|", 1)
        problems.append(f"The row for {variables.get(variable, {}).get('label', variable)} ({item}) is missing. Choose Ignore instead of deleting it.")
    checked = {e["id"]: json.loads(json.dumps(e)) for e in events}
    sheet, head, met = book[EVENTS], HEAD[EVENTS], set()
    for number, cells in enumerate(sheet.iter_rows(min_row=2, max_col=len(head), values_only=True), 2):
        line = dict(zip(head, cells, strict=True))
        if line["key"] is None and all(v in (None, "") for v in cells):
            continue
        spot = f"{EVENTS}, row {number}"
        event = checked.get(line["key"])
        if event is None:
            problems.append(f"{spot}: this disruption was added by hand. Add it to the World Model first.")
            continue
        met.add(line["key"])
        try:
            chances = [_number(line[f"Chance: {x}"]) or 0.0 for x in EVENT_LEVELS]
        except ValueError:
            problems.append(f"{spot}: a chance holds text where a number belongs.")
            continue
        if abs(sum(chances) - 1) > 0.005 or min(chances) < 0:
            problems.append(f"{spot}: the four chances add to {sum(chances):.2f}. They must add to 1.")
            continue
        words = [line[k] for k in ("Setting", "Best ending", "Expected ending", "Worst ending")]
        if line["Use"] not in ("Use", "Ignore") or any(w not in BACK for w in words):
            problems.append(f"{spot}: choose Use, Setting and the endings from their lists.")
            continue
        total = sum(chances)
        event["likelihood"] = {x: c / total for x, c in zip(EVENT_LEVELS, chances, strict=True)}
        event["use"], event["setting"] = line["Use"], BACK[words[0]]
        event["endings"] = dict(zip(("best", "expected", "worst"), (BACK[w] for w in words[1:]), strict=True))
    if set(checked) - met:
        problems.append("A disruption row is missing. Choose Ignore instead of deleting it.")
    waiting = sum(look_first(r) and r["yours"] is None and r["use"] == "Use" for r in known.values())
    if waiting:
        notes.append(f"{waiting} number{'s' * (waiting > 1)} marked Look first still {'rest' if waiting > 1 else 'rests'} on an estimate its second source disagrees with. The run goes ahead on the estimates.")
    if problems:
        more = len(problems) - 12
        raise ContractError("\n".join(problems[:12]) + (f"\nand {more} more" if more > 0 else ""))
    return list(known.values()), list(checked.values()), notes


def learn(rows: list, variables: dict, world, when: str) -> int:
    """Human corrections become facts for every later study. Only the number, its place, date and grade are kept."""
    count = 0
    for row in rows:
        if row["variable"] in variables and row["yours"] is not None and row["use"] == "Use":
            spec = variables[row["variable"]]
            held = world.fact(row["variable"], row["item"])
            if held and held["origin"] == "human" and held["expected"] == row["yours"]:
                continue
            world.add_fact(row["variable"], row["item"], [row["yours"]] * 3, spec["unit"], "Checked by a person", "A", "human", when)
            count += 1
    return count
