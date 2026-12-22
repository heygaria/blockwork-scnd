"""The result file: everything needed to open, check or rerun a simulation, behind the password.

A pack is a ZIP with two locked parts. view.lock is small and holds what the viewer shows. full.lock holds the
engine, its twins, the checked sheet and every scenario.
"""

import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import Workbook
from openpyxl.styles import Font

from blockwork_scnd import __version__
from blockwork_scnd.contract import ContractError
from blockwork_scnd.lock import lock, unlock
from blockwork_scnd.model import EVENT_LEVELS, LEVELS

README = """This is a locked SCND result file.

Open it in the SCND viewer and type the password. The file is unlocked on your own machine and is sent nowhere.
view.lock holds the answer. full.lock holds the engine, the checked sheet and every scenario.
"""


def panels_fit(result: dict, panels: list) -> list[str]:
    """Each panel lists the parts of the result it draws. Every one must be there, as bricks must match.

    An optional panel stays off the page when its parts are missing."""
    problems = []
    for panel in (p for p in panels if not p.get("optional")):
        for path in panel["needs"]:
            spot = result
            for step in path.split("."):
                if not isinstance(spot, dict) or step not in spot:
                    problems.append(f"The panel '{panel['title']}' needs {path}, and the result has none.")
                    break
                spot = spot[step]
    return problems


def scenarios_file(path: Path, job, networks: dict, plan: dict, columns: dict, scenarios_of) -> None:
    """Every scenario, one row each: what it assumed and what the engine answered."""
    names = ["|".join([*[job.model.hubs[h]["id"] for h in row if h >= 0], job.model.trucks[o]["id"], job.model.trucks[i]["id"]])
             for row, o, i in zip(networks["site"], networks["out"], networks["in"], strict=True)]
    keys = pa.array([*names, "none"])
    total, writer, step = plan["scenarios"], None, 200_000
    try:
        for start in range(0, total, step):
            part = scenarios_of(job, plan, start, step)
            size = len(part["weight"])
            table = {"scenario": pa.array(np.arange(start, start + size, dtype=np.int64)), "weight": pa.array(part["weight"])}
            for k, name in enumerate(job.model.open):
                if plan["mode"] == "every":
                    if name in plan["factors"]:
                        table[f"number:{name}"] = pa.DictionaryArray.from_arrays(pa.array(part["levels"][:, k], pa.int8()), pa.array(LEVELS))
                else:
                    table[f"number:{name}"] = pa.array(part["u"][:, k].astype(np.float32))
            for k in plan["events"]:
                table[f"disruption:{job.model.events[k]['id']}"] = pa.DictionaryArray.from_arrays(pa.array(part["events"][:, k], pa.int8()), pa.array(EVENT_LEVELS))
            place = slice(start, start + size)
            winner = columns["winner"][place]
            table["network"] = pa.DictionaryArray.from_arrays(pa.array(np.where(winner < 0, len(names), winner), pa.int32()), keys)
            table["count"] = pa.array(columns["star"][place].astype(np.int8))
            table["counts_tied"] = pa.array(columns["ties"][place].astype(np.int8))
            for name in ("price", "coverage"):
                values = columns[name][place]
                table[name] = pa.array(values, mask=np.isnan(values))
            table = pa.table(table)
            writer = writer or pq.ParquetWriter(path, table.schema, compression="zstd")
            writer.write_table(table)
    finally:
        if writer:
            writer.close()


