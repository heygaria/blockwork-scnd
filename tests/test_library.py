"""Cards, twins and wiring: a block that breaks its promise must be caught."""

import json
import shutil
import time

import pytest

from blockwork_scnd import twins
from blockwork_scnd.assemble import assemble
from blockwork_scnd.checks import check_library, check_safe
from blockwork_scnd.chooser import RuleChooser
from blockwork_scnd.contract import ContractError, read_card, rule_holds
from blockwork_scnd.job import Job
from blockwork_scnd.library import Library
from blockwork_scnd.model import facts_of
from blockwork_scnd.workspace import Workspace, frame_folder, supplied

SAMPLE, WORLD = frame_folder("library") / "sample", frame_folder("library") / "world"
CASE = json.loads((SAMPLE / "cases" / "kettles.json").read_text())


@pytest.fixture
def copy(tmp_path):
    shutil.copytree(SAMPLE, tmp_path / "sample")
    return tmp_path / "sample"


def change(folder, **fields):
    path = folder / "card.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | fields))


def test_shipped_library_keeps_every_promise():
    result = check_library(Library([SAMPLE, WORLD]), 100)
    assert result["problems"] == [] and result["skipped"] == {}
    assert result["twins"] == result["functions"] == 26


@pytest.mark.parametrize(("name", "old", "new"), [("DEMO-06", "365", "360"), ("DEMO-01", "6371.0", "6371.1")])
def test_wrong_twin_is_caught(copy, name, old, new):
    path = next(copy.glob(f"functions/{name}/twin.*"))
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    result = twins.compare(Library([copy, WORLD]).cards, 20, only=[name])
    assert name in result["failed"] and not result["agreed"]


def test_missing_twin_and_wrong_example_are_caught(copy):
    (copy / "functions" / "DEMO-06" / "twin.js").unlink()
    card = json.loads((copy / "functions" / "DEMO-08" / "card.json").read_text())
    card["example"]["out"]["stock_peak"] = [[1.0, 1.0], [1.0, 1.0]]
    change(copy / "functions" / "DEMO-08", example=card["example"])
    problems = "\n".join(check_library(Library([copy, WORLD]), 5)["problems"])
    assert "twin.js is missing" in problems and "DEMO-08: the worked example" in problems


@pytest.mark.parametrize("line", ["import os", "from subprocess import run as go", "x = open('a')", "y = ().__class__", "z = xp.load('a')"])
def test_function_may_only_compute(copy, line):
    path = copy / "functions" / "DEMO-08" / "python.py"
    path.write_text(f"{line}\n{path.read_text()}")
    assert check_safe(read_card(path.parent))


def test_card_problems_are_plain(copy):
    folder = copy / "functions" / "DEMO-08"
    for fields, words in (({"stage": "later"}, "stage must be"), ({"twin": None}, "say why it has none"), ({"when": "goal.lower()"}, "may only compare facts"),
                          ({"says": [["nothing > 1", "x"]]}, "neither needs nor gives"), ({"when_off": {"other": "stock"}}, "does not give")):
        before = (folder / "card.json").read_text()
        change(folder, **fields)
        with pytest.raises(ContractError, match=words):
            read_card(folder)
        (folder / "card.json").write_text(before)


def test_rules_cannot_run_code():
    assert rule_holds("goal == 'cheapest' and n_max >= 2", {"goal": "cheapest", "n_max": 3})
    for text in ("__import__('os')", "goal.x", "[x for x in goal]", "goal + 1"):
        with pytest.raises(ContractError):
            rule_holds(text, {"goal": "cheapest"})


def test_twenty_engines_are_different_and_repeatable():
    library, facts = Library([SAMPLE, WORLD]), facts_of(CASE)
    first, second = (assemble(library, facts, supplied(CASE), RuleChooser(), 20) for _ in range(2))
    ids = [e.id for e in first["engines"]]
    assert len(set(ids)) == 20 and ids == [e.id for e in second["engines"]]
    assert first["possible"] >= 20
    for engine in first["engines"]:
        slots = [library.job(library.cards[f]) for f in engine.functions]
        assert len(slots) == len(set(slots)), "an engine carries one function for each job"


