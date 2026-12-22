"""The year, today's network, the rules and the switches: every figure on the page must be one a fresh run gives."""

import copy
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from conftest import PASSWORD

import blockwork_scnd.job as job_module
from blockwork_scnd import blocks, execute, pack, sheet
from blockwork_scnd.contract import ContractError
from blockwork_scnd.job import Job
from blockwork_scnd.library import Library
from blockwork_scnd.model import check_case
from blockwork_scnd.workspace import Workspace, frame_folder, numbers_in

SAMPLE = frame_folder("library") / "sample"
CASE = json.loads((SAMPLE / "cases" / "lanterns.json").read_text())


def engine_for(root: Path, change=None, rates=None) -> tuple:
    """The lantern study with a change to its brief, ready to run."""
    space = Workspace(root)
    space.add_sample()
    case = copy.deepcopy(CASE)
    if change:
        change(case)
    space._save("lanterns", "case.json", case)
    if rates:
        space.add_rates(rates)
    engine = space.build_engines("lanterns", 1)["engines"][0]["id"]
    space.pick("lanterns", engine)
    space.make_sheet("lanterns", engine)
    return space, engine


def open_job(space, engine, settle=None) -> Job:
    first = space._load("lanterns", f"engines/{engine}/first.json")
    for row in first["rows"]:
        if settle and row["variable"] in settle:
            row["yours"] = row[settle[row["variable"]]]
    return Job(space.engine_folder("lanterns", engine), space.case("lanterns"), first["rows"], first["events"])


def price_of(job, *ids) -> float:
    networks, _ = job.networks()
    site = [sorted(job.model.hubs[h]["id"] for h in row if h >= 0) for row in networks["site"]]
    return float(job.evaluate(networks, job.model.expected(), {})["price"][0, site.index(sorted(ids))])


@pytest.fixture(scope="module")
def lanterns(tmp_path_factory):
    root = tmp_path_factory.mktemp("lanterns")
    rates = [{"variable": "rent_rate", "item": h, "unit": "INR per m2 a month", "low": lo, "expected": mid, "high": hi, "source": "Invented second source", "grade": "C"}
             for h, lo, mid, hi in (("mandideep", 205, 240, 300), ("pithampur", 160, 200, 240))]
    space, engine = engine_for(root, rates=rates)
    space.read_sheet("lanterns", engine, space.engine_folder("lanterns", engine) / "numbers-lanterns.xlsx")
    space.plan("lanterns", engine, minutes=0.03, workers=2)
    run = space.start("lanterns", engine)
    assert execute.run(run, 2)
    path = space.finish("lanterns", run, PASSWORD)
    return {"space": space, "engine": engine, "zip": path, "result": pack.open_view(path, PASSWORD)}


# --- The year and today's network ---------------------------------------------------------------------------------------------


def test_a_flat_calendar_is_no_calendar(tmp_path):
    def flat(case):
        case["calendar"] = [{"id": "a", "name": "A", "months": 7}, {"id": "b", "name": "B", "months": 5}]
        case["disruptions"] = []

    def none(case):
        del case["calendar"]
        case["disruptions"] = []

    a, b = (price_of(open_job(*engine_for(tmp_path / n, c)), "aslali", "mandideep") for n, c in (("flat", flat), ("none", none)))
    assert a == pytest.approx(b, rel=1e-12)


def test_the_busiest_month_sets_the_rent(tmp_path):
    def used(case):
        case["space_paid"] = "used"

    peak, spread = (price_of(open_job(*engine_for(tmp_path / n, c)), "aslali") for n, c in (("peak", None), ("used", used)))
    assert peak > spread


def test_block_size_changes_nothing_with_a_calendar(tmp_path, monkeypatch):
    job = open_job(*engine_for(tmp_path))
    networks, _ = job.networks()
    worlds = job.sample(300, 5)

    def answers():
        price, winner = np.empty((300, len(networks["n"]))), np.empty(300, int)
        for rows, r in job.run_many(networks, worlds):
            price[rows], winner[rows] = r["price"], r["winner"]
        return price, winner

    price, winner = answers()
    for cells in (1, 3_000, 50_000):
        monkeypatch.setattr(job_module, "BLOCK_CELLS", cells)
        other = answers()
        assert np.array_equal(price, other[0]) and np.array_equal(winner, other[1])