def results_book(path: Path, result: dict) -> None:
    """The answer as a workbook, for anyone who works in Excel."""
    book, bold = Workbook(), Font(bold=True)
    sheet, answer = book.active, result["answer"]
    sheet.title = "Answer"
    for line in ([result["title"], None], ["Goal", result["goal"]], ["Status", answer["status"]], ["Warehouses", answer["count"]], ["Where", "; ".join(answer["names"])],
                 ["Yearly price, expected", answer["price"]], ["Yearly price, 1-in-10 low", answer["low"]], ["Yearly price, 1-in-10 high", answer["high"]],
                 ["Orders inside the promise", answer["coverage"]], ["Scenarios where it stays inside every limit", answer["passes"]], ["Engine", result["engine"]["id"]]):
        sheet.append(line)
    for name, rows in (
        ("Sites", [["Site", "Region", "Space m2", "Space low", "Space high", "Tonnes a year", "Customers"],
                   *[[s["name"], s["region"], s["area"], s["area_low"], s["area_high"], s["tonnes"], s["customers"]] for s in answer["sites"]]]),
        ("Endings", [["Ending", "Price", "Coverage", "Inside every limit", "Best network then", "Its price"],
                     *[[e["label"], e["price"], e["coverage"], e["meets_limits"], "; ".join(e["best_network"]["names"]) if e["best_network"] else "none", e["best_price"]] for e in result["endings"]]]),
        ("Ranking", [["Rank", "Network", "Count", "Truck out", "Truck in", "Average price", "Low", "High", "Coverage", "Inside limits, share of scenarios", "Wins, share of scenarios"],
                     *[[k, "; ".join(r["names"]), r["count"], r["truck_out"], r["truck_in"], r["average"], r["low"], r["high"], r["coverage"], r["passes"], r["wins"]]
                       for k, r in enumerate(result["ranking"], 1)]]),
        ("By count", [["Count", "Price", "Freight", "Rent", "Handling", "Fixed", "Coverage", "Inside every limit"],
                      *[[c["count"], c["price"], *c["parts"].values(), c["coverage"], c["meets_limits"]] for c in result["curve"]]]),
        ("What moves it", [["Input", "Kind", "Lowest price", "Highest price", "Swing", "Changes the winner"],
                           *[[d["name"], d["kind"], d["low"], d["high"], d["swing"], d["flips"]] for d in result["drivers"]]]),
    ):
        page = book.create_sheet(name)
        for row in rows:
            page.append(row)
        for cell in page[1]:
            cell.font = bold
        page.freeze_panes = "A2"
        for column in page.columns:
            page.column_dimensions[column[0].column_letter].width = min(48, max(12, max(len(str(c.value or "")) for c in column) + 2))
            for cell in column[1:]:
                if isinstance(cell.value, float):
                    cell.number_format = "#,##0" if abs(cell.value) >= 100 else "0.000"
    sheet["A1"].font = Font(bold=True, size=14)
    sheet.column_dimensions["A"].width, sheet.column_dimensions["B"].width = 42, 60
    for row in sheet.iter_rows(min_row=6, max_row=8, min_col=2, max_col=2):
        row[0].number_format = "#,##0"
    book.save(path)


def seal(target: Path, result: dict, folder: Path, password: str) -> dict:
    """Lock the small part and the full part, and put them side by side in one ZIP."""
    inside = {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        (temp / "manifest.json").write_text(json.dumps({"format": 1, "frame": __version__, "files": inside}, indent=1))
        with zipfile.ZipFile(temp / "full.zip", "w", zipfile.ZIP_DEFLATED) as box:
            box.write(temp / "manifest.json", "manifest.json")
            for name in inside:
                box.write(folder / name, name)
        with zipfile.ZipFile(temp / "view.zip", "w", zipfile.ZIP_DEFLATED) as box:
            box.writestr("result.json", json.dumps(result, ensure_ascii=False, allow_nan=False))
        for part in ("view", "full"):
            lock(temp / f"{part}.zip", temp / f"{part}.lock", password)
        made = temp / "pack.zip"
        with zipfile.ZipFile(made, "w", zipfile.ZIP_STORED) as box:
            box.writestr("README.txt", README)
            box.write(temp / "view.lock", "view.lock")
            box.write(temp / "full.lock", "full.lock")
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(".part")
        shutil.copyfile(made, part)
        part.replace(target)
    return {"files": len(inside), "bytes": target.stat().st_size}


def open_view(path: Path, password: str) -> dict:
    with tempfile.TemporaryDirectory() as temp:
        inner = _part(path, "view.lock", password, Path(temp))
        with zipfile.ZipFile(inner) as box:
            return json.loads(box.read("result.json"))


def open_full(path: Path, password: str, target: Path) -> list[str]:
    """Unlock the full part into a new folder and check every file against the manifest."""
    if target.exists() and any(target.iterdir()):
        raise ContractError(f"{target} already holds files. Choose an empty folder.")
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with tempfile.TemporaryDirectory() as temp:
        inner = _part(path, "full.lock", password, Path(temp))
        with zipfile.ZipFile(inner) as box:
            manifest = json.loads(box.read("manifest.json"))["files"]
            for name in box.namelist():
                place = (root / name).resolve()
                if not place.is_relative_to(root):
                    raise ContractError("This file tries to write outside its folder, so it was refused.")
                if name != "manifest.json" and manifest.get(name) != hashlib.sha256(box.read(name)).hexdigest():
                    raise ContractError(f"{name} does not match the manifest, so the file was changed.")
            box.extractall(root)
    return sorted(manifest)


def _part(path: Path, name: str, password: str, temp: Path) -> Path:
    try:
        with zipfile.ZipFile(path) as box, box.open(name) as src, open(temp / name, "wb") as out:
            shutil.copyfileobj(src, out)
    except (zipfile.BadZipFile, KeyError):
        raise ContractError("This is no SCND result file.") from None
    unlock(temp / name, temp / "open.zip", password)
    return temp / "open.zip"


def zip_bytes(folder: Path) -> bytes:
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", zipfile.ZIP_DEFLATED) as box:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                box.write(path, path.relative_to(folder))
    return memory.getvalue()
