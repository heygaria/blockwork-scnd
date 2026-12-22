"""One working folder: libraries, the World Model, and a folder for each case with its engines, sheets and runs."""

import datetime as dt
import json
import math
import re
import shutil
from pathlib import Path

import numpy as np

from blockwork_scnd import __version__, blocks, execute, pack, results, sheet
from blockwork_scnd.assemble import assemble, judged_by
from blockwork_scnd.chooser import chooser_for
from blockwork_scnd.contract import ContractError, base_name
from blockwork_scnd.job import Job
from blockwork_scnd.library import Library, fingerprint
from blockwork_scnd.lock import Gate
from blockwork_scnd.model import BESIDE_TODAY, CURVES, GOALS, SUPPLIED, check_case, facts_of
from blockwork_scnd.world import World

FRAME = Path(__file__).resolve().parents[2]
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
LATER = {"swap_freight", "swap_rent", "first_freight", "first_fixed", "best_serve_km", "by_count_objective", "by_count_hard_ok"}


def frame_folder(name: str) -> Path:
    """A folder that ships with the frame: from the package when installed, from the repo when working in it."""
    inside = Path(__file__).resolve().parent / "shipped" / name
    return inside if inside.exists() else FRAME / (".claude/skills" if name == "skills" else name)


def supplied(case: dict) -> set:
    names = {n for n in SUPPLIED if n not in ("promise_hours", "promise_share", "budget", "today_cost", "today_distance", "sales", "known_km")} | set(CURVES) | LATER
    if case.get("promise"):
        names |= {"promise_hours", "promise_share"}
    if case.get("budget"):
        names.add("budget")
    if (case.get("today") or {}).get("cost") is not None:
        names.add("today_cost")
    if case.get("sales"):
        names.add("sales")
    if case.get("roads"):
        names.add("known_km")
    return names


def other_goals(library: Library, engine, case: dict) -> dict:
    """The same engine under every other goal this brief could have had, so the result can say what each would choose."""
    out = {}
    for goal in GOALS:
        other = case | {"goal": goal}
        if goal == case["goal"] or check_case(other) or (goal in BESIDE_TODAY and not other.get("today")):
            continue
        made = judged_by(library, engine, library.facts | facts_of(other), supplied(other))
        if made:
            out[goal] = made
    return out


def numbers_in(lock: dict) -> dict:
    """Every number an isolated engine may ask for, the ones behind the other goals included."""
    return lock["variables"] | lock.get("rule_variables", {})


