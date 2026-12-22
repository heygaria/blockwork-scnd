"""Run a plan on this machine: many workers, saved as it goes, so a stopped run carries on where it was."""

import json
import multiprocessing as mp
import os
import time
from pathlib import Path

import numpy as np

from blockwork_scnd.job import Job

TASK_SECONDS = 4.0  # aim for tasks this long: short enough to show progress, long enough to be worth handing out
_worker: dict = {}


def save_job(folder: Path, engine_folder: Path, case: dict, rows: list, events: list, plan: dict, networks: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "job.json").write_text(json.dumps({"engine": str(Path(engine_folder).resolve()), "case": case, "rows": rows, "events": events, "plan": plan}, ensure_ascii=False))
    np.savez(folder / "networks.npz", **networks)


def _open(folder: str) -> None:
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    body = json.loads((Path(folder) / "job.json").read_text())
    with np.load(Path(folder) / "networks.npz") as held:
        networks = dict(held)
    _worker.update(folder=Path(folder), job=Job(body["engine"], body["case"], body["rows"], body["events"]), plan=body["plan"], networks=networks, kept={})


def scenarios_of(job: Job, plan: dict, start: int, count: int) -> dict:
    if plan["mode"] == "every":
        return job.grid(plan["factors"], plan["events"], start, count)
    if "sample" not in _worker:
        _worker["sample"] = job.sample(plan["scenarios"], plan["seed"])
    return {k: (None if v is None else v[start:start + count]) for k, v in _worker["sample"].items()}


def _task(place: tuple) -> dict:
    """One block of scenarios. Its result is written whole or not at all."""
    number, start, count = place
    job, networks, folder = _worker["job"], _worker["networks"], _worker["folder"]
    began = time.perf_counter()
    scenarios = scenarios_of(job, _worker["plan"], start, count)
    size = len(networks["n"])
    totals = {k: np.zeros(size) for k in ("price", "objective", "passes", "wins", "coverage")}
    columns = {"star": np.empty(count, np.int16), "winner": np.empty(count, np.int32), "price": np.empty(count), "coverage": np.empty(count), "ties": np.empty(count, np.int16)}
    for part, r in job.run_many(networks, scenarios, _worker["kept"]):
        rows, line = len(part), np.arange(len(part))
        weight = scenarios["weight"][part]
        cover = job.table(r["values"], "coverage", (rows, size)) if "coverage" in r["values"] else np.full((rows, size), np.nan)
        totals["price"] += weight @ r["price"]
        totals["objective"] += weight @ r["objective"]
        totals["passes"] += weight @ r["ok"]
        totals["coverage"] += weight @ np.nan_to_num(cover)
        found = r["winner"] >= 0
        np.add.at(totals["wins"], r["winner"][found], weight[found])
        columns["star"][part], columns["winner"][part] = r["star"], r["winner"]
        columns["price"][part] = np.where(found, r["price"][line, r["winner"]], np.nan)
        columns["coverage"][part] = np.where(found, cover[line, r["winner"]], np.nan)
        columns["ties"][part] = np.broadcast_to(r["answers"].get("tie")[1], (rows, len(r["counts"]))).sum(1)
    out = {f"total_{k}": v for k, v in totals.items()} | columns
    out["weight"] = scenarios["weight"]
    path = folder / "blocks" / f"{number:06d}.npz"
    part = path.with_suffix(f".{os.getpid()}.part")
    with open(part, "wb") as handle:
        np.savez(handle, **out)
    part.replace(path)
    return {"number": number, "count": count, "seconds": time.perf_counter() - began}


def workers_here() -> int:
    """Leave one core for the person using the machine."""
    return max(1, (os.cpu_count() or 2) - 1)


def tasks_of(plan: dict) -> list:
    alone = plan["seconds"] * max(1.0, plan["workers"] * 0.8) / plan["scenarios"]  # one core, one scenario
    size = max(1, int(TASK_SECONDS / max(alone, 1e-9)), plan["scenarios"] // 20_000 + 1)
    return [(k, start, min(size, plan["scenarios"] - start)) for k, start in enumerate(range(0, plan["scenarios"], size))]


def run(folder: Path, workers: int, on_progress=None, should_stop=None) -> bool:
    """Work through every unfinished block. True when all are done, False when stopped early."""
    folder = Path(folder)
    plan = json.loads((folder / "job.json").read_text())["plan"]
    (folder / "blocks").mkdir(exist_ok=True)
    tasks = tasks_of(plan)
    done = {int(p.stem) for p in (folder / "blocks").glob("*.npz")}
    left = [t for t in tasks if t[0] not in done]
    finished = sum(t[2] for t in tasks if t[0] in done)
    began, fresh = time.time(), 0

    def report():
        if on_progress:
            rate = fresh / max(time.time() - began, 1e-9)
            on_progress({"done": finished, "total": plan["scenarios"], "seconds_left": (plan["scenarios"] - finished) / rate if fresh else None})

    report()
    if left:
        with mp.get_context("spawn").Pool(min(workers, len(left)), _open, (str(folder),)) as pool:
            for result in pool.imap_unordered(_task, left):
                finished += result["count"]
                fresh += result["count"]
                report()
                if should_stop and should_stop():
                    pool.terminate()
                    return False
    return True


def gather(folder: Path) -> dict:
    """Every block, added up in order."""
    folder, totals, columns = Path(folder), {}, {}
    for path in sorted((folder / "blocks").glob("*.npz")):
        with np.load(path) as block:
            for name in block.files:
                if name.startswith("total_"):
                    totals[name[6:]] = totals.get(name[6:], 0) + block[name]
                else:
                    columns.setdefault(name, []).append(block[name])
    return {"totals": totals, "columns": {k: np.concatenate(v) for k, v in columns.items()}}