def test_five_thousand_variants(copy):
    """Most of a large library is variants. Reading it and building 20 engines must stay quick."""
    base = copy / "functions" / "DEMO-08"
    card = json.loads((base / "card.json").read_text())
    industries = ["consumer goods", *[f"industry {k}" for k in range(4999)]]
    for k, industry in enumerate(industries):
        folder = copy / "functions" / f"DEMO-08@v{k}"
        folder.mkdir()
        body = {n: v for n, v in card.items() if n not in ("always", "when_off", "slot", "example", "draw")}
        (folder / "card.json").write_text(json.dumps(body | {"id": folder.name, "core": "DEMO-08", "twin": None, "tags": {"industry": industry}}))
        shutil.copyfile(base / "python.py", folder / "python.py")
    began = time.perf_counter()
    library = Library([copy, WORLD])
    made = assemble(library, facts_of(CASE), supplied(CASE), RuleChooser(), 20)
    took = time.perf_counter() - began
    used = {f for e in made["engines"] for f in e.functions if "@" in f}
    assert len(library.cards) == 5026 and used == {"DEMO-08@v0"}, "only the variant whose tag fits may be used"
    assert took < 20, f"{took:.1f} s"


def add(library, name, code, **fields):
    folder = library / "functions" / name
    folder.mkdir()
    base = {"id": name, "name": name, "does": name, "family": "sample", "group": "TEST", "version": "1.0.0", "twin": None, "no_twin_because": "it lives in a test"}
    (folder / "card.json").write_text(json.dumps(base | fields))
    (folder / "python.py").write_text(code)


def test_early_stages_feed_the_goal_and_answers_may_call_others(copy, tmp_path):
    """A library may choose places first, price each swap, hand one number to the goal, and reuse a function at the end."""
    ports = lambda text: [{"name": n.split(":")[0], "axes": n.partition(":")[2]} for n in text.split()]  # noqa: E731
    add(copy, "DEMO-90", """def run(xp, node_lat, node_lon, belt_lat):
    one = xp.ones(1)
    return {"anchor_count": one, "anchor_lat": one * node_lat.mean(), "anchor_lon": one * node_lon.mean(), "anchor_zone": xp.ones((1, len(belt_lat)))}
""", stage="place", needs=ports("node_lat:i node_lon:i belt_lat:z"), gives=ports("anchor_count:a anchor_lat:a anchor_lon:a anchor_zone:az"))
    add(copy, "DEMO-91", 'def run(xp, swap_freight):\n    return {"cheapest_freight": xp.min(swap_freight)}\n', stage="refine", needs=ports("swap_freight:az"), gives=ports("cheapest_freight"))
    add(copy, "DEMO-92", 'def run(xp, counts, by_count_objective, by_count_hard_ok, by_count_price, by_count_price_doubt, use):\n'
        '    again = use["DEMO-18"](counts=counts, by_count_objective=by_count_objective, by_count_hard_ok=by_count_hard_ok, by_count_price=by_count_price, by_count_price_doubt=by_count_price_doubt)\n'
        '    return {"second_opinion": again["n_star"]}\n',
        stage="answer", uses=["DEMO-18"], needs=ports("counts:n by_count_objective:sn by_count_hard_ok:sn by_count_price:sn by_count_price_doubt:sn"), gives=ports("second_opinion:s"))
    goal = copy / "functions" / "DEMO-16"
    card = json.loads((goal / "card.json").read_text())
    change(goal, needs=[*card["needs"], {"name": "cheapest_freight", "axes": ""}])
    code = (goal / "python.py").read_text()
    head, rest = code.split("):", 1)
    (goal / "python.py").write_text(head + ", cheapest_freight):" + rest.replace('"objective": price', '"objective": price + 0 * cheapest_freight'))
    (tmp_path / "scnd.json").write_text(json.dumps({"libraries": [str(copy)]}))
    space = Workspace(tmp_path)
    space.add_sample()
    engine = space.build_engines("kettles", 1)["engines"][0]
    assert "problem" not in engine, engine.get("problem")
    space.pick("kettles", engine["id"])
    space.make_sheet("kettles", engine["id"])
    first = space._load("kettles", f"engines/{engine['id']}/first.json")
    job = Job(space.engine_folder("kettles", engine["id"]), space.case("kettles"), first["rows"], first["events"])
    networks, _ = job.networks()
    r = job.evaluate(networks, job.sample(5, 1), {})
    assert job.scalars["cheapest_freight"] > 0 and (r["answers"].get("second_opinion")[1][:, 0] == r["star"]).all()
    assert {"suggested by the engine", "in one of the ten best networks"} & {row["note"].lower() for row in first["rows"] if row["variable"] == "hub"}