def isolate(library: Library, engine, target: Path, case: dict | None = None) -> dict:
    """Copy an engine's functions out of the library, with a fingerprint for each, so nothing can change under it."""
    if target.exists():
        shutil.rmtree(target)
    (target / "functions").mkdir(parents=True)
    rules = other_goals(library, engine, case) if case else {}
    more = sorted({f for r in rules.values() for f in r["functions"]} - set(engine.functions))
    rows = []
    for number, name in enumerate([*engine.functions, *more], 1):
        card = library.cards[name]
        shutil.copytree(card.folder, target / "functions" / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        rows.append({"id": name, "order": number, "name": card.name, "does": card.does, "stage": card.stage, "group": card.group, "version": card.version,
                     "job": library.job(card), "twin": card.twin, "fingerprint": fingerprint(target / "functions" / name)})
    size = len(engine.functions)
    passed = {base_name(p.name) for r in rows for p in (*library.cards[r["id"]].needs, *library.cards[r["id"]].gives)}
    lock = {"engine": engine.id, "frame": __version__, "functions": rows[:size], "others": rows[size:], "rules": rules, "aliases": engine.aliases, "choices": engine.choices,
            "core_jobs": {c.id: library.job(c) for c in library.cards.values() if not c.core and c.id != library.job(c)},
            "variables": {n: library.variables[n] for n in engine.variables},
            "rule_variables": {n: library.variables[n] for n in sorted({n for r in rules.values() for n in r["variables"]} - set(engine.variables))},
            "words": {n: said for n, said in library.words.items() if n in passed}, "look": library.look, "private": library.private}
    (target / "engine.lock.json").write_text(json.dumps(lock, indent=1, ensure_ascii=False))
    return lock


def clean(value):
    """JSON has no infinity or missing number, so those become null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        config = self.root / "scnd.json"
        self.config = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
        self.gate = Gate(self.root / ".scnd" / "gate.json")
        self._world = None
        self._library = None

    def library(self) -> Library:
        if self._library is None:
            named = self.config.get("libraries", ["sample"])
            folders = [frame_folder("library") / n if n in ("sample", "world") else (self.root / n) for n in named]
            if "world" not in named:
                folders.append(frame_folder("library") / "world")
            self._library = Library(folders)
        return self._library

    def world(self) -> World:
        if self._world is None:
            self._world = World(self.root / "world" / "world.sqlite")
            for folder in self.library().folders:
                self._world.seed(folder)
        return self._world

    # --- Cases -------------------------------------------------------------------------------------------------------

    def cases(self) -> list[dict]:
        out = []
        for path in sorted((self.root / "cases").glob("*/case.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            out.append({"id": path.parent.name, "title": case.get("title", path.parent.name), "sample": bool(case.get("sample"))})
        return out

    def folder(self, case_id: str) -> Path:
        if not SLUG.match(case_id):
            raise ContractError("A case name uses small letters, digits and dashes.")
        return self.root / "cases" / case_id

    def case(self, case_id: str) -> dict:
        path = self.folder(case_id) / "case.json"
        if not path.exists():
            raise ContractError(f"There is no case called {case_id}.")
        case = json.loads(path.read_text(encoding="utf-8"))
        problems = check_case(case)
        if problems:
            raise ContractError("\n".join(problems))
        return case

    def add_sample(self) -> list[str]:
        """Copy every library's sample case in, unless it is there already."""
        added = []
        for folder in self.library().folders:
            for path in sorted((folder / "cases").glob("*.json")):
                target = self.folder(path.stem) / "case.json"
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
                    added.append(path.stem)
        return added

    def _save(self, case_id: str, name: str, body) -> None:
        path = self.folder(case_id) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(clean(body), ensure_ascii=False, indent=1))
        part.replace(path)

    def _load(self, case_id: str, name: str):
        path = self.folder(case_id) / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def events(self, case: dict) -> list[dict]:
        """The disruptions this case looks at: the ones its brief names, or all of them."""
        named, months = case.get("disruptions"), {m["id"] for m in case.get("calendar") or []}

        def fits(event):
            """One tied to a kind of month joins on its own only when the brief's calendar has that kind."""
            tied = event.get("applies", {}).get("months")
            return event.get("use", "Use") == "Use" and (not tied or bool(months & set(tied)))

        return [e for e in self.world().events() if (fits(e) if named is None else e["id"] in named)]

    # --- Step 2: twenty engines, compared on this case --------------------------------------------------------------------

    def build_engines(self, case_id: str, count: int = 20, on_progress=None) -> dict:
        library, case = self.library(), self.case(case_id)
        made = assemble(library, library.facts | facts_of(case), supplied(case), chooser_for(self.root), count)
        base = self.folder(case_id) / "candidates"
        if base.exists():
            shutil.rmtree(base)
        rows = []
        for number, engine in enumerate(made["engines"], 1):
            folder = base / engine.id
            isolate(library, engine, folder, case)
            row = {"id": engine.id, "rank": number, "fit": engine.score, "choices": engine.choices, "functions": len(engine.functions), "why": engine.reasons}
            try:
                row |= self._first_look(case, folder)
            except ContractError as error:
                row |= {"problem": str(error)}
            rows.append(row)
            if on_progress:
                on_progress(number, len(made["engines"]))
        names = {c.id: c.name for c in library.cards.values()} | {"leave out": "Left out"}
        body = {"engines": rows, "possible": made["possible"], "refused": len(made["refused"]), "names": names,
                "decisions": [{k: d[k] for k in ("job", "question", "by", "shares", "note")} for d in made["decisions"]], "made": dt.datetime.now().isoformat(timespec="seconds")}
        self._save(case_id, "engines.json", body)
        return body

    def _first_look(self, case: dict, folder: Path) -> dict:
        """Run one candidate on the case at its expected numbers, so all twenty can be compared like for like."""
        lock = json.loads((folder / "engine.lock.json").read_text())
        numbers = numbers_in(lock)
        rows = sheet.first_rows(case, numbers, list(numbers), self.world())
        job = Job(folder, case, rows, self.events(case))
        if job.suggest():  # compare each engine on the hubs it suggests itself
            job = Job(folder, case, sheet.first_rows(case, numbers, list(numbers), self.world(), job.suggested), self.events(case))
        networks, _ = job.networks(quick=True)
        r = job.evaluate(networks, job.model.expected(), {}, check=True)
        k = int(r["winner"][0])
        if k < 0:
            best = int(np.where(r["ok"][0], r["objective"][0], r["objective"][0] + 1e30).argmin())
            seen = results.detail(job, networks, best, job.model.expected())
            return {"meets_limits": False, "answer": results.describe(job, networks, best), "price": seen["price"], "coverage": seen["coverage"],
                    "space": sum(seen["area"]["mid"] or [0]), "tied": 0}
        seen = results.detail(job, networks, k, job.model.expected())
        return {"meets_limits": True, "answer": results.describe(job, networks, k), "price": seen["price"], "coverage": seen["coverage"],
                "space": sum(seen["area"]["mid"] or [0]), "tied": int(np.asarray(r["answers"].get("tie")[1]).sum())}

    def engines(self, case_id: str) -> dict | None:
        return self._load(case_id, "engines.json")

    # --- Step 3: isolate the one the expert picked ---------------------------------------------------------------------------

    def pick(self, case_id: str, engine_id: str) -> Path:
        source = self.folder(case_id) / "candidates" / engine_id
        if not re.match(r"^ENG-[0-9A-F]{8}$", engine_id) or not source.exists():
            raise ContractError(f"{engine_id} is not among this case's engines. Build them again.")
        target = self.folder(case_id) / "engines" / engine_id
        if not target.exists():
            shutil.copytree(source, target)
        self._save(case_id, "picked.json", {"engine": engine_id, "when": dt.datetime.now().isoformat(timespec="seconds")})
        return target

    def picked(self, case_id: str) -> str | None:
        held = self._load(case_id, "picked.json")
        return held["engine"] if held else None

    def engine_folder(self, case_id: str, engine_id: str) -> Path:
        folder = self.folder(case_id) / "engines" / engine_id
        if not re.match(r"^ENG-[0-9A-F]{8}$", engine_id) or not folder.exists():
            raise ContractError(f"{engine_id} has not been picked for this case.")
        return folder

    # --- Step 5: the sheet -------------------------------------------------------------------------------------------------------

    def make_sheet(self, case_id: str, engine_id: str) -> Path:
        case, folder = self.case(case_id), self.engine_folder(case_id, engine_id)
        lock = json.loads((folder / "engine.lock.json").read_text())
        numbers = numbers_in(lock)
        names, events = list(numbers), self.events(case)
        rows = sheet.first_rows(case, numbers, names, self.world())
        job = Job(folder, case, rows, events)
        if job.suggest():
            rows = sheet.first_rows(case, numbers, names, self.world(), job.suggested)
        self._save(case_id, f"engines/{engine_id}/first.json", {"rows": rows, "events": events, "suggested": job.suggested})
        path = folder / f"numbers-{case_id}.xlsx"
        sheet.write(path, case, numbers, rows, events, engine_id)
        return path

    def to_research(self, case_id: str, engine_id: str, grade: str = "D") -> list[dict]:
        """The sheet's weakest estimates, with what each one is and where it applies."""
        first, case = self._load(case_id, f"engines/{engine_id}/first.json"), self.case(case_id)
        variables = numbers_in(json.loads((self.engine_folder(case_id, engine_id) / "engine.lock.json").read_text()))
        return [{"variable": r["variable"], "item": r["item"], "label": variables[r["variable"]]["label"], "for": sheet.item_name(case, variables[r["variable"]], r["item"]),
                 "unit": variables[r["variable"]]["unit"], **{k: r[k] for k in ("low", "expected", "high", "source", "grade")}}
                for r in first["rows"] if r["variable"] in variables and r["grade"] >= grade]

    def fill_sheet(self, case_id: str, engine_id: str, found: list[dict]) -> int:
        """Put researched estimates into the sheet. Each needs low, expected, high, a source and a grade."""
        first = self._load(case_id, f"engines/{engine_id}/first.json")
        if first is None:
            raise ContractError("Make the sheet first.")
        case, folder = self.case(case_id), self.engine_folder(case_id, engine_id)
        variables = numbers_in(json.loads((folder / "engine.lock.json").read_text()))
        rows = {(r["variable"], r["item"]): r for r in first["rows"]}
        for new in found:
            key = (new.get("variable"), new.get("item"))
            if key not in rows or key[0] not in variables:
                raise ContractError(f"{key[0]} for {key[1]} is not on this sheet.")
            low, expected, high = (float(new[k]) for k in ("low", "expected", "high"))
            if not low <= expected <= high:
                raise ContractError(f"{key[0]} for {key[1]}: low, expected and high must rise in that order.")
            if not str(new.get("source", "")).strip() or new.get("grade") not in ("A", "B", "C", "D"):
                raise ContractError(f"{key[0]} for {key[1]}: give the page or person it came from, and a grade from A to D.")
            rows[key].update(low=low, expected=expected, high=high, source=new["source"], grade=new["grade"])
        self._save(case_id, f"engines/{engine_id}/first.json", first)
        sheet.write(folder / f"numbers-{case_id}.xlsx", case, variables, first["rows"], first["events"], engine_id)
        return len(found)

    def add_rates(self, found: list[dict]) -> int:
        """File market rates in the World Model. Each new sheet then shows them beside its own estimates."""
        known = self.library().variables
        for new in found:
            where = f"{new.get('variable')} for {new.get('item')}"
            if new.get("variable") not in known:
                raise ContractError(f"{where}: no function in this library asks for that number.")
            if new.get("unit") != known[new["variable"]]["unit"]:
                raise ContractError(f"{where}: the unit must be {known[new['variable']]['unit']}. Convert the rate first.")
            if not all(isinstance(new.get(k), (int, float)) for k in ("low", "expected", "high")) or not new.get("item"):
                raise ContractError(f"{where}: give the item, low, expected and high.")
        for new in found:
            self.world().add_fact(new["variable"], new["item"], [new[k] for k in ("low", "expected", "high")], new["unit"], new.get("source", ""), new.get("grade", ""), "market", new.get("seen_on"))
        return len(found)

    def read_sheet(self, case_id: str, engine_id: str, path: Path) -> dict:
        first = self._load(case_id, f"engines/{engine_id}/first.json")
        if first is None:
            raise ContractError("Download the sheet from this engine first.")
        folder = self.engine_folder(case_id, engine_id)
        variables = numbers_in(json.loads((folder / "engine.lock.json").read_text()))
        rows, events, notes = sheet.read(path, variables, first["rows"], first["events"])
        Job(folder, self.case(case_id), rows, events)  # raises when the sheet leaves nothing to run
        learned = sheet.learn(rows, variables, self.world(), dt.date.today().isoformat())
        kept = folder / f"checked-{case_id}.xlsx"
        if Path(path).resolve() != kept.resolve():
            shutil.copyfile(path, kept)
        numbers = [r for r in rows if r["variable"] in variables]
        body = {"rows": rows, "events": events, "notes": notes, "learned": learned,
                "summary": {"numbers": len(numbers), "yours": sum(r["yours"] is not None and r["use"] == "Use" for r in numbers), "ignored": sum(r["use"] == "Ignore" for r in numbers),
                            "hubs": sum(r["variable"] == "hub" and r["use"] == "Use" for r in rows), "trucks": sum(r["variable"] == "truck" and r["use"] == "Use" for r in rows)}}
        self._save(case_id, f"engines/{engine_id}/checked.json", body)
        (folder / "plan.json").unlink(missing_ok=True)
        return body

    # --- Step 6: count, then run -----------------------------------------------------------------------------------------------------

    def plan(self, case_id: str, engine_id: str, minutes: float = 50, workers: int | None = None) -> dict:
        checked = self._load(case_id, f"engines/{engine_id}/checked.json")
        if checked is None:
            raise ContractError("Upload the checked sheet first.")
        workers = workers or execute.workers_here()
        job = Job(self.engine_folder(case_id, engine_id), self.case(case_id), checked["rows"], checked["events"])
        plan = clean(job.plan(minutes, workers))
        plan["labels"] = {n: job.model.label(n) for n in job.model.open} | {e["id"]: e["name"] for e in job.model.events}
        np.savez(self.engine_folder(case_id, engine_id) / "networks.npz", **job.planned)
        self._save(case_id, f"engines/{engine_id}/plan.json", plan)
        return plan

    def start(self, case_id: str, engine_id: str) -> Path:
        """Write the job down. The run itself can then stop and carry on."""
        plan, checked = (self._load(case_id, f"engines/{engine_id}/{n}.json") for n in ("plan", "checked"))
        if plan is None or checked is None:
            raise ContractError("Count the scenarios first.")
        folder = self.engine_folder(case_id, engine_id)
        with np.load(folder / "networks.npz") as held:
            networks = dict(held)
        run = self.folder(case_id) / "runs" / f"{engine_id}-{dt.datetime.now():%Y%m%d-%H%M%S}"
        execute.save_job(run, folder, self.case(case_id), checked["rows"], checked["events"], plan, networks)
        return run

    def finish(self, case_id: str, run: Path, password: str) -> Path:
        """Turn finished blocks into the answer and the locked ZIP."""
        body = json.loads((run / "job.json").read_text())
        plan, engine_folder = body["plan"], Path(body["engine"])
        with np.load(run / "networks.npz") as held:
            networks = dict(held)
        job = Job(engine_folder, body["case"], body["rows"], body["events"])
        gathered = execute.gather(run)
        if len(gathered["columns"]["weight"]) != plan["scenarios"]:
            raise ContractError("This run has unfinished blocks. Press Continue.")
        lock, checked = job.lock, self._load(case_id, f"engines/{engine_folder.name}/checked.json")
        names = self.engines(case_id) or {"names": {}}
        engine = {"id": lock["engine"], "frame": lock["frame"], "functions": [{k: f[k] for k in ("id", "name", "does", "stage", "group", "twin")} for f in lock["functions"]],
                  "choices": [{"job": k, "pick": v, "name": f"Without: {names['names'].get(k, k)}" if v == "leave out" else names["names"].get(v, v)} for k, v in lock["choices"].items()]}
        labels = numbers_in(lock)
        human = [{"name": labels[r["variable"]]["label"], "for": sheet.item_name(body["case"], labels[r["variable"]], r["item"]), "value": r["yours"], "estimate": r["expected"],
                  "unit": labels[r["variable"]]["unit"]} for r in body["rows"] if r["variable"] in labels and r["yours"] is not None and r["use"] == "Use"]
        ignored = [{"name": labels[r["variable"]]["label"], "for": sheet.item_name(body["case"], labels[r["variable"]], r["item"]),
                    "means": labels[r["variable"]]["ignore_means"]} for r in body["rows"] if r["variable"] in labels and r["use"] == "Ignore"]
        grades = {g: sum(r.get("grade") == g and r["yours"] is None for r in body["rows"] if r["variable"] in labels) for g in "ABCD"}
        result = clean(results.build(job, networks, plan, gathered, engine=engine, notes=(checked or {}).get("notes", []),
                                     checked={"human": human, "ignored": ignored, "grades": grades})
                       | {"market": blocks.market(body["rows"], labels, lambda r: sheet.item_name(body["case"], labels[r["variable"]], r["item"]))})
        panels = json.loads((frame_folder("viewer") / "panels.json").read_text(encoding="utf-8"))
        problems = pack.panels_fit(result, panels)
        if problems:
            raise ContractError("\n".join(problems))
        out = run / "contents"
        if out.exists():
            shutil.rmtree(out)
        out.mkdir()
        shutil.copytree(engine_folder / "functions", out / "engine" / "functions")
        shutil.copyfile(engine_folder / "engine.lock.json", out / "engine" / "engine.lock.json")
        for name in ("job.json", "networks.npz"):
            shutil.copyfile(run / name, out / name)
        for path in engine_folder.glob("checked-*.xlsx"):
            shutil.copyfile(path, out / "checked-sheet.xlsx")
        (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        pack.results_book(out / "results.xlsx", result)
        execute._worker.pop("sample", None)
        pack.scenarios_file(out / "scenarios.parquet", job, networks, plan, gathered["columns"], execute.scenarios_of)
        target = run / f"{case_id}-{lock['engine']}.scnd.zip"
        pack.seal(target, result, out, password)
        shutil.rmtree(out)
        return target


def replay(folder: Path, count: int = 2000) -> dict:
    """Rerun an unpacked result's first scenarios with the engine inside it, and compare every answer."""
    import pyarrow.parquet as pq

    folder = Path(folder)
    body = json.loads((folder / "job.json").read_text())
    with np.load(folder / "networks.npz") as held:
        networks = dict(held)
    job = Job(folder / "engine", body["case"], body["rows"], body["events"])
    execute._worker.pop("sample", None)
    part = execute.scenarios_of(job, body["plan"], 0, count)
    table = pq.read_table(folder / "scenarios.parquet", columns=["price", "count"]).slice(0, count)
    size = len(part["weight"])
    price, star = np.empty(size), np.empty(size, dtype=int)
    for rows, r in job.run_many(networks, part):
        found = r["winner"] >= 0
        price[rows] = np.where(found, r["price"][np.arange(len(rows)), r["winner"]], np.nan)
        star[rows] = r["star"]
    old = table["price"].to_numpy(zero_copy_only=False).astype(float)
    same = np.isclose(price, old, rtol=1e-12, atol=0, equal_nan=True) & (star == table["count"].to_numpy())
    return {"checked": len(price), "same": int(same.sum())}


__all__ = ["GOALS", "Workspace", "isolate", "replay", "supplied"]