def test_neighbours_stay_right_when_networks_are_split(tmp_path):
    """The rules compare with today and with the cheapest network, wherever those sit in the list."""
    job = open_job(*engine_for(tmp_path))
    networks, _ = job.networks()
    near = job.model.expected()
    whole = job.evaluate(networks, near, {})
    beside = job.beside(networks, near)
    for k in range(len(networks["n"])):
        alone = job.evaluate({n: a[k:k + 1] for n, a in networks.items()}, near, {}, beside=beside)
        assert alone["price"][0, 0] == whole["price"][0, k] and alone["objective"][0, 0] == whole["objective"][0, k]


def test_mixed_trucks_never_cost_more_than_one_size(tmp_path):
    mixed = price_of(open_job(*engine_for(tmp_path / "all")), "aslali", "pithampur")
    for out in ("out-2t", "out-7t", "out-15t"):
        def only(case, keep=out):
            case["trucks"] = [t for t in case["trucks"] if t["id"] in (keep, "in-24t")]

        assert mixed <= price_of(open_job(*engine_for(tmp_path / out, only)), "aslali", "pithampur") + 1e-6


def test_a_measured_road_replaces_the_estimate(tmp_path):
    def kilometres(case):
        case["roads"] = {"aslali": {"nagpur": 700}}

    job = open_job(*engine_for(tmp_path, kilometres))
    networks, _ = job.networks()
    values = job.evaluate(networks, {**job.model.expected(), "events": job.model.expected()["events"] * 0}, {})["values"]
    alone, place = job.model.today_row(networks), [n["id"] for n in job.model.nodes]
    km = np.asarray(values.get("serve_km")[1])[0, alone, 0, :, 0]
    assert km[place.index("nagpur")] == pytest.approx(700) and km[place.index("surat")] != pytest.approx(262)


def test_a_small_study_tests_every_warehouse(tmp_path):
    space, engine = engine_for(tmp_path)
    rows = space._load("lanterns", f"engines/{engine}/first.json")["rows"]
    assert {r["item"] for r in rows if r["variable"] == "hub"} == {h["id"] for h in CASE["hubs"]}


def test_a_shock_that_always_comes_is_expected():
    chance = {"off": 0, "good": 0.25, "mid": 0.5, "worst": 0.25}
    assert sheet.usual_endings({"likelihood": chance}) == {"best": "good", "expected": "mid", "worst": "worst"}
    assert sheet.usual_endings({"likelihood": chance | {"off": 0.7, "good": 0.1, "mid": 0.1, "worst": 0.1}}) == {"best": "off", "expected": "off", "worst": "worst"}


@pytest.mark.parametrize(("change", "words"), [
    (lambda c: c["roads"].update(nowhere={"surat": 10}), "roads list names nowhere"),
    (lambda c: c["roads"]["aslali"].update(surat=0), "needs its length in km"),
    (lambda c: c["today"].update(hubs=[]), "Name today's warehouses"),
    (lambda c: c["today"].update(hubs=["nowhere"]), "missing from the hub list"),
    (lambda c: c["calendar"].pop(), "12"),
    (lambda c: c["sales"].update(target=2), "such as 0.02"),
])
def test_brief_problems_are_plain(change, words):
    case = copy.deepcopy(CASE)
    change(case)
    assert words in "\n".join(check_case(case))


# --- What the page shows ----------------------------------------------------------------------------------------------------


