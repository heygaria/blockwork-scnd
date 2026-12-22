"""The numbers must not depend on how the work is cut up, stopped or moved."""

import json

import numpy as np
import pytest
from conftest import PASSWORD, prepare

import blockwork_scnd.job as job_module
from blockwork_scnd import execute, milp, pack
from blockwork_scnd.contract import ContractError
from blockwork_scnd.job import Job
from blockwork_scnd.workspace import replay


def open_job(space, engine):
    first = space._load("kettles", f"engines/{engine}/first.json")
    return Job(space.engine_folder("kettles", engine), space.case("kettles"), first["rows"], first["events"])


def answers(job, networks, scenarios):
    size = len(scenarios["weight"])
    price, winner, star = np.empty((size, len(networks["n"]))), np.empty(size, int), np.empty(size, int)
    for rows, r in job.run_many(networks, scenarios):
        price[rows], winner[rows], star[rows] = r["price"], r["winner"], r["star"]
    return price, winner, star


def test_block_size_changes_nothing(study, monkeypatch):
    """A block of one scenario once reused the last scenario's prices. It must never again."""
    space, engine, _ = study
    job = open_job(space, engine)
    networks, _ = job.networks()
    scenarios = job.sample(400, 5)
    price, winner, star = answers(job, networks, scenarios)
    for cells in (1, 5_000, 40_000):
        monkeypatch.setattr(job_module, "BLOCK_CELLS", cells)
        other = answers(job, networks, scenarios)
        assert np.array_equal(price, other[0]) and np.array_equal(winner, other[1]) and np.array_equal(star, other[2])


def test_grouped_run_equals_one_by_one(study):
    """Shared distances save time. Each scenario worked out alone, from nothing, must agree."""
    space, engine, _ = study
    job = open_job(space, engine)
    networks, _ = job.networks()
    scenarios = job.sample(25, 9)
    price, _, _ = answers(job, networks, scenarios)
    for k in range(25):
        alone = {n: (None if v is None else v[k:k + 1]) for n, v in scenarios.items()}
        assert np.array_equal(job.evaluate(networks, alone, {})["price"][0], price[k])


def test_every_combination_is_counted_once(study):
    space, engine, _ = study
    job = open_job(space, engine)
    factors, events = job.model.open[:3], job.model.tested_events()[:1]
    made = job.grid(factors, events)
    assert len(made["weight"]) == 27 * len(job.model.event_levels(events[0]))
    assert np.isclose(made["weight"].sum(), 1)
    rows = np.hstack([made["levels"], made["events"]])
    assert len(np.unique(rows, axis=0)) == len(rows)


def test_network_count_matches_the_list(study):
    space, engine, _ = study
    job = open_job(space, engine)
    assert job.model.count_networks() == len(job.model.networks()["n"])


def test_stopped_run_carries_on_to_the_same_answer(tmp_path):
    space, engine, sheet = prepare(tmp_path)
    space.read_sheet("kettles", engine, sheet)
    space.plan("kettles", engine, minutes=0.05, workers=1)
    whole, broken = space.start("kettles", engine), None
    assert execute.run(whole, 2)
    broken = whole.with_name(whole.name[:-6] + "000000")
    broken.mkdir()
    for name in ("job.json", "networks.npz"):
        (broken / name).write_bytes((whole / name).read_bytes())
    body = json.loads((broken / "job.json").read_text())
    body["plan"]["seconds"] *= 6  # smaller blocks, so there is something left to stop
    (broken / "job.json").write_text(json.dumps(body))
    stops = iter([False, True])
    assert execute.run(broken, 1, should_stop=lambda: next(stops)) is False
    with pytest.raises(ContractError, match="unfinished"):
        space.finish("kettles", broken, PASSWORD)
    assert execute.run(broken, 2)
    a, b = execute.gather(whole), execute.gather(broken)
    assert all(np.array_equal(a["columns"][k], b["columns"][k], equal_nan=a["columns"][k].dtype.kind == "f") for k in a["columns"])


def test_finished_file_replays(finished, tmp_path):
    names = pack.open_full(finished["zip"], PASSWORD, tmp_path / "open")
    assert {"job.json", "networks.npz", "result.json", "results.xlsx", "scenarios.parquet", "checked-sheet.xlsx", "engine/engine.lock.json"} <= set(names)
    assert any(n.endswith("twin.c") for n in names) and any(n.endswith("twin.js") for n in names)
    again = replay(tmp_path / "open", 500)
    assert again["checked"] == again["same"] == 500


def test_changed_function_stops_the_engine(finished, tmp_path):
    pack.open_full(finished["zip"], PASSWORD, tmp_path / "open")
    code = next((tmp_path / "open" / "engine" / "functions").glob("*/python.py"))
    code.write_text(code.read_text() + "\n# changed\n")
    with pytest.raises(ContractError, match="has changed since"):
        replay(tmp_path / "open", 10)


def test_result_names_the_best_average(finished):
    result = pack.open_view(finished["zip"], PASSWORD)
    best = result["ranking"][0]
    assert result["answer"]["names"] == best["names"]
    allowed = [r["average"] for r in result["ranking"] if r["meets_limits"]]
    assert best["average"] == min(allowed)
    assert result["answer"]["low"] <= result["answer"]["mid"] <= result["answer"]["high"]
    assert [e["label"] for e in result["endings"]] == ["best", "expected", "worst"]
    assert result["endings"][0]["price"] <= result["endings"][1]["price"] <= result["endings"][2]["price"]


def test_solver_finds_what_the_full_list_finds(study, monkeypatch):
    space, engine, _ = study
    job = open_job(space, engine)
    every = job.model.networks()
    r = job.evaluate(every, job.model.expected(), {})
    best = tuple(every["site"][r["winner"][0]])
    found = milp.pool(job, 60, worlds=2)
    assert best in {tuple(row) for row in found["site"]}
    monkeypatch.setattr(job_module, "MOST_NETWORKS", 10)
    _, about = job.networks()
    assert about["by"] == "solver" and about["possible"] == len(every["n"]) and about["tested"] < about["possible"]


def test_custom_rule_is_a_hard_limit(tmp_path):
    space, engine, _ = prepare(tmp_path)
    path = tmp_path / "cases" / "kettles" / "case.json"
    case = json.loads(path.read_text())
    free = open_job(space, engine)
    networks, _ = free.networks()
    roomy = free.evaluate(networks, free.model.expected(), {})
    space_used = free.table(roomy["values"], "area_network", roomy["price"].shape)[0] if "area_network" in free.gives else roomy["price"][0]
    name = "area_network" if "area_network" in free.gives else "price"
    edge = float(np.sort(space_used)[3])
    case["rules"] = [{"name": "Tight", "value": name, "at_most": edge}]
    path.write_text(json.dumps(case))
    tight = open_job(space, engine).evaluate(networks, free.model.expected(), {})
    assert tight["ok"][0].sum() <= 4 and (space_used[tight["ok"][0]] <= edge).all()