def test_every_switch_setting_is_a_real_run(lanterns):
    """Set the switches by hand on a fresh engine. It must give the row the page looks up."""
    held, engine = lanterns["result"]["switches"], lanterns["engine"]
    job = open_job(lanterns["space"], engine)
    networks, _ = job.networks()
    names = [[*n["names"]] for n in held["networks"]]
    assert held["settings"] == np.prod(held["sizes"]) == len(held["record"]["price"])
    for seed in range(12):
        setting = np.random.default_rng(seed).integers(0, held["sizes"])
        near = {k: (None if v is None else np.array(v)) for k, v in job.model.expected().items()}
        for switch, level in zip(held["switches"], setting, strict=True):
            if switch["kind"] == "event":
                e = next(k for k, x in enumerate(job.model.events) if x["id"] == switch["id"])
                near["events"][0, e] = job.model.event_levels(e)[level]
            else:
                near["levels"][0, job.model.open.index(switch["id"])] = level
        r = job.evaluate(networks, near, {})
        at = int(np.ravel_multi_index(setting, held["sizes"]))
        k = int(r["winner"][0])
        assert names[held["record"]["network"][at]] == blocks_name(job, networks, k)
        assert held["record"]["price"][at] == pytest.approx(r["price"][0, k], rel=1e-5)
        assert held["record"]["asis_price"][at] == pytest.approx(r["price"][0, job.model.today_row(networks)], rel=1e-5)


def blocks_name(job, networks, k):
    from blockwork_scnd.results import describe

    return describe(job, networks, k)["names"]


def test_the_page_agrees_with_itself(lanterns):
    result = lanterns["result"]
    held, now = result["switches"], result["now"]
    at = int(np.ravel_multi_index([s["expected"] for s in held["switches"]], held["sizes"]))
    assert held["record"]["price"][at] == pytest.approx(now["price"], rel=1e-5) == pytest.approx(result["answer"]["price"])
    assert result["periods"][-1]["price"] == pytest.approx(now["price"]) and result["periods"][1]["price"] == pytest.approx(held["record"]["asis_price"][at], rel=1e-5)
    assert sum(now["parts"].values()) == pytest.approx(now["cost"])
    assert sum(k["months"] for k in result["calendar"]["kinds"]) == 12
    steady = sum(k["price"] * k["months"] / 12 for k in result["calendar"]["kinds"])
    assert steady < now["price"], "paying all year for the busiest month costs more than each month alone"
    margin = next(e for e in result["margin"]["ends"] if e["label"] == "expected")
    assert margin["price"] - margin["cost"] == pytest.approx(margin["margin"]) and margin["price"] == pytest.approx(now["price"])


def test_every_rule_is_the_engine_built_for_it(lanterns, tmp_path):
    """The table of rules says what a study under each goal would answer. Build each study and look."""
    told = {r["goal"]: r for r in lanterns["result"]["rules"]}
    assert set(told) == {"cheapest", "closest", "closest-in-budget", "freight-cut"} and told["freight-cut"]["used"]
    assert told["cheapest"]["names"] != told["closest"]["names"], "the sample shows rules that disagree"
    for goal in ("cheapest", "closest", "closest-in-budget"):
        job = open_job(*engine_for(tmp_path / goal, lambda case, goal=goal: case.update(goal=goal)))
        networks, _ = job.networks()
        r = job.evaluate(networks, job.model.expected(), {})
        k = int(r["winner"][0])
        assert blocks_name(job, networks, k) == told[goal]["names"] and r["price"][0, k] == pytest.approx(told[goal]["price"])


def test_a_test_nobody_passes_means_stay(tmp_path):
    space, engine = engine_for(tmp_path, lambda case: case["numbers"].update(least_saving=0.9))
    job = open_job(space, engine)
    networks, _ = job.networks()
    near = job.model.expected()
    k = int(job.evaluate(networks, near, {})["winner"][0])
    assert k == job.model.today_row(networks)
    rules = blocks.rules(job, networks, k, near, lambda x: {"names": blocks_name(job, networks, x), "count": int(networks["n"][x])})
    assert next(r for r in rules if r["used"])["stays"]


def test_steps_speak_plainly_and_show_no_formula(lanterns):
    words = {x["name"] for step in lanterns["result"]["chain"] for x in (*step["in"], *step["out"])}
    assert "Road distance" in words and "Freight on each route" in words
    passed = {p.name for c in Library([SAMPLE]).cards.values() if c.stage == "network" for p in (*c.needs, *c.gives)}
    assert not words & {n.replace("_", " ").capitalize() for n in passed if "_" in n}, "every figure has plain words"
    assert "python" not in json.dumps(lanterns["result"]["chain"])


# --- Two sources for one number -----------------------------------------------------------------------------------------------


def test_market_rates_sit_beside_the_brief(lanterns):
    from openpyxl import load_workbook

    rows = {r["name"] + r["for"]: r for r in lanterns["result"]["market"]["rows"]}
    far, near = rows["Warehouse rentPithampur, Indore"], rows["Warehouse rentMandideep, Bhopal"]
    assert far["flagged"] and not near["flagged"] and (far["low"], far["high"]) == (125, 185), "the brief's own numbers stay in use"
    assert far["gap"] == pytest.approx(240 / 185 - 1) and lanterns["result"]["market"]["open"] == 1
    book = load_workbook(lanterns["space"].engine_folder("lanterns", lanterns["engine"]) / "numbers-lanterns.xlsx")["Numbers"]
    head = [c.value for c in book[1]]
    assert head[-5:] == sheet.SECOND and book.cell(2, head.index("Look first") + 1).value == "Look first" and "Pithampur" in book.cell(2, 3).value


def test_a_person_settles_two_sources(tmp_path):
    rate = {"variable": "rent_rate", "item": "pithampur", "unit": "INR per m2 a month", "low": 160, "expected": 200, "high": 240, "source": "Second source", "grade": "C"}
    space, engine = engine_for(tmp_path, rates=[rate])
    space.world().add_fact("rent_rate", "pithampur", [172] * 3, rate["unit"], "Checked by a person", "A", "human")
    lock = json.loads((space.engine_folder("lanterns", engine) / "engine.lock.json").read_text())
    row = next(r for r in sheet.first_rows(space.case("lanterns"), numbers_in(lock), ["rent_rate"], space.world()) if r["item"] == "pithampur" and r["variable"] == "rent_rate")
    assert row["expected"] == 172 and "other" not in row
    with pytest.raises(ContractError, match="the unit must be"):
        space.add_rates([rate | {"unit": "INR per sq ft a month"}])
    with pytest.raises(ContractError, match="no function in this library"):
        space.add_rates([rate | {"variable": "rents"}])


# --- The page itself, in a browser ---------------------------------------------------------------------------------------------


def test_look_carries_no_code(tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "sample")
    path = tmp_path / "sample" / "look.json"
    path.write_text(json.dumps({"name": "Lantern House", "accent": "#335577", "area": "sqft"}))
    assert Library([tmp_path / "sample"]).look["accent"] == "#335577"
    for bad in ({"accent": "url(https://x.example)"}, {"logo": "https://x.example/a.png"}, {"script": "x"}, {"area": "acres"}):
        path.write_text(json.dumps(bad))
        with pytest.raises(ContractError, match="is not understood"):
            Library([tmp_path / "sample"])


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is missing")
def test_the_page_looks_up_the_right_row(lanterns, tmp_path):
    """The page's own look-up code, run in Node, against the record the engine wrote."""
    held = lanterns["result"]["switches"]
    settings = [[int(x) for x in np.random.default_rng(k).integers(0, held["sizes"])] for k in range(20)]
    (tmp_path / "in.json").write_text(json.dumps({"result": lanterns["result"], "settings": settings}))
    script = """
import { readFileSync } from 'node:fs';
const { openView } = await import(process.argv[1]);
const { result, settings } = JSON.parse(readFileSync(process.argv[2]));
const view = openView(result);
console.log(JSON.stringify(settings.map((s) => { const now = view.at(s); return [now.price, now.stay.price, now.net.names]; })));
"""
    done = subprocess.run(["node", "--input-type=module", "-e", script, (frame_folder("viewer") / "view.js").as_uri(), str(tmp_path / "in.json")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    for setting, (price, stay, names) in zip(settings, json.loads(done.stdout), strict=True):
        at = int(np.ravel_multi_index(setting, held["sizes"]))
        assert (price, stay) == (held["record"]["price"][at], held["record"]["asis_price"][at]) and names == held["networks"][held["record"]["network"][at]]["names"]
